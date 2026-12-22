#!/bin/bash
# ecran_virtuel.sh — (re)démarre l'écran virtuel :77 s'il s'est arrêté.
# Xvfb est un serveur X qui dessine en mémoire : le lecteur y affiche le film, et
# « import » (ImageMagick) peut le photographier, sans qu'aucune fenêtre ne s'ouvre.
pgrep -f "Xvfb :77" >/dev/null && { echo "déjà lancé"; exit 0; }
(Xvfb :77 -screen 0 1280x1024x24 &>/dev/null &)
sleep 1; echo "Xvfb :77 lancé"
