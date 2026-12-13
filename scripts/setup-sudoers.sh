#!/usr/bin/env bash
set -euo pipefail

# Configures a strictly scoped, read-only NOPASSWD sudoers rule for dmidecode.
# NEXUS NEVER runs the main FastAPI backend or LLM agent as root.

TARGET_USER="${1:-${SUDO_USER:-$USER}}"
DMIDECODE_BIN="$(command -v dmidecode || echo /usr/sbin/dmidecode)"
SUDOERS_FILE="/etc/sudoers.d/nexus-hardware"

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root: sudo $0 <username>"
  exit 1
fi

if [ ! -x "$DMIDECODE_BIN" ]; then
  echo "dmidecode binary not found at $DMIDECODE_BIN"
  exit 1
fi

TMP_FILE="$(mktemp)"
cat > "$TMP_FILE" <<EOF
# Scoped read-only SMBIOS hardware inspection for NEXUS ($TARGET_USER)
$TARGET_USER ALL=(root) NOPASSWD: $DMIDECODE_BIN -t memory
$TARGET_USER ALL=(root) NOPASSWD: $DMIDECODE_BIN -t baseboard
$TARGET_USER ALL=(root) NOPASSWD: $DMIDECODE_BIN -t bios
$TARGET_USER ALL=(root) NOPASSWD: $DMIDECODE_BIN -t system
EOF

chmod 0440 "$TMP_FILE"
visudo -cf "$TMP_FILE"
mv "$TMP_FILE" "$SUDOERS_FILE"

echo "[NEXUS] Scoped sudoers rule installed at $SUDOERS_FILE for user '$TARGET_USER'."
echo "[NEXUS] Enable in .env with: NEXUS_ENABLE_SUDO_DMIDECODE=true"
