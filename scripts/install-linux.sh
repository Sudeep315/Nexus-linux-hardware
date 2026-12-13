#!/usr/bin/env bash
set -euo pipefail

# NEXUS Native Linux Installer (Ubuntu/Debian, Fedora, Arch)
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "[NEXUS] Installing system inspection utilities and Python environment in: $ROOT_DIR"

if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y python3 python3-venv python3-pip pciutils usbutils dmidecode lm-sensors util-linux nodejs npm
elif command -v dnf >/dev/null 2>&1; then
  sudo dnf install -y python3 python3-pip pciutils usbutils dmidecode lm_sensors util-linux nodejs npm
elif command -v pacman >/dev/null 2>&1; then
  sudo pacman -Sy --noconfirm python python-pip pciutils usbutils dmidecode lm_sensors util-linux nodejs npm
else
  echo "[NEXUS] Unsupported package manager. Please ensure python3, pciutils (lspci), dmidecode, lm-sensors, and util-linux (lscpu/lsblk) are installed."
fi

cd "$ROOT_DIR"
python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "[NEXUS] Created .env from .env.example"
fi

if command -v npm >/dev/null 2>&1; then
  cd "$ROOT_DIR/frontend"
  npm install
  npm run build
  cd "$ROOT_DIR"
fi

echo ""
echo "[NEXUS] Installation complete!"
echo "  1. Optional: Configure scoped dmidecode permissions: sudo ./scripts/setup-sudoers.sh \$USER"
echo "  2. Optional: Install & pull a local model in Ollama: ollama pull qwen2.5:7b-instruct"
echo "  3. Start NEXUS: ./scripts/run-dev.sh"
