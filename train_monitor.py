import requests
from datetime import datetime
from zoneinfo import ZoneInfo

# ─── CONFIG ────────────────────────────────────────────────────────────────────
from secrets import IDFM_API_KEY
LIGNE_V_ID      = "STIF:Line::C02711:"
BIEVRES_STOP_ID = "STIF:StopArea:SP:43091:"
TZ = ZoneInfo("Europe/Paris")

# WhatsApp - CallMeBot
# Pour chaque telephone : ajouter +34 644 58 99 23 et envoyer "I allow callmebot to send me messages"
WHATSAPP_DESTINATAIRES = [
    {"phone": "33673718836", "apikey": "4886427"},  # telephone 1
]

# ─── API IDFM ──────────────────────────────────────────────────────────────────

def get_prochains_passages():
    url = "https://prim.iledefrance-mobilites.fr/marketplace/stop-monitoring"
    params = {"MonitoringRef": BIEVRES_STOP_ID, "LineRef": LIGNE_V_ID}
    try:
        r = requests.get(url, headers={"apiKey": IDFM_API_KEY}, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        print(f"[ERREUR] API IDFM : {e}")
        return []
    try:
        visites = data["Siri"]["ServiceDelivery"]["StopMonitoringDelivery"][0]["MonitoredStopVisit"]
    except (KeyError, IndexError):
        return []

    def parse_time(t):
        if not t:
            return None
        try:
            return datetime.fromisoformat(t).astimezone(TZ)
        except:
            return None

    trains = []
    for visite in visites:
        journey = visite.get("MonitoredVehicleJourney", {})
        call    = journey.get("MonitoredCall", {})
        dest_list   = journey.get("DestinationName", [])
        destination = dest_list[0].get("value", "?") if dest_list else "?"
        if "Versailles" not in destination and "Massy" not in destination:
            continue
        aimed_dt    = parse_time(call.get("AimedDepartureTime")    or call.get("AimedArrivalTime"))
        expected_dt = parse_time(call.get("ExpectedDepartureTime") or call.get("ExpectedArrivalTime"))
        cancelled   = call.get("DepartureStatus", "").lower() in ("cancelled", "noservice")
        retard = max(0, int((expected_dt - aimed_dt).total_seconds() / 60)) if aimed_dt and expected_dt and not cancelled else 0
        notes   = journey.get("JourneyNote", [])
        mission = notes[0].get("value", "") if notes else ""
        trains.append({"destination": destination, "aimed": aimed_dt, "expected": expected_dt,
                       "cancelled": cancelled, "retard_min": retard, "mission": mission})
    trains.sort(key=lambda t: t["expected"] or t["aimed"] or datetime.max.replace(tzinfo=TZ))
    return trains


def afficher_tableau():
    now = datetime.now(TZ)
    print(f"\n{'='*55}")
    print(f"  Ligne V  |  Bievres -> Versailles")
    print(f"  {now.strftime('%H:%M:%S le %d/%m/%Y')}")
    print(f"{'='*55}")
    trains = get_prochains_passages()
    if not trains:
        print("  Aucun train trouve")
    else:
        for t in trains[:8]:
            h = t["expected"] or t["aimed"]
            heure = h.strftime("%H:%M") if h else "--:--"
            if t["cancelled"]: statut = "SUPPRIME"
            elif t["retard_min"] > 0: statut = f"+{t['retard_min']} min"
            else: statut = "a l'heure"
            print(f"  {heure}  ->  {t['destination']:<25}  {statut}")
    print(f"{'='*55}\n")
    return trains


# ─── WHATSAPP ──────────────────────────────────────────────────────────────────

def envoyer_alerte(titre, message):
    texte = f"{titre}\n\n{message}"
    for dest in WHATSAPP_DESTINATAIRES:
        try:
            r = requests.get(
                "https://api.callmebot.com/whatsapp.php",
                params={
                    "phone":  dest["phone"],
                    "text":   texte,
                    "apikey": dest["apikey"],
                },
                timeout=10,
            )
            print(f"[WHATSAPP] Envoye a {dest['phone']} : {r.status_code}")
        except requests.RequestException as e:
            print(f"[ERREUR] WhatsApp {dest['phone']} : {e}")


# ─── ALERTE MATIN ──────────────────────────────────────────────────────────────

def alerte_matin():
    trains  = get_prochains_passages()
    now     = datetime.now(TZ).strftime("%H:%M")
    annules = [t for t in trains if t["cancelled"]]
    retards = [t for t in trains if not t["cancelled"] and t["retard_min"] >= 5]

    lignes = []
    if annules:   lignes.append(f"SUPPRIME: {len(annules)} train(s) !")
    elif retards: lignes.append(f"RETARD: {len(retards)} train(s)")
    else:         lignes.append("Trafic normal")

    def formater_trains(dest_trains):
        if not dest_trains:
            return ["  Aucun train"]
        result = []
        for t in dest_trains[:4]:
            h = t["expected"] or t["aimed"]
            heure = h.strftime("%H:%M") if h else "--:--"
            if t["cancelled"]:        statut = "SUPPRIME"
            elif t["retard_min"] > 0: statut = f"+{t['retard_min']} min"
            else:                     statut = "a l'heure"
            mission = f" [{t['mission']}]" if t["mission"] else ""
            result.append(f"  {heure}{mission}  {statut}")
        return result

    versailles = [t for t in trains if "Versailles" in t["destination"]]
    massy      = [t for t in trains if "Massy"      in t["destination"]]

    lignes.append("")
    lignes.append("-> Versailles :")
    lignes.extend(formater_trains(versailles))

    lignes.append("")
    lignes.append("-> Massy :")
    lignes.extend(formater_trains(massy))

    envoyer_alerte(
        titre=f"Ligne V - {now}",
        message="\n".join(lignes),
    )


# ─── MAIN ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--alerte":
        alerte_matin()
    else:
        afficher_tableau()
