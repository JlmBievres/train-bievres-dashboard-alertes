import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template_string
from train_monitor import get_prochains_passages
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
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="120">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-fullscreen">
  <title>Ligne V - Bievres</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background: #0d1117;
      color: #e6edf3;
      font-family: 'Segoe UI', sans-serif;
      min-height: 100vh;
      padding: 2rem 1rem;
    }
    header { text-align: center; margin-bottom: 1.5rem; }
    .badge-ligne {
      display: inline-flex; align-items: center; justify-content: center;
      width: 38px; height: 38px; border-radius: 50%;
      background: #185FA5; color: #E6F1FB;
      font-weight: 500; font-size: 20px;
      margin-right: 8px; vertical-align: middle;
    }
    header h1 { font-size: 1.6rem; font-weight: 500; margin-bottom: 6px; }
    .subtitle   { font-size: 13px; color: #8b949e; margin-bottom: 4px; }
    .update-time { font-size: 12px; color: #58a6ff; margin-bottom: 2px; }
    .cache-info  { font-size: 11px; color: #555f6b; }

    .colonnes {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 1.5rem;
      max-width: 900px;
      margin: 0 auto;
    }
    @media (max-width: 600px) {
      .colonnes { grid-template-columns: 1fr; }
    }

    .colonne-titre {
      border-radius: 6px;
      padding: 8px 12px;
      text-align: center;
      margin-bottom: 10px;
      font-size: 13px;
      font-weight: 500;
    }
    .titre-versailles { background: #0c447c; color: #B5D4F4; }
    .titre-massy      { background: #173404; color: #C0DD97; }

    .table-wrap {
      background: #161b22;
      border-radius: 8px;
      border: 0.5px solid #21262d;
      overflow: hidden;
    }
    .table-head {
      display: grid;
      grid-template-columns: 1fr 1fr;
      font-size: 11px;
      color: #555f6b;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      padding: 6px 12px;
      background: #0d1117;
      border-bottom: 0.5px solid #21262d;
    }
    .train-row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      padding: 10px 12px;
      border-bottom: 0.5px solid #21262d;
      align-items: center;
    }
    .train-row:last-child { border-bottom: none; }
    .train-ok       { background: transparent; }
    .train-late     { background: rgba(186,117,23,0.12); }
    .train-cancelled{ background: rgba(153,60,29,0.12); }

    .heure      { font-size: 18px; font-weight: 500; color: #e6edf3; }
    .heure-prev { font-size: 11px; color: #BA7517; margin-top: 2px; }
    .mission    { font-size: 11px; color: #555f6b; margin-top: 1px; }

    .statut-ok     { font-size: 12px; font-weight: 500; color: #3fb950; }
    .statut-late   { font-size: 12px; font-weight: 500; color: #d29922; }
    .statut-cancel { font-size: 12px; font-weight: 500; color: #f85149; }

    .no-trains { padding: 1.5rem; text-align: center; color: #555f6b; font-size: 13px; }
    .error-msg { padding: 1.5rem; text-align: center; color: #f85149; font-size: 13px; }

    .legende {
      display: flex; gap: 1.5rem; justify-content: center;
      margin-top: 1.5rem; flex-wrap: wrap;
    }
    .legende-item { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #8b949e; }
    .legende-dot  { width: 12px; height: 12px; border-radius: 2px; }

    footer { text-align: center; margin-top: 1.5rem; font-size: 11px; color: #555f6b; }
  </style>
</head>
<body>
  <header>
    <h1><span class="badge-ligne">V</span> Bièvres — Départs</h1>
    <div class="subtitle">Ligne V · Prochains départs en temps réel</div>
    <div class="update-time">Mis à jour : {{ now }}</div>
    <div class="cache-info">Données rafraîchies toutes les 2 minutes</div>
  </header>

  <div class="colonnes">

    <!-- Versailles -->
    <div>
      <div class="colonne-titre titre-versailles">→ Versailles Chantiers</div>
      <div class="table-wrap">
        <div class="table-head"><span>Heure</span><span>Statut</span></div>
        {% if error %}
        <div class="error-msg">Erreur : {{ error }}</div>
        {% elif not versailles %}
        <div class="no-trains">Aucun train à venir</div>
        {% else %}
        {% for t in versailles %}
        <div class="train-row {{ t.css }}">
          <div>
            <div class="heure">{{ t.heure }}</div>
            {% if t.retard_min > 0 and not t.cancelled %}
            <div class="heure-prev">prévu {{ t.heure_expected }}</div>
            {% endif %}
            {% if t.mission %}<div class="mission">{{ t.mission }}</div>{% endif %}
          </div>
          <div>
            {% if t.cancelled %}<span class="statut-cancel">✗ Supprimé</span>
            {% elif t.retard_min > 0 %}<span class="statut-late">▲ +{{ t.retard_min }} min</span>
            {% else %}<span class="statut-ok">✓ À l'heure</span>{% endif %}
          </div>
        </div>
        {% endfor %}
        {% endif %}
      </div>
    </div>

    <!-- Massy -->
    <div>
      <div class="colonne-titre titre-massy">→ Massy-Palaiseau</div>
      <div class="table-wrap">
        <div class="table-head"><span>Heure</span><span>Statut</span></div>
        {% if error %}
        <div class="error-msg">Erreur : {{ error }}</div>
        {% elif not massy %}
        <div class="no-trains">Aucun train à venir</div>
        {% else %}
        {% for t in massy %}
        <div class="train-row {{ t.css }}">
          <div>
            <div class="heure">{{ t.heure }}</div>
            {% if t.retard_min > 0 and not t.cancelled %}
            <div class="heure-prev">prévu {{ t.heure_expected }}</div>
            {% endif %}
            {% if t.mission %}<div class="mission">{{ t.mission }}</div>{% endif %}
          </div>
          <div>
            {% if t.cancelled %}<span class="statut-cancel">✗ Supprimé</span>
            {% elif t.retard_min > 0 %}<span class="statut-late">▲ +{{ t.retard_min }} min</span>
            {% else %}<span class="statut-ok">✓ À l'heure</span>{% endif %}
          </div>
        </div>
        {% endfor %}
        {% endif %}
      </div>
    </div>

  </div>

  <div class="legende">
    <div class="legende-item">
      <div class="legende-dot" style="background:#1a3a1a;"></div> À l'heure
    </div>
    <div class="legende-item">
      <div class="legende-dot" style="background:#3a2a0a;"></div> Retard
    </div>
    <div class="legende-item">
      <div class="legende-dot" style="background:#3a1a0a;"></div> Supprimé
    </div>
  </div>

  <footer>Données : Île-de-France Mobilités</footer>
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
    now   = datetime.now(TZ).strftime("%H:%M:%S le %d/%m/%Y")
    error = None
    versailles = []
    massy      = []
    try:
        trains     = get_trains_cached()
        versailles = formater([t for t in trains if "Versailles" in t["destination"]])
        massy      = formater([t for t in trains if "Massy"      in t["destination"]])
    except Exception as e:
        error = str(e)
    return render_template_string(HTML, versailles=versailles, massy=massy, now=now, error=error)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
