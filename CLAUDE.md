# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Dashboard web temps réel affiché sur un écran fixe à Bièvres, tournant sur un Raspberry Pi. Il montre les prochains trains Ligne V (Bièvres → Versailles / Massy), la météo extérieure et le radar pluie. Pas de tests automatisés, pas de base de données.

## Développement local

```bash
# Créer le venv et installer les dépendances
python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Linux/Mac (Raspberry Pi)
pip install flask requests meteofrance-api

# Lancer le serveur en local
python app.py
# → http://localhost:5000
```

`secrets.py` doit exister localement (non commité) avec :
```python
IDFM_API_KEY = "..."   # API Île-de-France Mobilités
HA_URL   = "http://192.168.0.44:8123"
HA_TOKEN = "..."       # Long-lived token Home Assistant
```

## Déploiement sur le Raspberry Pi

```bash
bash deploy.sh
```

Le script tente un `rsync` (absent sur Windows) puis redémarre le service systemd `train-bievres` via SSH. Sur Windows, utiliser `scp` à la place :

```bash
scp app.py meteo.py train_monitor.py jlmbievres@192.168.0.46:/home/jlmbievres/train_bievres/
ssh jlmbievres@192.168.0.46 "sudo systemctl restart train-bievres"
```

Pour surveiller les logs sur le Pi :
```bash
ssh jlmbievres@192.168.0.46 "journalctl -u train-bievres -f"
```

## Architecture

Code applicatif (voir aussi les fichiers d'alertes ci-dessous) :

| Fichier | Rôle |
|---|---|
| `app.py` | Flask + HTML/CSS/JS inline, logique de présentation, cache trains 120 s |
| `train_monitor.py` | Appel API IDFM (PRIM), parsing des horaires, alertes ntfy |
| `meteo.py` | Température via Home Assistant, prévisions Open-Meteo, radar pluie Météo France |

### Flux de données

```
Navigateur  ──(auto-refresh 120s)──►  Flask /  (app.py)
                                           │
                    ┌──────────────────────┤
                    ▼                      ▼
             train_monitor.py          meteo.py
             API IDFM/PRIM         HA + Open-Meteo
             cache 120 s           + MétéoFrance (1–10 min)
```

Le HTML est une chaîne inline dans `app.py` (variable `HTML`), rendue avec `render_template_string`. Aucun fichier template séparé.

### Colonne "Dans" — countdown JS (client-side)

La durée restante est calculée côté navigateur via `setInterval(updateCountdowns, 60000)` et affichée dans une colonne dédiée entre "Train" et "Statut". La grille CSS est `60px 0.6fr 72px 68px`.

Chaque `.train-row` porte un attribut `data-depart="HH:MM"` (heure réelle : `heure_expected` si retard, sinon `heure_aimed`). Le JS calcule `diffMin` sans saut au lendemain — les valeurs négatives (-3 à 0) affichent "à quai". Couleurs :

| Durée | Couleur CSS |
|---|---|
| > 10 min | `.cd-green` (#3fb950) |
| 6 – 10 min | `.cd-orange` (#d29922) |
| ≤ 5 min ou "à quai" | `.cd-red` (#f85149) |

### Caches

- Trains (IDFM) : 120 s (variable globale `_cache` dans `app.py`)
- Température PAC (Home Assistant) : 120 s
- Prévisions météo (Open-Meteo) : 600 s
- Radar pluie (Météo France) : 60 s

### Alertes ntfy (remplace WhatsApp/CallMeBot)

Les alertes du matin passent par ntfy (publication JSON UTF-8, priorité 4 par défaut). Réglages dans `config.json` (créé automatiquement, non commité), modifiables via la page `http://192.168.0.46:5000/reglages` : interrupteur général, périodes de congés (alertes en pause, reprise le lendemain du dernier jour), horaires, jours, mode « toujours » ou « seulement perturbations », topic ntfy.

| Fichier | Rôle |
|---|---|
| `settings.py` | Lecture/écriture de `config.json`, règles (jour, heure, congés), envoi ntfy |
| `reglages.py` | Blueprint Flask `/reglages` |
| `train_monitor.py` | `--tick` (cron chaque minute), `--maintenant`, `--test`, `--statut` |

Cron sur le Pi (remplace les anciennes lignes `--alerte`) :
```
* * * * * /home/jlmbievres/train_bievres/venv/bin/python /home/jlmbievres/train_bievres/train_monitor.py --tick >> /home/jlmbievres/train_bievres/cron.log 2>&1
```
`--tick` n'appelle l'API IDFM que lorsqu'une alerte doit réellement partir (le quota de 1000 appels/jour n'est pas entamé). `deploy.sh` n'écrase jamais `config.json` ni `state.json`.

## Points d'attention

- **`secrets.py` n'est jamais commité** — le `.gitignore` l'exclut explicitement.
- La page HTML est auto-refresh toutes les 2 minutes (`<meta http-equiv="refresh" content="120">`). Le JS countdown met à jour l'affichage toutes les 60 s entre ces rafraîchissements.
- Le filtrage des destinations se fait par `"Versailles" in destination` et `"Massy" in destination` — si l'API IDFM renvoie un libellé différent, les trains n'apparaîtront pas.
- Home Assistant doit être accessible depuis le Pi sur `192.168.0.44:8123` pour la température PAC.
