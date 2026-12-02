# agy-hud

**English** | [简体中文](README.zh-CN.md)

A zero-dependency 3-line HUD `statusLine`, standalone quota viewer (`agy-quota`), and equivalent API cost / quota-window valuation CLI (`agy-cost`) for **Antigravity CLI (`agy`)**.

![agy-hud terminal preview](assets/preview.svg)

## Features

- **3-line column-aligned HUD** inside `agy`:
  - **Line 1 (`Context`)**: current context window usage bar, percentage, token count, prompt cache hit rate, and session cumulative `in / out` tokens.
  - **Line 2 (`Gemini`)**: 5-hour and 7-day remaining quota bars with reset countdowns.
  - **Line 3 (`3P`)**: 5-hour and 7-day third-party model quota bars with reset countdowns.
- **Standalone quota card (`agy-quota`)**: inspects the latest snapshot captured by `agy` (written atomically to `~/.gemini/antigravity-cli/statusline-latest.json`) with live reset countdowns, `--watch`, `--hud`, and `--json`.
- **API cost & subscription value estimator (`agy-cost`)**:
  - Scans local `agy` transcripts (`~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`) with an `mtime` cache so it never slows down the bottom HUD.
  - Separates **Gemini** and **3P** models (Claude, Vertex AI `gpt-oss`, etc.) and shows **Combined** totals.
  - Aggregates by **base model** by default (e.g., `gemini-4-neon`, `gemini-4-hydrogen`), or breaks down by reasoning depth with `--by-effort`.
  - **Back-calculates active quota window value**: combines `statusline-latest.json` (`remaining_fraction` + `reset_time`) with local spend inside `[reset_time - 5h/7d, now]` to estimate the implied full dollar value and remaining dollar value of your current 5h and 7d windows.
  - **Multi-plan ROI tracking (e.g. Pro → Ultra)**: supports `--since/--until`, explicit `~/.gemini/antigravity-cli/plans.json`, and automatic `plan_tier` transition logging (`plan-history.jsonl`) from `statusline.py`.
- **Warm-dark semantic palette**: Gruvbox-harmonized 24-bit TrueColor using thin bars (`━` / `─`).
- **Auto EN / ZH**: detects `LANG` / `LC_ALL` automatically, or override via `--lang en|zh` / `AGY_HUD_LANG`.
- **Zero dependencies**: pure Python 3 standard library.

## Quick Install

### Option 1: One-line installer (macOS / Linux)

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash
```

This will:
1. Install `statusline.py` and `agy_cost.py` to `~/.gemini/antigravity-cli/`.
2. Safely merge `statusLine` into `~/.gemini/antigravity-cli/settings.json` (backing up your existing config to `settings.json.bak.agy-hud` without touching other settings).
3. Symlink `~/.local/bin/agy-quota` and `~/.local/bin/agy-cost`.

### Option 2: Ask `agy` to install it

Paste this directly into `agy`:

> Install https://github.com/at0rp1d0i-cell/agy-hud by running its `install.sh` (or downloading `statusline.py` and `agy_cost.py` to `~/.gemini/antigravity-cli/`, enabling `statusLine` in `~/.gemini/antigravity-cli/settings.json`, and symlinking `~/.local/bin/agy-quota` and `~/.local/bin/agy-cost`).

### Option 3: Manual install

```bash
mkdir -p ~/.gemini/antigravity-cli ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/statusline.py \
  -o ~/.gemini/antigravity-cli/statusline.py
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/agy_cost.py \
  -o ~/.gemini/antigravity-cli/agy_cost.py
chmod +x ~/.gemini/antigravity-cli/statusline.py ~/.gemini/antigravity-cli/agy_cost.py
ln -sf ~/.gemini/antigravity-cli/statusline.py ~/.local/bin/agy-quota
ln -sf ~/.gemini/antigravity-cli/agy_cost.py ~/.local/bin/agy-cost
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

### Live HUD & Quota Card (`agy-quota`)

Once installed, start `agy` and the 3-line HUD appears automatically at the bottom. From any terminal tab:

```bash
agy-quota               # Detailed summary card (auto EN / ZH)
agy-quota --watch       # Refresh every 2s (or --watch 5 for every 5s)
agy-quota --hud         # Print the compact 3-line HUD
agy-quota --json        # Print the raw JSON snapshot
agy-quota --lang en     # Force English output (or --lang zh)
agy-quota --demo        # Preview with built-in sample data
```

### API Cost & Quota Window Valuation (`agy-cost`)

```bash
agy-cost                                # Gemini + 3P tables, combined summary & active window valuation
agy-cost --by-effort                    # Break down each model by reasoning effort (low/medium/high/xhigh)
agy-cost --family gemini                # Filter to Gemini models only (or --family 3p)
agy-cost --daily                        # Include per-day Gemini / 3P / Total breakdown
agy-cost --windows                      # Show only current 5h/7d quota window back-calculation
agy-cost --since 2026-12-01 --plan 250  # Check ROI against a $250/mo plan for a specific period
agy-cost --today                        # Today's usage only (or --days 7)
agy-cost --update-pricing               # Optional: sync LiteLLM pricing catalog to local cache
agy-cost --json                         # Machine-readable JSON output
agy-cost --demo                         # Preview with built-in sample data
```

