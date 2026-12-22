#!/bin/bash
# installer.sh — prépare, une fois pour toutes, le lecteur Shockwave sous Linux.
#
#   ./installer.sh  Shockwave_Installer_Full.exe  [QuickTimeInstaller.exe]
#
# L'installeur Shockwave n'est PAS fourni (logiciel d'Adobe) : il faut se le procurer
# (version 11.5 ou 12, « Full »). QuickTime n'est utile que pour les films qui
# contiennent des vidéos QuickTime.
#
# Ce que fait le script, étape par étape :
#   1. installe les outils : wine (en 32 bits), Xvfb (un écran virtuel sans fenêtre),
#      xdotool (pour piloter la souris), ImageMagick (captures), mingw (compilateur),
#      les polices Liberation (mêmes dimensions qu'Arial / Times New Roman / Courier New) ;
#   2. crée un « préfixe » Wine 32 bits dans ./pfx (un faux disque C: pour Windows) ;
#   3. y installe Shockwave, en mode silencieux (/S) ;
#   4. déclare les polices de remplacement (polices.reg : Arial -> Liberation Sans, etc.) ;
#   5. compile hote.exe.
set -e
cd "$(dirname "$0")"
ICI="$(pwd)"
export WINEPREFIX="$ICI/pfx" WINEARCH=win32 WINEDEBUG=-all DISPLAY=:77
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}"

if [ -z "$1" ]; then echo "usage : $0 Shockwave_Installer_Full.exe [QuickTimeInstaller.exe]"; exit 1; fi

echo "== 1. outils"
sudo dpkg --add-architecture i386
sudo apt-get update
sudo apt-get install -y wine wine32 xvfb xdotool imagemagick gcc-mingw-w64-i686 fonts-liberation python3-pil python3-numpy

echo "== 2. écran virtuel :77 et préfixe Wine"
pgrep -f "Xvfb :77" >/dev/null || (Xvfb :77 -screen 0 1280x1024x24 &>/dev/null &)
sleep 2
wineboot -i

echo "== 3. Shockwave"
wine "$1" /S || true
ls "$WINEPREFIX/drive_c/windows/system32/Adobe/" || { echo "Shockwave ne semble pas installé"; exit 1; }
if [ -n "$2" ]; then echo "== 3b. QuickTime"; wine "$2" /passive || true; fi

echo "== 4. polices"
wine regedit polices.reg

echo "== 5. hote.exe"
./compiler.sh
mkdir -p "$WINEPREFIX/drive_c/films"
echo "Terminé. Copiez vos films dans $WINEPREFIX/drive_c/films/<nom>/ puis utilisez pilote.py."
