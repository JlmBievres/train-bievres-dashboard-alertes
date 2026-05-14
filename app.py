import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template_string
from train_monitor import get_prochains_passages
from meteo import get_temperature_pac, get_previsions, get_pluie_heure
from datetime import datetime
from zoneinfo import ZoneInfo

app = Flask(__name__)
TZ = ZoneInfo("Europe/Paris")

_cache = {"trains": [], "timestamp": 0}
CACHE_TTL = 120

def get_trains_cached():
    now = time.time()
    if now - _cache["timestamp"] > CACHE_TTL:
        _cache["trains"] = get_prochains_passages()
        _cache["timestamp"] = now
    return _cache["trains"]

HTML = """
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
  <meta http-equiv="refresh" content="120">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-fullscreen">
  <title>Ligne V</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      height: 100%;
      overflow: hidden;
    }
    body {
      background: #0d1117;
      color: #e6edf3;
      font-family: 'Segoe UI', sans-serif;
      padding: 0.4rem;
      display: flex;
      flex-direction: column;
      height: 100vh;
    }

    /* Header */
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 0.3rem;
      border-bottom: 0.5px solid #21262d;
      flex-shrink: 0;
    }
    .badge-ligne {
      display: inline-flex; align-items: center; justify-content: center;
      width: 22px; height: 22px; border-radius: 50%;
      background: #185FA5; color: #E6F1FB;
      font-weight: 500; font-size: 12px;
      margin-right: 5px; vertical-align: middle;
    }
    header h1 { font-size: 0.85rem; font-weight: 500; }
    .update-time { font-size: 9px; color: #58a6ff; }

    /* Trains */
    .colonnes {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 0.4rem;
      margin-top: 0.3rem;
      flex-shrink: 0;
    }
    .colonne-titre { border-radius: 3px; padding: 3px 6px; text-align: center; margin-bottom: 3px; font-size: 10px; font-weight: 500; }
    .titre-versailles { background: #0c447c; color: #B5D4F4; }
    .titre-massy      { background: #173404; color: #C0DD97; }
    .table-wrap { background: #161b22; border-radius: 4px; border: 0.5px solid #21262d; overflow: hidden; }
    .table-head { display: grid; grid-template-columns: 48px 1fr 60px; font-size: 9px; color: #555f6b; text-transform: uppercase; letter-spacing: 0.3px; padding: 3px 6px; background: #0d1117; border-bottom: 0.5px solid #21262d; }
    .train-row { display: grid; grid-template-columns: 48px 1fr 60px; padding: 3px 6px; border-bottom: 0.5px solid #21262d; align-items: center; line-height: 1.1; }
    .train-row:last-child { border-bottom: none; }
    .train-ok       { background: transparent; }
    .train-late     { background: rgba(186,117,23,0.12); }
    .train-cancelled{ background: rgba(153,60,29,0.12); }
    .heure      { font-size: 13px; font-weight: 500; color: #e6edf3; }
    .mission    { font-size: 9px; color: #555f6b; }
    .retard-info { font-size: 9px; color: #BA7517; }
    .statut-ok     { font-size: 10px; font-weight: 500; color: #3fb950; }
    .statut-late   { font-size: 10px; font-weight: 500; color: #d29922; }
    .statut-cancel { font-size: 10px; font-weight: 500; color: #f85149; }
    .no-trains { padding: 0.5rem; text-align: center; color: #555f6b; font-size: 10px; }
    .error-msg { padding: 0.5rem; text-align: center; color: #f85149; font-size: 10px; }

    /* Météo */
    .meteo-section {
      border-top: 0.5px solid #21262d;
      margin-top: 0.3rem;
      padding-top: 0.3rem;
      flex-shrink: 0;
    }
    .meteo {
      background: #161b22;
      border-radius: 4px;
      border: 0.5px solid #21262d;
      padding: 0.4rem 0.6rem;
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 0.8rem;
      align-items: center;
    }
    .pac { display: flex; align-items: center; gap: 6px; border-right: 0.5px solid #21262d; padding-right: 0.8rem; }
    .pac-icon { font-size: 18px; }
    .pac-val { font-size: 18px; font-weight: 500; color: #e6edf3; line-height: 1; }
    .pac-label { font-size: 9px; color: #8b949e; margin-top: 1px; }
    .pac-source { font-size: 8px; color: #555f6b; }
    .forecast { display: grid; grid-template-columns: repeat(6, 1fr); gap: 2px; }
    .slot { text-align: center; }
    .slot .stime  { font-size: 9px; color: #555f6b; }
    .slot .sicon  { font-size: 13px; margin: 1px 0; }
    .slot .stemp  { font-size: 10px; font-weight: 500; }
    .slot .rain-ok  { font-size: 8px; color: #3fb950; }
    .slot .rain-mid { font-size: 8px; color: #d29922; }
    .slot .rain-hi  { font-size: 8px; color: #f85149; }

    /* Pluie dans l'heure — style Météo France */
    .pluie-section {
      margin-top: 0.3rem;
      background: #161b22;
      border-radius: 4px;
      border: 0.5px solid #21262d;
      padding: 0.4rem 0.6rem 0.3rem;
      flex-shrink: 0;
    }
    .pluie-header {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 0.3rem;
    }
    .pluie-titre { font-size: 9px; color: #8b949e; text-transform: uppercase; letter-spacing: 0.4px; }
    .pluie-msg   { font-size: 11px; font-weight: 600; }
    .pluie-ok    { color: #3fb950; }
    .pluie-mid   { color: #54aeff; }
    .pluie-hi    { color: #f85149; }

    /* Zone graphique + légende sur la même ligne */
    .pluie-body {
      display: flex;
      align-items: flex-end;
      gap: 8px;
    }
    .pluie-chart {
      position: relative;
      height: 36px;
      flex: 1;
    }
    /* Grille horizontale */
    .pluie-grid {
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      pointer-events: none;
    }
    .pluie-grid-line { width: 100%; border-top: 0.5px solid #21262d; }
    /* Barres */
    .pluie-bars {
      position: absolute;
      bottom: 0; left: 0; right: 0;
      height: 32px;
      display: flex;
      align-items: flex-end;
      gap: 1px;
    }
    .pluie-col { flex: 1; height: 100%; display: flex; align-items: flex-end; }
    .pluie-bar { width: 100%; border-radius: 2px 2px 0 0; }
    .rain-1 { height: 4px;  background: #d29922; }
    .rain-2 { height: 40%;  background: #54aeff; }
    .rain-3 { height: 72%;  background: #1f6feb; }
    .rain-4 { height: 100%; background: #0d419d; }

    /* Marqueur "Mtn" */
    .pluie-now {
      position: absolute;
      left: 0; bottom: 0; top: 0;
      width: 1px;
      background: #e6edf3;
      opacity: 0.4;
    }

    /* Axe temps */
    .pluie-axis {
      display: flex;
      justify-content: space-between;
      font-size: 7px;
      color: #555f6b;
      margin-top: 2px;
    }

    /* Légende intensité — colonne verticale à droite */
    .pluie-legend {
      display: flex;
      flex-direction: column;
      gap: 3px;
      flex-shrink: 0;
      padding-bottom: 1px;
    }
    .pluie-legend-item { display: flex; align-items: center; gap: 3px; font-size: 7px; color: #8b949e; }
    .pluie-legend-dot  { width: 8px; height: 4px; border-radius: 1px; flex-shrink: 0; }

    .pluie-source { font-size: 7px; color: #555f6b; margin-top: 1px; text-align: right; }
  </style>
</head>
<body>
  <header>
    <h1><span class="badge-ligne">V</span> Bièvres — Départs</h1>
    <div class="update-time">{{ now }}</div>
  </header>

  <div class="colonnes">
    <div>
      <div class="colonne-titre titre-versailles">→ Versailles</div>
      <div class="table-wrap">
        <div class="table-head"><span>Heure</span><span>Mission</span><span>Statut</span></div>
        {% if error %}<div class="error-msg">{{ error }}</div>
        {% elif not versailles %}<div class="no-trains">Aucun train</div>
        {% else %}
        {% for t in versailles %}
        <div class="train-row {{ t.css }}">
          <div class="heure">{{ t.heure }}</div>
          <div>
            <span class="mission">{{ t.mission }}</span>
            {% if t.retard_min > 0 and not t.cancelled %}<span class="retard-info"> → {{ t.heure_expected }}</span>{% endif %}
          </div>
          <div>
            {% if t.cancelled %}<span class="statut-cancel">Supprimé</span>
            {% elif t.retard_min > 0 %}<span class="statut-late">+{{ t.retard_min }}min</span>
            {% else %}<span class="statut-ok">OK</span>{% endif %}
          </div>
        </div>
        {% endfor %}
        {% endif %}
      </div>
    </div>
    <div>
      <div class="colonne-titre titre-massy">→ Massy</div>
      <div class="table-wrap">
        <div class="table-head"><span>Heure</span><span>Mission</span><span>Statut</span></div>
        {% if error %}<div class="error-msg">{{ error }}</div>
        {% elif not massy %}<div class="no-trains">Aucun train</div>
        {% else %}
        {% for t in massy %}
        <div class="train-row {{ t.css }}">
          <div class="heure">{{ t.heure }}</div>
          <div>
            <span class="mission">{{ t.mission }}</span>
            {% if t.retard_min > 0 and not t.cancelled %}<span class="retard-info"> → {{ t.heure_expected }}</span>{% endif %}
          </div>
          <div>
            {% if t.cancelled %}<span class="statut-cancel">Supprimé</span>
            {% elif t.retard_min > 0 %}<span class="statut-late">+{{ t.retard_min }}min</span>
            {% else %}<span class="statut-ok">OK</span>{% endif %}
          </div>
        </div>
        {% endfor %}
        {% endif %}
      </div>
    </div>
  </div>

  <div class="meteo-section">
    <div class="meteo">
      <div class="pac">
        <div class="pac-icon">🌡️</div>
        <div>
          <div class="pac-val">{{ temp_pac }}°C</div>
          <div class="pac-label">Temp. extérieure</div>
          <div class="pac-source">Pompe à chaleur</div>
        </div>
      </div>
      <div class="forecast">
        {% for p in previsions %}
        <div class="slot">
          <div class="stime">{{ p.heure }}</div>
          <div class="sicon">{{ p.icon }}</div>
          <div class="stemp">{{ p.temp }}°</div>
          <div class="{{ p.rain_class }}">{{ p.precip }}mm</div>
        </div>
        {% endfor %}
      </div>
    </div>
  </div>

  {% if pluie %}
  <div class="pluie-section">
    <div class="pluie-header">
      <span class="pluie-titre">{{ pluie.icon }} Pluie dans l'heure</span>
      <span class="pluie-msg {{ pluie.message_css }}">{{ pluie.message }}</span>
    </div>
    {% if pluie.slots %}
    <div class="pluie-body">
      <div class="pluie-chart">
        <div class="pluie-grid">
          <div class="pluie-grid-line"></div>
          <div class="pluie-grid-line"></div>
          <div class="pluie-grid-line"></div>
        </div>
        <div class="pluie-bars">
          <div class="pluie-now"></div>
          {% for s in pluie.slots %}
          <div class="pluie-col">
            <div class="pluie-bar rain-{{ s.rain }}" title="+{{ s.mins }}min — {{ s.label }}"></div>
          </div>
          {% endfor %}
        </div>
      </div>
      <div class="pluie-legend">
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#d29922"></div>Sec</div>
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#54aeff"></div>Faible</div>
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#1f6feb"></div>Modérée</div>
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#0d419d"></div>Forte</div>
      </div>
    </div>
    <div class="pluie-axis">
      <span>Mtn</span><span>+15</span><span>+30</span><span>+45</span><span>+60min</span>
    </div>
    <div class="pluie-source">Météo France · radar temps réel</div>
    {% endif %}
  </div>
  {% endif %}

</body>
</html>
"""

