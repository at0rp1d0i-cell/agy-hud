#!/usr/bin/env bash
set -euo pipefail

REPO_RAW_URL="${AGY_HUD_RAW_URL:-https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/statusline.py}"
AGY_DIR="${HOME}/.gemini/antigravity-cli"
SCRIPT_DEST="${AGY_DIR}/statusline.py"
SETTINGS_PATH="${AGY_DIR}/settings.json"
BIN_DIR="${HOME}/.local/bin"
BIN_LINK="${BIN_DIR}/agy-quota"

UNINSTALL=0
INSTALL_BIN=1

usage() {
  cat <<'EOF'
Usage: install.sh [OPTIONS]

Install or uninstall agy-hud for Antigravity CLI (agy).

Options:
  --no-bin       Skip creating ~/.local/bin/agy-quota symlink
  --uninstall    Remove statusline.py, agy-quota symlink, and statusLine config
  -h, --help     Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    --no-bin)
      INSTALL_BIN=0
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required." >&2
  exit 1
fi

if [[ "${UNINSTALL}" -eq 1 ]]; then
  if [[ -L "${BIN_LINK}" ]]; then
    target="$(readlink "${BIN_LINK}" || true)"
    if [[ "${target}" == "${SCRIPT_DEST}" ]]; then
      rm -f "${BIN_LINK}"
      echo "Removed symlink: ${BIN_LINK}"
    fi
  fi

  if [[ -f "${SCRIPT_DEST}" ]]; then
    rm -f "${SCRIPT_DEST}"
    echo "Removed script:  ${SCRIPT_DEST}"
  fi

  if [[ -f "${SETTINGS_PATH}" ]]; then
    python3 - "${SETTINGS_PATH}" "${SCRIPT_DEST}" <<'PY'
import json
import os
import sys
from pathlib import Path

settings_path = Path(sys.argv[1])
script_dest = sys.argv[2]

try:
    data = json.loads(settings_path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    print(f"Warning: could not parse {settings_path} ({exc}); leaving it untouched.", file=sys.stderr)
    sys.exit(0)

if not isinstance(data, dict):
    sys.exit(0)

sl = data.get("statusLine")
if isinstance(sl, dict) and sl.get("command") == script_dest:
    del data["statusLine"]
    tmp_path = settings_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, settings_path)
    print(f"Removed statusLine entry from {settings_path}")
else:
    print(f"statusLine in {settings_path} does not point to {script_dest}; leaving it untouched.")
PY
  fi

  echo "agy-hud uninstalled."
  exit 0
fi

mkdir -p "${AGY_DIR}"

SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [[ -n "${SCRIPT_DIR}" && -f "${SCRIPT_DIR}/statusline.py" ]]; then
  cp "${SCRIPT_DIR}/statusline.py" "${SCRIPT_DEST}"
else
  if ! command -v curl >/dev/null 2>&1; then
    echo "Error: curl is required for remote installation." >&2
    exit 1
  fi
  curl -fsSL "${REPO_RAW_URL}" -o "${SCRIPT_DEST}"
fi

chmod +x "${SCRIPT_DEST}"
echo "Installed script: ${SCRIPT_DEST}"

python3 - "${SETTINGS_PATH}" "${SCRIPT_DEST}" <<'PY'
import json
import os
import shutil
import sys
from pathlib import Path

settings_path = Path(sys.argv[1])
script_dest = sys.argv[2]

data = {}
if settings_path.exists():
    raw = settings_path.read_text(encoding="utf-8")
    if raw.strip():
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            print(f"Error: {settings_path} is not valid JSON: {exc}", file=sys.stderr)
            sys.exit(1)
        if not isinstance(data, dict):
            print(f"Error: {settings_path} root must be a JSON object.", file=sys.stderr)
            sys.exit(1)
    backup_path = settings_path.with_name(settings_path.name + ".bak.agy-hud")
    if not backup_path.exists():
        shutil.copy2(settings_path, backup_path)
        os.chmod(backup_path, 0o600)

data["statusLine"] = {
    "type": "command",
    "command": script_dest,
    "enabled": True,
    "stack_with_default": True,
}

tmp_path = settings_path.with_suffix(".json.tmp")
tmp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
os.chmod(tmp_path, 0o600)
os.replace(tmp_path, settings_path)
print(f"Updated config:   {settings_path}")
PY

if [[ "${INSTALL_BIN}" -eq 1 ]]; then
  mkdir -p "${BIN_DIR}"
  ln -sf "${SCRIPT_DEST}" "${BIN_LINK}"
  echo "Linked CLI:       ${BIN_LINK}"
  case ":${PATH}:" in
    *":${BIN_DIR}:"*) ;;
    *)
      echo ""
      echo "Note: ${BIN_DIR} is not in your PATH. Add this to your shell profile:"
      echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
      ;;
  esac
fi

echo ""
echo "Done! Start \`agy\` to see the HUD, or preview right away with:"
echo "  ${SCRIPT_DEST} --demo"
