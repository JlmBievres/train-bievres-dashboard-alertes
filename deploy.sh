#!/bin/bash
# Déploie l'app sur le Raspberry Pi et redémarre le service

PI_USER="jlmbievres"
PI_HOST="192.168.0.46"
PI_PATH="/home/jlmbievres/train_bievres"

echo "==> Envoi des fichiers..."
rsync -av --exclude='venv/' --exclude='__pycache__/' --exclude='*.pyc' \
  --exclude='.git/' --exclude='secrets.py' --exclude='config.json' --exclude='state.json' --exclude='app old.py' \
  ./ "$PI_USER@$PI_HOST:$PI_PATH/"

echo "==> Redémarrage du service..."
ssh "$PI_USER@$PI_HOST" "sudo systemctl restart train-bievres"

echo "==> Statut :"
ssh "$PI_USER@$PI_HOST" "sudo systemctl status train-bievres --no-pager -l"
