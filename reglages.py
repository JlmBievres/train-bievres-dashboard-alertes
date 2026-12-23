"""
Page /reglages : pause pour les congés, horaires, jours, ntfy.
Accessible depuis le téléphone : http://IP_DU_PI:5000/reglages
"""

from datetime import datetime

from flask import Blueprint, redirect, render_template_string, request, url_for

import settings
from train_monitor import envoyer_bulletin

bp = Blueprint("reglages", __name__, url_prefix="/reglages")

MESSAGES = {
    "ok_enregistre": ("Réglages enregistrés.", False),
    "ok_on":         ("Alertes réactivées.", False),
    "ok_off":        ("Alertes désactivées.", False),
    "ok_conge":      ("Période de congés ajoutée.", False),
    "ok_suppr":      ("Période supprimée.", False),
    "ok_test":       ("Notification de test envoyée : regarde ton téléphone.", False),
    "ok_bulletin":   ("Bulletin envoyé.", False),
    "err":           ("Erreur", True),
    "err_envoi":     ("Échec de l'envoi", True),
}

PAGE = """
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Réglages des alertes</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background:#0d1117; color:#e6edf3; font-family:'Segoe UI',sans-serif;
         padding:1rem; max-width:640px; margin:0 auto; line-height:1.4; }
  a.retour { color:#58a6ff; font-size:.85rem; text-decoration:none; }
  h1 { font-size:1.25rem; font-weight:500; margin:.3rem 0 .2rem; }
  .card { background:#161b22; border:.5px solid #21262d; border-radius:8px;
          padding:.9rem; margin-top:.8rem; }
  .card h2 { font-size:.75rem; text-transform:uppercase; letter-spacing:.5px;
             color:#8b949e; font-weight:500; margin-bottom:.6rem; }
  label { display:block; font-size:.85rem; color:#8b949e; margin:.7rem 0 .25rem; }
  input[type=text], input[type=date], input[type=number], select {
    width:100%; background:#0d1117; color:#e6edf3; border:1px solid #30363d;
    border-radius:6px; padding:.6rem; font-size:1rem; min-height:44px; }
  .choix { display:flex; flex-wrap:wrap; gap:.4rem; }
  .choix label { display:flex; align-items:center; gap:.4rem; margin:0; color:#e6edf3;
                 background:#0d1117; border:1px solid #30363d; border-radius:6px;
                 padding:.5rem .75rem; min-height:44px; font-size:.95rem; }
  .btn { display:block; width:100%; background:#238636; color:#fff; border:0;
         border-radius:6px; padding:.7rem 1rem; font-size:1rem; min-height:44px;
         cursor:pointer; margin-top:.8rem; }
  .btn.sec  { background:#21262d; }
  .btn.warn { background:#9a6700; }
  .btn.petit { width:auto; margin:0; padding:.4rem .8rem; min-height:36px; font-size:.85rem; }
  .msg { padding:.7rem .9rem; border-radius:6px; margin-top:.8rem; font-size:.95rem; }
  .msg.ok  { background:#12261e; border:1px solid #238636; }
  .msg.err { background:#2d1517; border:1px solid #da3633; }
  .etat { font-size:1.15rem; font-weight:500; }
  .etat.actif { color:#3fb950; } .etat.conges { color:#d29922; } .etat.desactive { color:#f85149; }
  .sous { font-size:.85rem; color:#8b949e; margin-top:.2rem; }
  .conge { display:flex; justify-content:space-between; align-items:center; gap:.6rem;
           padding:.5rem 0; border-bottom:.5px solid #21262d; }
  .journal { font-family:monospace; font-size:.75rem; color:#8b949e; word-break:break-word; }
  .journal div { padding:.15rem 0; }
</style>
</head>
<body>
<a class="retour" href="/">← Retour à l'affichage</a>
<h1>Réglages des alertes</h1>

{% if msg %}
<div class="msg {{ 'err' if msg[1] else 'ok' }}">{{ msg[0] }}{% if detail %} : {{ detail }}{% endif %}</div>
{% endif %}

<div class="card">
  <h2>État</h2>
  <div class="etat {{ st.etat }}">{{ st.long }}</div>
  <div class="sous">Prochaine alerte : {{ prochaine }}</div>
  <form method="post" action="{{ url_for('reglages.interrupteur') }}">
    {% if cfg.enabled %}<button class="btn warn">Désactiver toutes les alertes</button>
    {% else %}<button class="btn">Réactiver les alertes</button>{% endif %}
  </form>
</div>

<div class="card">
  <h2>Congés : alertes en pause</h2>
  {% for v in conges %}
  <div class="conge">
    <div>{{ v.debut }} → {{ v.fin }}{% if v.label %} · {{ v.label }}{% endif %}
      <div class="sous">{{ v.etat }}</div></div>
    <form method="post" action="{{ url_for('reglages.conge_supprimer') }}">
      <input type="hidden" name="index" value="{{ v.idx }}">
      <button class="btn sec petit">Supprimer</button>
    </form>
  </div>
  {% else %}
  <div class="sous">Aucune période de congés prévue.</div>
  {% endfor %}
  <form method="post" action="{{ url_for('reglages.conge_ajouter') }}">
    <label for="start">Premier jour d'absence</label>
    <input type="date" id="start" name="start" required>
    <label for="end">Dernier jour d'absence (inclus)</label>
    <input type="date" id="end" name="end" required>
    <label for="label">Libellé (facultatif)</label>
    <input type="text" id="label" name="label" maxlength="40" placeholder="Vacances de Noël">
    <button class="btn">Ajouter la période</button>
  </form>
  <div class="sous" style="margin-top:.6rem">Les alertes reprennent le lendemain du dernier jour d'absence.</div>
</div>

<form method="post" action="{{ url_for('reglages.enregistrer') }}">
<div class="card">
  <h2>Planning</h2>
  <label for="times">Horaires d'envoi (séparés par des virgules)</label>
  <input type="text" id="times" name="times" value="{{ cfg.times|join(', ') }}" placeholder="06:30, 06:45, 06:55">
  <label>Jours</label>
  <div class="choix">
    {% for nom in jours %}
    <label><input type="checkbox" name="days" value="{{ loop.index0 }}" {{ 'checked' if loop.index0 in cfg.days }}> {{ nom }}</label>
    {% endfor %}
  </div>
  <label for="mode">Contenu</label>
  <select id="mode" name="mode">
    {% for cle, txt in modes.items() %}<option value="{{ cle }}" {{ 'selected' if cfg.mode == cle }}>{{ txt }}</option>{% endfor %}
  </select>
  <label for="seuil">Retard à signaler à partir de (minutes)</label>
  <input type="number" id="seuil" name="delay_threshold" min="1" max="60" value="{{ cfg.delay_threshold }}">
  <label>Directions</label>
  <div class="choix">
    {% for cle, txt in directions.items() %}
    <label><input type="checkbox" name="directions" value="{{ cle }}" {{ 'checked' if cle in cfg.directions }}> {{ txt }}</label>
    {% endfor %}
  </div>
</div>

<div class="card">
  <h2>Notification ntfy</h2>
  <label for="server">Serveur</label>
  <input type="text" id="server" name="server" value="{{ cfg.ntfy.server }}" autocapitalize="none">
  <label for="topic">Topic (c'est un peu ton mot de passe : choisis-le difficile à deviner)</label>
  <input type="text" id="topic" name="topic" value="{{ cfg.ntfy.topic }}" autocapitalize="none">
  <label for="priority">Priorité</label>
  <select id="priority" name="priority">
    {% for n, txt in priorites.items() %}<option value="{{ n }}" {{ 'selected' if cfg.ntfy.priority == n }}>{{ txt }}</option>{% endfor %}
  </select>
  <button class="btn">Enregistrer les réglages</button>
</div>
</form>

<div class="card">
  <h2>Essais</h2>
  <form method="post" action="{{ url_for('reglages.test') }}">
    <button class="btn sec" style="margin-top:0">Envoyer une notification de test</button>
  </form>
  <form method="post" action="{{ url_for('reglages.bulletin') }}">
    <button class="btn sec">Envoyer le bulletin maintenant</button>
  </form>
  <div class="sous" style="margin-top:.5rem">Le bulletin interroge l'API IDFM (1 appel sur ton quota quotidien).</div>
</div>

<div class="card">
  <h2>Derniers événements</h2>
  <div class="journal">
    {% for l in journal %}<div>{{ l }}</div>{% else %}<div>Rien pour l'instant.</div>{% endfor %}
  </div>
</div>
</body>
</html>
"""


