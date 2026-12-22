#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update
sudo apt-get install -y airspyhf libairspyhf1 python3-numpy python3-scipy python3-matplotlib
echo "Dependencies installed. If you have just connected the device, unplug it and reconnect it."
/usr/bin/python3 -c 'import numpy, scipy, matplotlib; print("Python OK")'
