#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update
sudo apt-get install -y airspyhf libairspyhf1 python3-numpy python3-scipy python3-matplotlib
echo "Dependencias instaladas. Si acabas de conectar el dispositivo, desconéctalo y vuelve a conectarlo."
/usr/bin/python3 -c 'import numpy, scipy, matplotlib; print("Python OK")'