#### Tracking Subscription Upgrades (e.g. Pro → Ultra)

Historical `transcript.jsonl` logs do not store your `plan_tier`. To split historical ROI across subscription upgrades, create `~/.gemini/antigravity-cli/plans.json` (see [examples/plans.example.json](examples/plans.example.json)):

```json
[
  { "tier": "Google AI Pro",   "from": "2026-11-19", "to": "2026-11-30", "monthly_usd": 19.99 },
  { "tier": "Google AI Ultra", "from": "2026-12-01", "to": null,         "monthly_usd": 249.99 }
]
```

Going forward, `statusline.py` automatically appends a line to `~/.gemini/antigravity-cli/plan-history.jsonl` whenever `plan_tier` changes (zero writes on normal turns), and `agy-cost` uses it automatically when `plans.json` is not present.

#### Custom Pricing Overrides

`agy-cost` resolves model prices in 3 layers (inspired by `ccusage`):
1. `~/.gemini/antigravity-cli/pricing.json` (user overrides, see [examples/pricing.example.json](examples/pricing.example.json))
2. Built-in verified official rate table (offline by default, zero network calls)
3. Optional cached LiteLLM catalog (`agy-cost --update-pricing`)

Built-in rates (USD per 1M tokens, checked 2026-12-02):

| Family | Model | Input | Cache Read | Output (incl. thinking) | Long-Context Tier |
| --- | --- | ---: | ---: | ---: | --- |
| Gemini | `gemini-4-carbon` / `argon` | `$4.00` | `$0.20` (5%) | `$20.00` | Flat |
| Gemini | `gemini-4-neon` | `$3.00` | `$0.15` (5%) | `$15.00` | Flat |
| Gemini | `gemini-4-hydrogen` | `$1.50` | `$0.075` (5%) | `$7.50` | Flat |
| Gemini | `gemini-3.8-flash` | `$0.75` | `$0.075` (10%) | `$3.75` | Flat (promo) |
| Gemini | `gemini-3.5-flash-lite` | `$0.30` | `$0.03` (10%) | `$2.50` | Flat |
| Gemini | `gemini-3.1-pro` / `3-pro` | `$2.00` | `$0.20` | `$12.00` | `>200k`: `$4 / $0.40 / $18` |
| 3P | `claude-opus-5-5` | `$4.00` | `$0.20` (5%) | `$20.00` | Flat (1M) |
| 3P | `claude-sonnet-5-5` | `$2.00` | `$0.10` (5%) | `$10.00` | Flat (1M) |
| 3P | `claude-haiku-5-5` | `$0.10` | `$0.01` | `$0.50` | `>100k`: `$0.50 / $0.05 / $2.50` |
| 3P | `gpt-oss-120b` (Vertex AI MaaS) | `$0.09` | `$0.009` | `$0.36` | Flat |
| 3P | `gpt-oss-20b` (Vertex AI MaaS) | `$0.07` | `$0.007` | `$0.25` | Flat |

## Known Limitations & Contributions Welcome

We intentionally flag uncertain or approximate rows with `~` instead of pretending they are exact:

1. **`gemini-flash-worker-agy` (help wanted)**: This model ID appears as an internal fast worker invoked by Orchestrator sessions, but its exact underlying model (likely Hydrogen or Flash) is not officially documented. It is currently estimated at the `gemini-4-hydrogen` rate and marked `~`. **If you have verified clues on its exact model/pricing, please open an issue or PR!**
2. **Orchestrator mid-session model switching**: `gemini-pro-orchestrator-neon` / `carbon` / `argon` may dynamically switch models internally without breaking out sub-call models in `transcript.jsonl`. They are priced using their named primary model and marked `~`.
3. **Claude prompt-cache write premium**: `transcript.jsonl` reports `input_tokens` and `cache_read_tokens` without splitting out Anthropic's `cache_creation` tokens (which carry a 1.25× 5-minute TTL or 2× 1-hour TTL write multiplier). Billing uncached input at 1× makes 3P Claude totals a **conservative lower bound**. (Gemini 4 uses implicit caching with no write premium.)
4. **Vertex AI global vs. regional endpoints**: 3P Claude rates use standard pay-as-you-go / Vertex AI global endpoint pricing (which matches Anthropic direct pricing). Regional endpoints that guarantee data residency may add a ~10% premium.
5. **Quota window back-calculation scope**: `implied_100% = local_spend / used_fraction` only counts `agy` CLI transcripts on this machine. If you also used Antigravity IDE, Desktop App, or another machine on the same account during the active 5h/7d window, the implied window value is a conservative lower bound. Windows under 3% usage show `--` (and 3%–8% are marked `*` as low-sample) to avoid dividing by small rounding jitter.
6. **Cross-plan historical transcripts**: Older `transcript.jsonl` logs do not record `plan_tier`. Use `plans.json` or `--since/--until` to separate Pro vs. Ultra history.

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