def _retour(code, detail=""):
    return redirect(url_for("reglages.page", msg=code, detail=str(detail)[:200]))


@bp.route("/", methods=["GET"], strict_slashes=False)
def page():
    cfg = settings.charger()
    now = datetime.now(settings.TZ)
    prochaine = settings.prochaine_alerte(cfg, now)
    if prochaine:
        prochaine_txt = f"{settings.date_fr(prochaine.date())} à {prochaine:%H:%M}"
    else:
        prochaine_txt = "aucune (alertes désactivées)" if not cfg["enabled"] else "aucune"

    conges = []
    for idx, p in enumerate(cfg["vacations"]):
        debut, fin = settings._date(p["start"]), settings._date(p["end"])
        if fin < now.date():
            continue  # période passée : on ne l'affiche plus
        en_cours = debut <= now.date()
        conges.append({
            "idx": idx, "label": p["label"],
            "debut": debut.strftime("%d/%m/%Y"), "fin": fin.strftime("%d/%m/%Y"),
            "etat": "en cours" if en_cours else f"dans {(debut - now.date()).days} jour(s)",
        })

    code = request.args.get("msg")
    return render_template_string(
        PAGE, cfg=cfg, st=settings.statut(cfg, now), prochaine=prochaine_txt,
        conges=conges, jours=settings.JOURS_COURTS, modes=settings.MODES,
        directions=settings.DIRECTIONS, priorites=settings.PRIORITES,
        msg=MESSAGES.get(code), detail=request.args.get("detail", ""),
        journal=settings.journal_recent(8),
    )


