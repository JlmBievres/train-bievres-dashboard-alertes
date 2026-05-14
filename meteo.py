"""
Module météo - Open-Meteo + température PAC via Home Assistant
"""

import requests
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Paris")

# ─── CONFIG HOME ASSISTANT ─────────────────────────────────────────────────────
from secrets import HA_URL, HA_TOKEN
HA_ENTITY_PAC = "sensor.domicile_outside_temperature"

# ─── CONFIG OPEN-METEO ─────────────────────────────────────────────────────────
# Coordonnées GPS de Bièvres
LATITUDE  = 48.7467
LONGITUDE = 2.2133

# Codes météo WMO → emoji
WMO_ICONS = {
    0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️",
    45: "🌫️", 48: "🌫️",
    51: "🌦️", 53: "🌦️", 55: "🌧️",
    61: "🌧️", 63: "🌧️", 65: "🌧️",
    71: "🌨️", 73: "🌨️", 75: "❄️",
    80: "🌦️", 81: "🌧️", 82: "⛈️",
    95: "⛈️", 96: "⛈️", 99: "⛈️",
}

# ─── CACHE ─────────────────────────────────────────────────────────────────────
_cache_meteo = {"data": None, "timestamp": 0}
_cache_pac   = {"temp": None, "timestamp": 0}
CACHE_TTL_METEO = 600   # 10 minutes
CACHE_TTL_PAC   = 120   # 2 minutes

import time

def get_temperature_pac():
    """Récupère la température extérieure depuis Home Assistant"""
    now = time.time()
    if now - _cache_pac["timestamp"] < CACHE_TTL_PAC and _cache_pac["temp"] is not None:
        return _cache_pac["temp"]
    try:
        r = requests.get(
            f"{HA_URL}/api/states/{HA_ENTITY_PAC}",
            headers={"Authorization": f"Bearer {HA_TOKEN}"},
            timeout=5,
        )
        r.raise_for_status()
        temp = float(r.json()["state"])
        _cache_pac["temp"] = round(temp, 1)
        _cache_pac["timestamp"] = now
        return _cache_pac["temp"]
    except Exception as e:
        print(f"[ERREUR] PAC HA : {e}")
        return None


def get_previsions():
    """Récupère les prévisions météo depuis Open-Meteo (gratuit, sans clé)"""
    now = time.time()
    if now - _cache_meteo["timestamp"] < CACHE_TTL_METEO and _cache_meteo["data"] is not None:
        return _cache_meteo["data"]
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude":            LATITUDE,
                "longitude":           LONGITUDE,
                "hourly":              "temperature_2m,precipitation,weathercode",
                "forecast_days":       1,
                "timezone":            "Europe/Paris",
            },
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()

        heures     = data["hourly"]["time"]
        temps      = data["hourly"]["temperature_2m"]
        precips    = data["hourly"]["precipitation"]
        codes      = data["hourly"]["weathercode"]

        now_dt = datetime.now(TZ)
        previsions = []

        for i, h in enumerate(heures):
            heure_dt = datetime.fromisoformat(h).replace(tzinfo=TZ)
            if heure_dt <= now_dt:
                continue
            if len(previsions) >= 6:
                break
            previsions.append({
                "heure":  heure_dt.strftime("%Hh"),
                "temp":   round(temps[i]),
                "precip": round(precips[i], 1),
                "icon":   WMO_ICONS.get(codes[i], "🌡️"),
                "rain_class": (
                    "rain-hi"  if precips[i] >= 3 else
                    "rain-mid" if precips[i] >= 1 else
                    "rain-ok"
                ),
            })

        _cache_meteo["data"] = previsions
        _cache_meteo["timestamp"] = now
        return previsions
    except Exception as e:
        print(f"[ERREUR] Open-Meteo : {e}")
        return []
