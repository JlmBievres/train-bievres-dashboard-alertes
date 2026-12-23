"""
Réglages des alertes (config.json) + envoi des notifications ntfy.

config.json est relu à chaque minute par le cron et à chaque requête par la
page web : toute modification est prise en compte immédiatement, sans
redémarrage.
"""

import json
import os
import re
import tempfile
import time
from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

import requests

TZ = ZoneInfo("Europe/Paris")
DOSSIER = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(DOSSIER, "config.json")
STATE_PATH = os.path.join(DOSSIER, "state.json")
LOG_PATH = os.path.join(DOSSIER, "alertes.log")

JOURS_COURTS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
JOURS_LONGS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# clé = texte cherché dans la destination renvoyée par IDFM, valeur = libellé affiché
DIRECTIONS = {"Versailles": "Versailles", "Massy": "Massy-Palaiseau"}
MODES = {
    "always": "Toujours envoyer le bulletin",
    "disruptions": "Seulement en cas de train supprimé ou de retard",
}
PRIORITES = {
    1: "1 · minimale",
    2: "2 · basse",
    3: "3 · normale",
    4: "4 · haute (recommandé)",
    5: "5 · urgente",
}

RE_HEURE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
RE_TOPIC = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


# ─── Valeurs par défaut et validation ──────────────────────────────────────────

def _defauts():
    return {
        "enabled": True,
        "times": ["06:30", "06:45", "06:55"],
        "days": [0, 1, 2, 3, 4],
        "mode": "always",
        "delay_threshold": 5,
        "directions": ["Versailles", "Massy"],
        "vacations": [],
        "ntfy": {
            "server": "https://ntfy.sh",
            "topic": "trains-bievres-abc123",
            "priority": 4,
        },
    }


def valider_horaires(texte):
    """'6h30, 06:45 6:55' -> ['06:30', '06:45', '06:55'] (trié, sans doublon)."""
    morceaux = [m for m in re.split(r"[,\s;]+", texte.strip()) if m]
    heures = set()
    for m in morceaux:
        m = m.replace("h", ":").replace("H", ":")
        if re.fullmatch(r"\d:[0-5]\d", m):
            m = "0" + m
        if not RE_HEURE.match(m):
            raise ValueError(f"Horaire invalide : « {m} » (format attendu : 06:30).")
        heures.add(m)
    if not heures:
        raise ValueError("Indique au moins un horaire.")
    if len(heures) > 12:
        raise ValueError("12 horaires au maximum.")
    return sorted(heures)


def valider_ntfy(serveur, topic, priorite):
    serveur = (serveur or "").strip().rstrip("/")
    topic = (topic or "").strip()
    if not re.match(r"^https?://[^\s/]+(:\d+)?(/[^\s]*)?$", serveur):
        raise ValueError("Serveur ntfy invalide (exemple : https://ntfy.sh).")
    if not RE_TOPIC.match(topic):
        raise ValueError("Topic invalide : lettres, chiffres, - et _ uniquement (64 max).")
    try:
        priorite = int(priorite)
    except (TypeError, ValueError):
        raise ValueError("Priorité invalide.")
    if priorite not in PRIORITES:
        raise ValueError("Priorité invalide (1 à 5).")
    return {"server": serveur, "topic": topic, "priority": priorite}


def _date(texte):
    try:
        return date.fromisoformat(texte)
    except (TypeError, ValueError):
        return None


def normaliser(brut):
    """Rend toujours une configuration valide, même si config.json a été modifié à la main."""
    cfg = _defauts()
    if not isinstance(brut, dict):
        return cfg

    cfg["enabled"] = bool(brut.get("enabled", cfg["enabled"]))

    try:
        t = brut.get("times")
        cfg["times"] = valider_horaires(" ".join(t)) if isinstance(t, list) else cfg["times"]
    except (ValueError, TypeError):
        pass

    jours = brut.get("days")
    if isinstance(jours, list):
        propres = sorted({j for j in jours if isinstance(j, int) and 0 <= j <= 6})
        if propres:
            cfg["days"] = propres

    if brut.get("mode") in MODES:
        cfg["mode"] = brut["mode"]

    seuil = brut.get("delay_threshold")
    if isinstance(seuil, int) and 1 <= seuil <= 60:
        cfg["delay_threshold"] = seuil

    dirs = brut.get("directions")
    if isinstance(dirs, list):
        propres = [d for d in DIRECTIONS if d in dirs]
        if propres:
            cfg["directions"] = propres

    periodes = []
    for p in brut.get("vacations") or []:
        if not isinstance(p, dict):
            continue
        debut, fin = _date(p.get("start")), _date(p.get("end"))
        if debut and fin and fin >= debut:
            periodes.append({
                "start": debut.isoformat(),
                "end": fin.isoformat(),
                "label": str(p.get("label") or "")[:40],
            })
    cfg["vacations"] = sorted(periodes, key=lambda p: p["start"])

    n = brut.get("ntfy")
    if isinstance(n, dict):
        try:
            cfg["ntfy"] = valider_ntfy(
                n.get("server", cfg["ntfy"]["server"]),
                n.get("topic", cfg["ntfy"]["topic"]),
                n.get("priority", cfg["ntfy"]["priority"]),
            )
        except ValueError:
            pass
    return cfg


