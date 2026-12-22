#!/bin/bash
# compiler.sh — fabrique hote.exe (programme Windows 32 bits) à partir de hote.c
# Il faut le compilateur croisé mingw :  sudo apt install gcc-mingw-w64-i686
#   -O2       optimiser
#   -lole32   bibliothèque Windows OLE (le plugin en a besoin)
#   -lgdi32   bibliothèque Windows de dessin (GetStockObject)
cd "$(dirname "$0")"
i686-w64-mingw32-gcc -O2 -o hote.exe hote.c -lole32 -lgdi32 && echo "hote.exe prêt"
