#!/usr/bin/env bash
set -euo pipefail

REPO_RAW_BASE="${AGY_HUD_RAW_BASE:-https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main}"
STATUSLINE_RAW_URL="${AGY_HUD_RAW_URL:-${REPO_RAW_BASE}/statusline.py}"
COST_RAW_URL="${AGY_HUD_COST_RAW_URL:-${REPO_RAW_BASE}/agy_cost.py}"

AGY_DIR="${HOME}/.gemini/antigravity-cli"
SCRIPT_DEST="${AGY_DIR}/statusline.py"
COST_DEST="${AGY_DIR}/agy_cost.py"
SETTINGS_PATH="${AGY_DIR}/settings.json"
BIN_DIR="${HOME}/.local/bin"
QUOTA_LINK="${BIN_DIR}/agy-quota"
COST_LINK="${BIN_DIR}/agy-cost"

UNINSTALL=0
INSTALL_BIN=1

usage() {
  cat <<'EOF'
Usage: install.sh [OPTIONS]

Install or uninstall agy-hud (statusLine HUD, agy-quota, and agy-cost) for Antigravity CLI (agy).

Options:
  --no-bin       Skip creating ~/.local/bin/{agy-quota,agy-cost} symlinks
  --uninstall    Remove scripts, symlinks, and statusLine config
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
  for pair in "${QUOTA_LINK}:${SCRIPT_DEST}" "${COST_LINK}:${COST_DEST}"; do
    link="${pair%%:*}"
    expected="${pair#*:}"
    if [[ -L "${link}" ]]; then
      target="$(readlink "${link}" || true)"
      if [[ "${target}" == "${expected}" ]]; then
        rm -f "${link}"
        echo "Removed symlink: ${link}"
      fi
    fi
  done

  for file in "${SCRIPT_DEST}" "${COST_DEST}"; do
    if [[ -f "${file}" ]]; then
      rm -f "${file}"
      echo "Removed script:  ${file}"
    fi
  done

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

fetch_file() {
  local filename="$1"
  local url="$2"
  local dest="$3"
  if [[ -n "${SCRIPT_DIR}" && -f "${SCRIPT_DIR}/${filename}" ]]; then
    cp "${SCRIPT_DIR}/${filename}" "${dest}"
  else
    if ! command -v curl >/dev/null 2>&1; then
      echo "Error: curl is required for remote installation." >&2
      exit 1
    fi
    curl -fsSL "${url}" -o "${dest}"
  fi
  chmod +x "${dest}"
  echo "Installed script: ${dest}"
}

fetch_file "statusline.py" "${STATUSLINE_RAW_URL}" "${SCRIPT_DEST}"
fetch_file "agy_cost.py" "${COST_RAW_URL}" "${COST_DEST}"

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
  ln -sf "${SCRIPT_DEST}" "${QUOTA_LINK}"
  ln -sf "${COST_DEST}" "${COST_LINK}"
  echo "Linked CLIs:      ${QUOTA_LINK}, ${COST_LINK}"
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
echo "Done! Start \`agy\` to see the HUD, or run:"
echo "  agy-quota --demo"
echo "  agy-cost"