def formater(trains):
    result = []
    for t in trains[:6]:
        heure_aimed    = t["aimed"].strftime("%H:%M")    if t["aimed"]    else "--:--"
        heure_expected = t["expected"].strftime("%H:%M") if t["expected"] else "--:--"
        if t["cancelled"]:        css = "train-cancelled"
        elif t["retard_min"] > 0: css = "train-late"
        else:                     css = "train-ok"
        result.append({
            "heure":          heure_aimed,
            "heure_expected": heure_expected,
            "cancelled":      t["cancelled"],
            "retard_min":     t["retard_min"],
            "mission":        t["mission"],
            "css":            css,
        })
    return result

@app.route("/")
def index():
    now   = datetime.now(TZ).strftime("%H:%M · %d/%m/%Y")
    error = None
    versailles = []
    massy      = []
    temp_pac   = "--"
    previsions = []
    pluie      = None
    try:
        trains     = get_trains_cached()
        versailles = formater([t for t in trains if "Versailles" in t["destination"]])
        massy      = formater([t for t in trains if "Massy"      in t["destination"]])
    except Exception as e:
        error = str(e)
    try:
        t = get_temperature_pac()
        if t is not None:
            temp_pac = t
    except:
        pass
    try:
        previsions = get_previsions()
    except:
        pass
    try:
        pluie = get_pluie_heure()
    except:
        pass
    return render_template_string(HTML,
        versailles=versailles, massy=massy,
        now=now, error=error,
        temp_pac=temp_pac, previsions=previsions,
        pluie=pluie)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
