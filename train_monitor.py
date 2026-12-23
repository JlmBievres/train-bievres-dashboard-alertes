"""
Moniteur Ligne V – Bièvres (Versailles / Massy-Palaiseau)

  python train_monitor.py              affiche les prochains trains
  python train_monitor.py --tick       à lancer chaque minute par cron : envoie
                                       le bulletin si l'heure, le jour et les
                                       congés (voir config.json) le permettent
  python train_monitor.py --maintenant envoie le bulletin tout de suite (test)
  python train_monitor.py --test       envoie une simple notification de test
  python train_monitor.py --statut     affiche l'état des alertes
"""

import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

import settings

# ─── CONFIG ────────────────────────────────────────────────────────────────────
from secrets import IDFM_API_KEY
LIGNE_V_ID      = "STIF:Line::C02711:"
BIEVRES_STOP_ID = "STIF:StopArea:SP:43091:"
TZ = ZoneInfo("Europe/Paris")


# ─── API IDFM ──────────────────────────────────────────────────────────────────

class ErreurAPI(Exception):
    """L'API IDFM n'a pas pu être lue (réseau, quota, clé…)."""


def recuperer_passages():
    """Prochains départs de Bièvres (Versailles + Massy). Lève ErreurAPI en cas de problème."""
    url = "https://prim.iledefrance-mobilites.fr/marketplace/stop-monitoring"
    params = {"MonitoringRef": BIEVRES_STOP_ID, "LineRef": LIGNE_V_ID}
    try:
        r = requests.get(url, headers={"apiKey": IDFM_API_KEY}, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
    except requests.HTTPError as e:
        code = e.response.status_code
        aide = {401: " (clé API refusée ?)", 429: " (quota journalier atteint ?)"}.get(code, "")
        raise ErreurAPI(f"HTTP {code}{aide}")
    except requests.RequestException as e:
        raise ErreurAPI(f"réseau ({e.__class__.__name__})")
    except ValueError:
        raise ErreurAPI("réponse illisible")

    try:
        visites = data["Siri"]["ServiceDelivery"]["StopMonitoringDelivery"][0]["MonitoredStopVisit"]
    except (KeyError, IndexError, TypeError):
        return []

    def parse_time(t):
        if not t:
            return None
        try:
            return datetime.fromisoformat(t).astimezone(TZ)
        except (ValueError, TypeError):
            return None

    trains = []
    for visite in visites:
        journey = visite.get("MonitoredVehicleJourney", {})
        call = journey.get("MonitoredCall", {})
        dest_list = journey.get("DestinationName", [])
        destination = dest_list[0].get("value", "?") if dest_list else "?"
        if "Versailles" not in destination and "Massy" not in destination:
            continue
        aimed_dt = parse_time(call.get("AimedDepartureTime") or call.get("AimedArrivalTime"))
        expected_dt = parse_time(call.get("ExpectedDepartureTime") or call.get("ExpectedArrivalTime"))
        cancelled = call.get("DepartureStatus", "").lower() in ("cancelled", "noservice")
        retard = 0
        if aimed_dt and expected_dt and not cancelled:
            retard = max(0, int((expected_dt - aimed_dt).total_seconds() / 60))
        notes = journey.get("JourneyNote", [])
        mission = notes[0].get("value", "") if notes else ""
        trains.append({"destination": destination, "aimed": aimed_dt, "expected": expected_dt,
                       "cancelled": cancelled, "retard_min": retard, "mission": mission})
    trains.sort(key=lambda t: t["expected"] or t["aimed"] or datetime.max.replace(tzinfo=TZ))
    return trains


def get_prochains_passages():
    """Version utilisée par la page web : en cas d'erreur, liste vide."""
    try:
        return recuperer_passages()
    except ErreurAPI as e:
        print(f"[ERREUR] API IDFM : {e}")
        return []


def afficher_tableau():
    now = datetime.now(TZ)
    print(f"\n{'='*55}")
    print("  Ligne V  |  Bièvres")
    print(f"  {now.strftime('%H:%M:%S le %d/%m/%Y')}")
    print(f"{'='*55}")
    trains = get_prochains_passages()
    if not trains:
        print("  Aucun train trouvé")
    for t in trains[:10]:
        print(f"  {ligne_train(t):<42} -> {t['destination']}")
    print(f"{'='*55}\n")


# ─── BULLETIN ──────────────────────────────────────────────────────────────────

def ligne_train(t):
    prevu = t["aimed"] or t["expected"]
    heure = prevu.strftime("%H:%M") if prevu else "--:--"
    mission = f" {t['mission']}" if t["mission"] else ""
    if t["cancelled"]:
        statut = "SUPPRIMÉ"
    elif t["retard_min"] > 0:
        reel = t["expected"].strftime("%H:%M") if t["expected"] else "?"
        statut = f"+{t['retard_min']} min (→ {reel})"
    else:
        statut = "à l'heure"
    return f"{heure}{mission}  {statut}"


def construire_bulletin(trains, cfg, maintenant):
    """-> dict(titre, message, tags, perturbe)"""
    seuil = cfg["delay_threshold"]
    hhmm = maintenant.strftime("%H:%M")

    blocs, retenus = [], []
    for cle in cfg["directions"]:
        voulus = [t for t in trains if cle in t["destination"]][:5]
        retenus += voulus
        corps = "\n".join(ligne_train(t) for t in voulus) or "aucun train annoncé"
        blocs.append(f"→ {settings.DIRECTIONS[cle]}\n{corps}")

    annules = [t for t in retenus if t["cancelled"]]
    retards = [t for t in retenus if not t["cancelled"] and t["retard_min"] >= seuil]

    morceaux = []
    if annules:
        n = len(annules)
        morceaux.append(f"{n} train{'s' if n > 1 else ''} supprimé{'s' if n > 1 else ''}")
    if retards:
        n = len(retards)
        morceaux.append(f"{n} retard{'s' if n > 1 else ''} ≥ {seuil} min")

    if not retenus:
        resume, tags = "Aucun train annoncé par l'API", ["warning", "train2"]
        titre_fin = "aucun train annoncé"
    elif annules:
        resume, tags = ", ".join(morceaux), ["rotating_light", "train2"]
        titre_fin = resume
    elif retards:
        resume, tags = ", ".join(morceaux), ["warning", "train2"]
        titre_fin = resume
    else:
        resume, tags = "Trafic normal", ["white_check_mark", "train2"]
        titre_fin = "trafic normal"

    return {
        "titre": f"Ligne V {hhmm} · {titre_fin}",
        "message": resume + "\n\n" + "\n\n".join(blocs),
        "tags": tags,
        "perturbe": bool(annules or retards or not retenus),
    }


def envoyer_bulletin(cfg=None, maintenant=None, respecter_mode=False):
    """
    Interroge IDFM puis envoie le bulletin sur ntfy.
    respecter_mode=True : en mode « seulement en cas de perturbation », ne rien
    envoyer si tout va bien (sauf si l'API est en erreur : mieux vaut prévenir).
    -> (ok, texte)
    """
    cfg = cfg or settings.charger()
    maintenant = maintenant or datetime.now(TZ)
    hhmm = maintenant.strftime("%H:%M")
    try:
        trains = recuperer_passages()
    except ErreurAPI as e:
        ok, info = settings.envoyer_ntfy(
            f"Ligne V {hhmm} · données indisponibles",
            f"Impossible de lire l'API IDFM : {e}",
            tags=["warning", "train2"], cfg=cfg)
        return ok, f"API IDFM en erreur ({e}) – " + ("alerte d'erreur envoyée" if ok else info)

    b = construire_bulletin(trains, cfg, maintenant)
    if respecter_mode and cfg["mode"] == "disruptions" and not b["perturbe"]:
        return True, "rien à signaler (mode perturbations) – aucun message envoyé"
    ok, info = settings.envoyer_ntfy(b["titre"], b["message"], tags=b["tags"], cfg=cfg)
    return ok, (f"envoyé : {b['titre']}" if ok else info)


# ─── CRON ──────────────────────────────────────────────────────────────────────

def tick(maintenant=None):
    """Appelé chaque minute par cron. Silencieux hors des horaires configurés."""
    cfg = settings.charger()
    maintenant = (maintenant or datetime.now(TZ)).replace(second=0, microsecond=0)
    faire, raison = settings.doit_alerter(cfg, maintenant)
    if raison == "hors_horaire":
        return
    if not faire:
        settings.journal(f"{maintenant:%H:%M} alerte ignorée : {raison}")
        return
    clef = maintenant.strftime("%Y-%m-%d %H:%M")
    if settings.deja_envoye(clef):
        return
    settings.marquer_envoye(clef)  # avant l'envoi : jamais deux messages pour la même minute
    ok, info = envoyer_bulletin(cfg, maintenant, respecter_mode=True)
    settings.journal(f"{maintenant:%H:%M} {'OK' if ok else 'ÉCHEC'} : {info}")


def afficher_statut():
    cfg = settings.charger()
    maintenant = datetime.now(TZ)
    st = settings.statut(cfg, maintenant)
    prochaine = settings.prochaine_alerte(cfg, maintenant)
    print(f"État            : {st['long']}")
    if prochaine:
        print(f"Prochaine alerte: {settings.date_fr(prochaine.date())} à {prochaine:%H:%M}")
    else:
        print("Prochaine alerte: aucune")
    print(f"Horaires        : {', '.join(cfg['times'])}")
    print(f"Jours           : {', '.join(settings.JOURS_COURTS[j] for j in cfg['days'])}")
    print(f"ntfy            : {cfg['ntfy']['server']}/{cfg['ntfy']['topic']} (priorité {cfg['ntfy']['priority']})")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--tick":
        tick()
    elif arg in ("--maintenant", "--alerte"):
        ok, info = envoyer_bulletin()
        print(("[OK] " if ok else "[ÉCHEC] ") + info)
    elif arg == "--test":
        ok, info = settings.envoyer_ntfy("Ligne V · test", "Notification de test : tout fonctionne.",
                                         tags=["white_check_mark"])
        print(("[OK] " if ok else "[ÉCHEC] ") + info)
    elif arg == "--statut":
        afficher_statut()
    else:
        afficher_tableau()
