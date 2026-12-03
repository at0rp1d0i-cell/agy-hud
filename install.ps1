[CmdletBinding()]
param(
    [switch]$Uninstall,
    [switch]$NoBin
)

$ErrorActionPreference = "Stop"

$RepoRawBase = if ($env:AGY_HUD_RAW_BASE) { $env:AGY_HUD_RAW_BASE } else { "https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main" }
$StatuslineUrl = if ($env:AGY_HUD_RAW_URL) { $env:AGY_HUD_RAW_URL } else { "$RepoRawBase/statusline.py" }
$CostUrl = if ($env:AGY_HUD_COST_RAW_URL) { $env:AGY_HUD_COST_RAW_URL } else { "$RepoRawBase/agy_cost.py" }

$HomeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }
$AgyDir = Join-Path $HomeDir ".gemini\antigravity-cli"
$ScriptDest = Join-Path $AgyDir "statusline.py"
$CostDest = Join-Path $AgyDir "agy_cost.py"
$SettingsPath = Join-Path $AgyDir "settings.json"
$BinDir = Join-Path $HomeDir ".local\bin"
$QuotaCmd = Join-Path $BinDir "agy-quota.cmd"
$CostCmd = Join-Path $BinDir "agy-cost.cmd"

$PythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PythonCmd) { $PythonCmd = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $PythonCmd) {
    Write-Error "Python 3 (python or python3) is required."
    exit 1
}
$PythonExe = $PythonCmd.Source
$PythonBin = if ($PythonCmd.Name -like "python3*") { "python3" } else { "python" }
# Antigravity CLI on Windows executes statusLine.command via Go's exec.Command("cmd", "/c", cmd),
# which escapes inner double quotes as \" so python.exe receives literal quotes in argv[1].
# Avoid double quotes: pass the bare path when space-free, or use a quote/space-free runpy fallback.
if ($ScriptDest -match '\s') {
    $StatuslineCommand = "$PythonBin -c __import__('runpy').run_path(str(__import__('pathlib').Path.home()/'.gemini'/'antigravity-cli'/'statusline.py'),run_name='__main__')"
} else {
    $StatuslineCommand = "$PythonBin $ScriptDest"
}

if ($Uninstall) {
    foreach ($shim in @($QuotaCmd, $CostCmd)) {
        if (Test-Path $shim) {
            Remove-Item -Force $shim
            Write-Host "Removed shim:    $shim"
        }
    }
    foreach ($file in @($ScriptDest, $CostDest)) {
        if (Test-Path $file) {
            Remove-Item -Force $file
            Write-Host "Removed script:  $file"
        }
    }
    if (Test-Path $SettingsPath) {
        @'
import json, os, sys
from pathlib import Path

settings_path = Path(sys.argv[1])
script_dest = sys.argv[2]
expected_cmd = sys.argv[3]

try:
    data = json.loads(settings_path.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as exc:
    print(f"Warning: could not parse {settings_path} ({exc}); leaving untouched.", file=sys.stderr)
    sys.exit(0)

if not isinstance(data, dict):
    sys.exit(0)

sl = data.get("statusLine")
cmd_lower = str(sl.get("command", "")).lower() if isinstance(sl, dict) else ""
if isinstance(sl, dict) and (
    script_dest.lower() in cmd_lower
    or cmd_lower == expected_cmd.lower()
    or "'.gemini'/'antigravity-cli'/'statusline.py'" in cmd_lower
):
    del data["statusLine"]
    tmp = settings_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, settings_path)
    print(f"Removed statusLine entry from {settings_path}")
'@ | & $PythonExe - $SettingsPath $ScriptDest $StatuslineCommand
    }
    Write-Host "agy-hud uninstalled."
    exit 0
}

New-Item -ItemType Directory -Force -Path $AgyDir | Out-Null

function Install-ScriptFile {
    param([string]$FileName, [string]$Url, [string]$Dest)
    $localSrc = if ($PSScriptRoot) { Join-Path $PSScriptRoot $FileName } else { "" }
    if ($localSrc -and (Test-Path $localSrc)) {
        Copy-Item -Force $localSrc $Dest
    } else {
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Dest
    }
    Write-Host "Installed script: $Dest"
}

Install-ScriptFile -FileName "statusline.py" -Url $StatuslineUrl -Dest $ScriptDest
Install-ScriptFile -FileName "agy_cost.py" -Url $CostUrl -Dest $CostDest

@'
import json, os, shutil, sys
from pathlib import Path

settings_path = Path(sys.argv[1])
command_str = sys.argv[2]

data = {}
if settings_path.exists():
    raw = settings_path.read_text(encoding="utf-8")
    if raw.strip():
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise SystemExit(f"Error: {settings_path} root must be a JSON object.")
    bak = settings_path.with_name(settings_path.name + ".bak.agy-hud")
    if not bak.exists():
        shutil.copy2(settings_path, bak)

data["statusLine"] = {
    "type": "command",
    "command": command_str,
    "enabled": True,
    "stack_with_default": True,
}

tmp = settings_path.with_suffix(".json.tmp")
tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
os.replace(tmp, settings_path)
print(f"Updated config:   {settings_path}")
'@ | & $PythonExe - $SettingsPath $StatuslineCommand

if (-not $NoBin) {
    New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
    Set-Content -Path $QuotaCmd -Encoding Ascii -Value "@echo off`r`n$PythonBin `"$ScriptDest`" %*`r`n"
    Set-Content -Path $CostCmd -Encoding Ascii -Value "@echo off`r`n$PythonBin `"$CostDest`" %*`r`n"
    Write-Host "Created shims:    $QuotaCmd, $CostCmd"
    if ($env:PATH -notlike "*$BinDir*") {
        Write-Host ""
        Write-Host "Note: $BinDir is not in your PATH. Add it to your user PATH environment variable to run agy-quota / agy-cost directly."
    }
}

Write-Host ""
Write-Host "Done! Start agy to see the HUD, or preview right away with:"
Write-Host "  python `"$ScriptDest`" --demo"
Write-Host "  python `"$CostDest`" --demo"