# ─── Lecture / écriture ────────────────────────────────────────────────────────

def charger():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return normaliser(json.load(f))
    except (OSError, ValueError):
        return _defauts()


def sauver(cfg):
    cfg = normaliser(cfg)
    fd, tmp = tempfile.mkstemp(dir=DOSSIER, prefix=".config-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)  # écriture atomique : le cron ne lit jamais un fichier à moitié écrit
    return cfg


# ─── Règles : quand envoyer ? ──────────────────────────────────────────────────

def periode_conges(cfg, jour):
    """Période de congés couvrant ce jour (bornes incluses), ou None."""
    for p in cfg["vacations"]:
        debut, fin = _date(p["start"]), _date(p["end"])
        if debut and fin and debut <= jour <= fin:
            return p
    return None


def date_fr(d):
    return f"{JOURS_LONGS[d.weekday()]} {d.strftime('%d/%m/%Y')}"


def doit_alerter(cfg, maintenant):
    """-> (True, 'ok') ou (False, raison). 'hors_horaire' = silencieux (cas normal)."""
    if maintenant.strftime("%H:%M") not in cfg["times"]:
        return False, "hors_horaire"
    if not cfg["enabled"]:
        return False, "alertes désactivées"
    if maintenant.weekday() not in cfg["days"]:
        return False, f"jour non actif ({JOURS_COURTS[maintenant.weekday()]})"
    p = periode_conges(cfg, maintenant.date())
    if p:
        fin = _date(p["end"]).strftime("%d/%m")
        return False, f"pause congés (jusqu'au {fin} inclus)"
    return True, "ok"


def prochaine_alerte(cfg, maintenant):
    """Prochain envoi prévu (datetime) en tenant compte des jours et des congés, ou None."""
    if not cfg["enabled"]:
        return None
    for decalage in range(0, 800):
        jour = maintenant.date() + timedelta(days=decalage)
        if jour.weekday() not in cfg["days"] or periode_conges(cfg, jour):
            continue
        for hhmm in cfg["times"]:
            h, m = int(hhmm[:2]), int(hhmm[3:])
            candidat = datetime.combine(jour, dtime(h, m), tzinfo=TZ)
            if candidat > maintenant:
                return candidat
    return None


def statut(cfg, maintenant):
    """Résumé de l'état pour l'affichage : etat = actif | conges | desactive."""
    if not cfg["enabled"]:
        return {"etat": "desactive", "long": "Alertes désactivées",
                "court": "Alertes désactivées", "reprise": None}
    p = periode_conges(cfg, maintenant.date())
    if p:
        reprise = _date(p["end"]) + timedelta(days=1)
        for _ in range(60):  # périodes qui se suivent
            q = periode_conges(cfg, reprise)
            if not q:
                break
            reprise = _date(q["end"]) + timedelta(days=1)
        return {"etat": "conges",
                "long": f"En pause (congés) – reprise le {date_fr(reprise)}",
                "court": f"Alertes en pause · reprise le {reprise.strftime('%d/%m')}",
                "reprise": reprise}
    return {"etat": "actif", "long": "Alertes actives", "court": "", "reprise": None}


# ─── Journal et anti-doublon ───────────────────────────────────────────────────

def journal(message):
    ligne = f"{datetime.now(TZ).strftime('%Y-%m-%d %H:%M:%S')}  {message}\n"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(ligne)
        if os.path.getsize(LOG_PATH) > 200_000:
            with open(LOG_PATH, encoding="utf-8") as f:
                derniere = f.readlines()[-500:]
            with open(LOG_PATH, "w", encoding="utf-8") as f:
                f.writelines(derniere)
    except OSError:
        pass


def journal_recent(n=8):
    try:
        with open(LOG_PATH, encoding="utf-8") as f:
            return [l.rstrip("\n") for l in f.readlines()[-n:]][::-1]
    except OSError:
        return []


def deja_envoye(clef):
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f).get("dernier") == clef
    except (OSError, ValueError):
        return False


def marquer_envoye(clef):
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"dernier": clef}, f)
    except OSError:
        pass


# ─── ntfy ──────────────────────────────────────────────────────────────────────

def envoyer_ntfy(titre, message, priorite=None, tags=None, cfg=None):
    """
    Publie sur ntfy en JSON (UTF-8) : accents et emojis sont acceptés dans le
    titre, ce qui n'était pas possible avec les en-têtes HTTP.
    -> (True, 'ok') ou (False, explication)
    """
    cfg = cfg or charger()
    n = cfg["ntfy"]
    charge = {
        "topic": n["topic"],
        "title": titre,
        "message": message,
        "priority": int(priorite or n["priority"]),
        "tags": tags or ["train2"],
    }
    corps = json.dumps(charge, ensure_ascii=False).encode("utf-8")
    derniere_erreur = "inconnue"
    for tentative in range(2):
        try:
            r = requests.post(
                n["server"], data=corps, timeout=10,
                headers={"Content-Type": "application/json; charset=utf-8"},
            )
        except requests.RequestException as e:
            derniere_erreur = f"réseau ({e.__class__.__name__})"
            time.sleep(3)
            continue
        if r.status_code == 200:
            return True, "ok"
        return False, f"ntfy a répondu {r.status_code} : {r.text[:120]}"
    return False, derniere_erreur
