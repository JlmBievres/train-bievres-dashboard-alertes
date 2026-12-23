import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template_string
from train_monitor import get_prochains_passages
import settings
from reglages import bp as reglages_bp
from meteo import get_temperature_pac, get_previsions, get_pluie_heure
from datetime import datetime
from zoneinfo import ZoneInfo

app = Flask(__name__)
app.register_blueprint(reglages_bp)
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

    .badge-ligne {
      display: inline-flex; align-items: center; justify-content: center;
      width: 16px; height: 16px; border-radius: 50%;
      background: #185FA5; color: #E6F1FB;
      font-weight: 700; font-size: 10px;
      margin-right: 3px; vertical-align: middle;
    }

    /* Layout principal : trains × 2 + météo */
    .colonnes {
      display: grid;
      grid-template-columns: 1fr 1fr auto;
      gap: 0.4rem;
      margin-top: 0.3rem;
      flex: 1;
      min-height: 0;
    }

    /* Trains */
    .colonne-titre { border-radius: 3px; padding: 3px 6px; margin-bottom: 3px; font-weight: 500; }
    .titre-versailles { background: #0c447c; color: #B5D4F4; }
    .titre-massy      { background: #173404; color: #C0DD97; }
    .ct-top { display: flex; align-items: center; justify-content: space-between; font-size: 12px; opacity: 0.85; margin-bottom: 2px; }
    .ct-dest { font-size: 16px; font-weight: 700; }
    .ct-time { font-size: 11px; opacity: 0.75; }
    .table-wrap { background: #161b22; border-radius: 4px; border: 0.5px solid #21262d; overflow: hidden; }
    .table-head { display: grid; grid-template-columns: 60px 0.6fr 72px 68px; font-size: 11px; color: #555f6b; text-transform: uppercase; letter-spacing: 0.3px; padding: 4px 8px; background: #0d1117; border-bottom: 0.5px solid #21262d; }
    .train-row { display: grid; grid-template-columns: 60px 0.6fr 72px 68px; padding: 7px 8px; border-bottom: 0.5px solid #21262d; align-items: center; line-height: 1.2; }
    .train-row:last-child { border-bottom: none; }
    .train-ok       { background: transparent; }
    .train-late     { background: rgba(186,117,23,0.12); }
    .train-cancelled{ background: rgba(153,60,29,0.12); }
    .heure      { font-size: 22px; font-weight: 600; color: #e6edf3; }
    .duree      { font-size: 22px; font-weight: 600; white-space: nowrap; text-align: center; }
    .cd-green   { color: #3fb950; }
    .cd-orange  { color: #d29922; }
    .cd-red     { color: #f85149; }
    .mission    { font-size: 12px; color: #555f6b; }
    .retard-info { font-size: 12px; color: #BA7517; }
    .statut-ok, .statut-late, .statut-cancel {
      display: flex; align-items: center; justify-content: flex-end; gap: 6px; font-size: 18px; font-weight: 600;
    }
    .statut-ok     { color: #3fb950; }
    .statut-late   { color: #d29922; }
    .statut-cancel { color: #f85149; font-size: 15px; }
    .dot {
      display: inline-block; width: 12px; height: 12px;
      border-radius: 50%; flex-shrink: 0;
    }
    .statut-ok   .dot { background: #3fb950; box-shadow: 0 0 7px #3fb95099; }
    .statut-late .dot { background: #d29922; box-shadow: 0 0 7px #d2992299; }
    .statut-cancel .dot { background: #f85149; box-shadow: 0 0 7px #f8514999; }
    .no-trains { padding: 0.5rem; text-align: center; color: #555f6b; font-size: 12px; }
    .error-msg { padding: 0.5rem; text-align: center; color: #f85149; font-size: 12px; }

    /* Colonne météo (droite) */
    .col-meteo {
      display: flex;
      flex-direction: column;
      gap: 3px;
      width: 100px;
    }
    .titre-meteo { background: #1a2535; color: #8bb8d4; }
    .pac-val   { font-size: 26px; font-weight: 700; color: #e6edf3; line-height: 1; }
    .pac-label { font-size: 10px; color: #8b949e; }
    .forecast-card {
      background: #161b22;
      border-radius: 4px;
      border: 0.5px solid #21262d;
      padding: 4px 7px;
      display: flex;
      flex-direction: column;
      justify-content: space-evenly;
      flex: 1;
    }
    .frow { display: flex; align-items: center; gap: 5px; padding: 2px 0; }
    .frow .ft    { font-size: 13px; color: #555f6b; width: 26px; flex-shrink: 0; }
    .frow .fi    { font-size: 20px; line-height: 1; }
    .frow .ftemp { font-size: 22px; font-weight: 600; }

    /* Pluie dans l'heure — ligne colorée */
    .pluie-wrap {
      flex-shrink: 0;
      margin-top: 0.3rem;
    }
    .pluie-header {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 3px;
    }
    .pluie-titre { font-size: 8px; color: #8b949e; text-transform: uppercase; letter-spacing: 0.3px; }
    .pluie-msg   { font-size: 10px; font-weight: 600; }
    .pluie-ok    { color: #d29922; }
    .pluie-mid   { color: #54aeff; }
    .pluie-hi    { color: #f85149; }
    .pluie-body  { display: flex; align-items: center; gap: 8px; }
    .pluie-chart-wrap { flex: 1; }
    .pluie-line  { display: flex; height: 16px; border-radius: 4px; overflow: hidden; gap: 1px; }
    .pseg        { flex: 1; border-radius: 2px; }
    .rain-1      { background: #d29922; }
    .rain-2      { background: #54aeff; }
    .rain-3      { background: #1f6feb; }
    .rain-4      { background: #0d419d; }
    .pluie-axis  { display: flex; justify-content: space-between; font-size: 8px; color: #555f6b; margin-top: 2px; }
    .pluie-source { font-size: 7px; color: #555f6b; text-align: right; margin-top: 1px; }
    .pluie-legend { display: flex; flex-direction: column; gap: 2px; flex-shrink: 0; }
    .pluie-legend-item { display: flex; align-items: center; gap: 4px; font-size: 9px; color: #8b949e; white-space: nowrap; }
    .pluie-legend-dot  { width: 10px; height: 6px; border-radius: 2px; flex-shrink: 0; }
  </style>
</head>
<body>
  <div class="colonnes">

    <!-- Versailles -->
    <div>
      <div class="colonne-titre titre-versailles">
        <div class="ct-top"><span><span class="badge-ligne">V</span> Bièvres Départs</span><span class="ct-time">{{ now }}{% if pause_txt %} · <span style="color:#d29922">{{ pause_txt }}</span>{% endif %}</span></div>
        <div class="ct-dest">→ Versailles</div>
      </div>
      <div class="table-wrap">
        <div class="table-head"><span>Heure</span><span>Train</span><span style="text-align:center">Dans</span><span style="text-align:right">Statut</span></div>
        {% if error %}<div class="error-msg">{{ error }}</div>
        {% elif not versailles %}<div class="no-trains">Aucun train</div>
        {% else %}{% for t in versailles %}
        <div class="train-row {{ t.css }}"{% if t.depart_reel %} data-depart="{{ t.depart_reel }}"{% endif %}>
          <div class="heure">{{ t.heure }}</div>
          <div><span class="mission">{{ t.mission }}</span>{% if t.retard_min > 0 and not t.cancelled %}<span class="retard-info"> → {{ t.heure_expected }}</span>{% endif %}</div>
          <div class="duree">{% if not t.cancelled %}<span class="countdown"></span>{% endif %}</div>
          <div>{% if t.cancelled %}<span class="statut-cancel"><span class="dot"></span>Supprimé</span>{% elif t.retard_min > 0 %}<span class="statut-late"><span class="dot"></span>+{{ t.retard_min }}m</span>{% else %}<span class="statut-ok"><span class="dot"></span>OK</span>{% endif %}</div>
        </div>
        {% endfor %}{% endif %}
      </div>
    </div>

    <!-- Massy -->
    <div>
      <div class="colonne-titre titre-massy">
        <div class="ct-top"><span><span class="badge-ligne">V</span> Bièvres Départs</span></div>
        <div class="ct-dest">→ Massy</div>
      </div>
      <div class="table-wrap">
        <div class="table-head"><span>Heure</span><span>Train</span><span style="text-align:center">Dans</span><span style="text-align:right">Statut</span></div>
        {% if error %}<div class="error-msg">{{ error }}</div>
        {% elif not massy %}<div class="no-trains">Aucun train</div>
        {% else %}{% for t in massy %}
        <div class="train-row {{ t.css }}"{% if t.depart_reel %} data-depart="{{ t.depart_reel }}"{% endif %}>
          <div class="heure">{{ t.heure }}</div>
          <div><span class="mission">{{ t.mission }}</span>{% if t.retard_min > 0 and not t.cancelled %}<span class="retard-info"> → {{ t.heure_expected }}</span>{% endif %}</div>
          <div class="duree">{% if not t.cancelled %}<span class="countdown"></span>{% endif %}</div>
          <div>{% if t.cancelled %}<span class="statut-cancel"><span class="dot"></span>Supprimé</span>{% elif t.retard_min > 0 %}<span class="statut-late"><span class="dot"></span>+{{ t.retard_min }}m</span>{% else %}<span class="statut-ok"><span class="dot"></span>OK</span>{% endif %}</div>
        </div>
        {% endfor %}{% endif %}
      </div>
    </div>

    <!-- Météo (colonne droite) -->
    <div class="col-meteo">
      <div class="colonne-titre titre-meteo">
        <div class="ct-top"><span>🌡️ Extérieur</span></div>
        <div class="ct-dest" style="font-size:26px; font-weight:700; letter-spacing:-1px; line-height:1.1;">{{ temp_pac }}°C</div>
      </div>
      <div class="forecast-card">
        {% for p in previsions %}
        <div class="frow">
          <span class="ft">{{ p.heure }}</span>
          <span class="fi">{{ p.icon }}</span>
          <span class="ftemp">{{ p.temp }}°</span>
        </div>
        {% endfor %}
      </div>
    </div>

  </div>

  <!-- Pluie dans l'heure -->
  {% if pluie and pluie.slots %}
  <div class="pluie-wrap">
    <div class="pluie-header">
      <span class="pluie-titre">{{ pluie.icon }} Pluie dans l'heure</span>
      <span class="pluie-msg {{ pluie.message_css }}">{{ pluie.message }}</span>
    </div>
    <div class="pluie-body">
      <div class="pluie-chart-wrap">
        <div class="pluie-line">
          {% for s in pluie.slots %}<div class="pseg rain-{{ s.rain }}" title="+{{ s.mins }}min — {{ s.label }}"></div>{% endfor %}
        </div>
        <div class="pluie-axis"><span>Mtn</span><span>+15</span><span>+30</span><span>+45</span><span>+60min</span></div>
      </div>
      <div class="pluie-legend">
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#d29922"></div>Sec</div>
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#54aeff"></div>Faible</div>
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#1f6feb"></div>Modérée</div>
        <div class="pluie-legend-item"><div class="pluie-legend-dot" style="background:#0d419d"></div>Forte</div>
      </div>
    </div>
    <div class="pluie-source">Météo France · radar temps réel</div>
  </div>
  {% endif %}

  <script>
  function updateCountdowns() {
    var now = new Date();
    document.querySelectorAll('[data-depart]').forEach(function(row) {
      var parts = row.dataset.depart.split(':');
      var dep = new Date(now);
      dep.setHours(parseInt(parts[0], 10), parseInt(parts[1], 10), 0, 0);
      var diffMin = Math.ceil((dep - now) / 60000);
      var el = row.querySelector('.countdown');
      if (!el) return;
      el.className = 'countdown';
      if (diffMin < -3) {
        el.textContent = '';
      } else if (diffMin <= 1) {
        el.textContent = 'à quai';
        el.classList.add('cd-red');
      } else if (diffMin <= 5) {
        el.textContent = diffMin + ' min';
        el.classList.add('cd-red');
      } else if (diffMin <= 10) {
        el.textContent = diffMin + ' min';
        el.classList.add('cd-orange');
      } else {
        el.textContent = diffMin + ' min';
        el.classList.add('cd-green');
      }
    });
  }
  updateCountdowns();
  setInterval(updateCountdowns, 60000);
  </script>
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
        if not t["cancelled"]:
            depart_reel = heure_expected if t["retard_min"] > 0 else heure_aimed
        else:
            depart_reel = ""
        result.append({
            "heure":          heure_aimed,
            "heure_expected": heure_expected,
            "cancelled":      t["cancelled"],
            "retard_min":     t["retard_min"],
            "mission":        t["mission"],
            "css":            css,
            "depart_reel":    depart_reel,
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
    pause_txt = ""
    try:
        st = settings.statut(settings.charger(), datetime.now(TZ))
        if st["etat"] != "actif":
            pause_txt = "🔕 " + st["court"]
    except Exception:
        pass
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
        pluie=pluie, pause_txt=pause_txt)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
