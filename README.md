# agy-hud

**English** | [简体中文](README.zh-CN.md)

A zero-dependency 3-line HUD `statusLine` and standalone quota viewer (`agy-quota`) for **Antigravity CLI (`agy`)**.

![agy-hud terminal preview](assets/preview.svg)

## Features

- **3-line column-aligned HUD** inside `agy`:
  - **Line 1 (`Context`)**: current context window usage bar, percentage, token count, prompt cache hit rate, and session cumulative `in / out` tokens.
  - **Line 2 (`Gemini`)**: 5-hour and 7-day remaining quota bars with reset countdowns.
  - **Line 3 (`3P`)**: 5-hour and 7-day third-party model quota bars with reset countdowns.
- **Standalone CLI (`agy-quota`)**: inspects the latest snapshot captured by `agy` (written atomically to `~/.gemini/antigravity-cli/statusline-latest.json`) with live reset countdowns, `--watch`, `--hud`, and `--json`.
- **Warm-dark semantic palette**: Gruvbox-harmonized 24-bit TrueColor using thin bars (`━` / `─`) that stay visually crisp when stacked.
- **Auto EN / ZH**: detects `LANG` / `LC_ALL` automatically, or override via `--lang en|zh` / `AGY_HUD_LANG`.
- **Single file, zero dependencies**: pure Python 3 standard library (`statusline.py`).

## Quick Install

### Option 1: One-line installer (macOS / Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash
```

This will:
1. Install `statusline.py` to `~/.gemini/antigravity-cli/statusline.py`.
2. Safely merge `statusLine` into `~/.gemini/antigravity-cli/settings.json` (backing up your existing config to `settings.json.bak.agy-hud` without touching other settings).
3. Symlink `~/.local/bin/agy-quota` to `statusline.py`.

### Option 2: Ask `agy` to install it

Paste this directly into `agy`:

> Install https://github.com/at0rp1d0i-cell/agy-hud by downloading `statusline.py` to `~/.gemini/antigravity-cli/statusline.py`, making it executable, enabling `statusLine` in `~/.gemini/antigravity-cli/settings.json`, and linking `~/.local/bin/agy-quota`.

### Option 3: Manual install

```bash
mkdir -p ~/.gemini/antigravity-cli ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/statusline.py \
  -o ~/.gemini/antigravity-cli/statusline.py
chmod +x ~/.gemini/antigravity-cli/statusline.py
ln -sf ~/.gemini/antigravity-cli/statusline.py ~/.local/bin/agy-quota
```

Then add `statusLine` to `~/.gemini/antigravity-cli/settings.json` (replace `/path/to/home` with your actual `$HOME`):

```json
{
  "statusLine": {
    "type": "command",
    "command": "/path/to/home/.gemini/antigravity-cli/statusline.py",
    "enabled": true,
    "stack_with_default": true
  }
}
```

## Usage

Once installed, start `agy` and the 3-line HUD appears automatically at the bottom.

You can also inspect your latest captured usage from any terminal tab:

```bash
agy-quota               # Detailed summary card (auto EN / ZH)
agy-quota --watch       # Refresh every 2s (or --watch 5 for every 5s)
agy-quota --hud         # Print the compact 3-line HUD
agy-quota --json        # Print the raw JSON snapshot
agy-quota --lang en     # Force English card output (or --lang zh)
agy-quota --demo        # Preview with built-in sample data (no snapshot needed)
```

Preview without installing:

```bash
python3 statusline.py --demo --hud
python3 statusline.py --demo --lang en
python3 statusline.py --demo --lang zh
```

## Color Thresholds & Terminal Support

| Row | Normal | Warning | Critical |
| --- | --- | --- | --- |
| **Context** (used %) | `< 70%` sage green | `70%–85%` amber | `≥ 85%` coral red |
| **Gemini** (used %) | `< 75%` cobalt blue | `75%–90%` amber | `≥ 90%` coral red |
| **3P** (used %) | `< 75%` terracotta | `75%–90%` soft magenta | `≥ 90%` coral red |
| **Cache** (hit %) | `≥ 70%` sage green | `30%–70%` amber | `< 30%` muted gray |

> **Terminal note**: Uses 24-bit TrueColor ANSI escape codes. Works best in modern terminals such as Ghostty, iTerm2, WezTerm, Kitty, Alacritty, Warp, VS Code, or Windows Terminal. macOS built-in `Terminal.app` does not support TrueColor and will approximate colors.

## Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash -s -- --uninstall
```

Or from a local clone:

```bash
./install.sh --uninstall
```

## License

[MIT](LICENSE)