@bp.route("/interrupteur", methods=["POST"])
def interrupteur():
    cfg = settings.charger()
    cfg["enabled"] = not cfg["enabled"]
    settings.sauver(cfg)
    return _retour("ok_on" if cfg["enabled"] else "ok_off")


@bp.route("/enregistrer", methods=["POST"])
def enregistrer():
    cfg = settings.charger()
    f = request.form
    try:
        cfg["times"] = settings.valider_horaires(f.get("times", ""))

        jours = sorted({int(j) for j in f.getlist("days") if j.isdigit() and 0 <= int(j) <= 6})
        if not jours:
            raise ValueError("Choisis au moins un jour.")
        cfg["days"] = jours

        if f.get("mode") not in settings.MODES:
            raise ValueError("Contenu invalide.")
        cfg["mode"] = f["mode"]

        try:
            seuil = int(f.get("delay_threshold", ""))
        except ValueError:
            raise ValueError("Seuil de retard invalide.")
        if not 1 <= seuil <= 60:
            raise ValueError("Le seuil de retard doit être entre 1 et 60 minutes.")
        cfg["delay_threshold"] = seuil

        dirs = [d for d in settings.DIRECTIONS if d in f.getlist("directions")]
        if not dirs:
            raise ValueError("Choisis au moins une direction.")
        cfg["directions"] = dirs

        cfg["ntfy"] = settings.valider_ntfy(f.get("server"), f.get("topic"), f.get("priority"))
    except ValueError as e:
        return _retour("err", e)
    settings.sauver(cfg)
    return _retour("ok_enregistre")


@bp.route("/conges/ajouter", methods=["POST"])
def conge_ajouter():
    cfg = settings.charger()
    debut = settings._date(request.form.get("start"))
    fin = settings._date(request.form.get("end"))
    if not debut or not fin:
        return _retour("err", "Dates invalides.")
    if fin < debut:
        return _retour("err", "Le dernier jour doit être après le premier jour.")
    aujourd = datetime.now(settings.TZ).date()
    cfg["vacations"] = [p for p in cfg["vacations"] if settings._date(p["end"]) >= aujourd]
    cfg["vacations"].append({"start": debut.isoformat(), "end": fin.isoformat(),
                             "label": request.form.get("label", "").strip()[:40]})
    settings.sauver(cfg)
    return _retour("ok_conge")


@bp.route("/conges/supprimer", methods=["POST"])
def conge_supprimer():
    cfg = settings.charger()
    try:
        del cfg["vacations"][int(request.form.get("index", ""))]
    except (ValueError, IndexError):
        return _retour("err", "Période introuvable.")
    settings.sauver(cfg)
    return _retour("ok_suppr")


@bp.route("/test", methods=["POST"])
def test():
    ok, info = settings.envoyer_ntfy("Ligne V · test", "Notification de test : tout fonctionne.",
                                     tags=["white_check_mark"])
    return _retour("ok_test") if ok else _retour("err_envoi", info)


@bp.route("/bulletin", methods=["POST"])
def bulletin():
    ok, info = envoyer_bulletin()
    return _retour("ok_bulletin", info) if ok else _retour("err_envoi", info)
