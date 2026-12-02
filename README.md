<div align="center">

# agy-hud

**A zero-dependency HUD `statusLine`, quota card (`agy-quota`), and API cost / quota-window value estimator (`agy-cost`) for Antigravity CLI (`agy`).**

[![CI](https://github.com/at0rp1d0i-cell/agy-hud/actions/workflows/ci.yml/badge.svg)](https://github.com/at0rp1d0i-cell/agy-hud/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-8ec07c.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-7aa2f7.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20(stdlib%20only)-e08a58.svg)](#)
[![Built with agy](https://img.shields.io/badge/Built%20with-Antigravity%20CLI%20(agy)-83a598.svg)](#)

**English** · [简体中文](README.zh-CN.md)

</div>

<p align="center">
  <img src="assets/preview.svg" alt="agy-hud 3-line statusLine and agy-quota card preview" width="840"/>
</p>

## Why agy-hud?

- **See context, cache, and quotas at a glance**: a 3-line column-aligned Gruvbox TrueColor HUD right inside `agy` — Context + Cache hit + Session Tokens on line 1, Gemini 5h/7d on line 2, 3P 5h/7d on line 3.
- **Know what your subscription is actually worth (`agy-cost`)**: scans local `agy` transcripts with an `mtime` cache, prices Gemini and 3P usage against official API rates, and **back-calculates the dollar value of your active 5h and 7d quota windows**.
- **Zero dependencies, offline by default**: pure Python 3 standard library, auto EN / ZH localization, and lossless `settings.json` installation.

---

## Quick Start

### One-line install

**macOS / Linux:**

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash
```

**Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.ps1 | iex
```

Installs `statusline.py` + `agy_cost.py` into `~/.gemini/antigravity-cli/`, safely merges `statusLine` into `settings.json` (with an automatic backup to `settings.json.bak.agy-hud`), and creates `agy-quota` / `agy-cost` commands in `~/.local/bin/`.

Try it right away (no `agy` session required):

```bash
agy-quota --demo
agy-cost --demo
```

<details>
<summary><strong>Option 2: Ask <code>agy</code> to install it for you</strong></summary>

Paste this directly into `agy`:

> Install https://github.com/at0rp1d0i-cell/agy-hud by running its `install.sh` (or downloading `statusline.py` and `agy_cost.py` to `~/.gemini/antigravity-cli/`, enabling `statusLine` in `~/.gemini/antigravity-cli/settings.json`, and symlinking `~/.local/bin/agy-quota` and `~/.local/bin/agy-cost`).

</details>

<details>
<summary><strong>Option 3: Manual install</strong></summary>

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

Add `statusLine` to `~/.gemini/antigravity-cli/settings.json` (replace `/path/to/home` with your `$HOME`):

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

</details>

---

## Live HUD & Quota Card (`agy-quota`)

Once installed, start `agy` and the 3-line HUD appears automatically at the bottom. Every refresh atomically writes a snapshot to `~/.gemini/antigravity-cli/statusline-latest.json` so you can check usage from any other terminal tab:

```bash
agy-quota               # Detailed summary card (auto EN / ZH)
agy-quota --watch       # Refresh every 2s (or --watch 5)
agy-quota --hud         # Print the compact 3-line HUD
agy-quota --json        # Raw JSON snapshot
agy-quota --lang en     # Force language: en | zh
```

---

## API Cost & Quota Window Valuation (`agy-cost`)

<p align="center">
  <img src="assets/cost-preview.svg" alt="agy-cost API value report and quota window back-calculation preview" width="880"/>
</p>

`agy-cost` reads local transcripts (`~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`), separates **Gemini** and **3P** models while showing combined totals, aggregates by base model by default, and back-calculates active 5h/7d window values from `statusline-latest.json`.

```bash
agy-cost                                # Full report: Gemini + 3P + Combined + Window valuation
agy-cost --by-effort                    # Expand each model by reasoning effort (low/medium/high/xhigh)
agy-cost --family gemini                # Only Gemini models (or --family 3p)
agy-cost --daily                        # Add per-day Gemini / 3P / Total breakdown
agy-cost --windows                      # Only current 5h/7d quota window back-calculation
agy-cost --since 2026-12-01 --plan 199.99  # Check ROI against a $199.99/mo plan for a date range
agy-cost --today                        # Today only (or --days 7)
agy-cost --update-pricing               # Optional: cache latest LiteLLM pricing locally
agy-cost --json                         # Machine-readable JSON output
```

<details>
<summary><strong>Tracking subscription upgrades (e.g. Pro → Ultra)</strong></summary>

Historical `transcript.jsonl` files do not store `plan_tier`. To split historical ROI across subscription tiers, create `~/.gemini/antigravity-cli/plans.json` (template: [examples/plans.example.json](examples/plans.example.json)):

```json
[
  { "tier": "Google AI Pro",   "from": "2026-11-19", "to": "2026-11-30", "monthly_usd": 19.99 },
  { "tier": "Google AI Ultra", "from": "2026-12-01", "to": null,         "monthly_usd": 199.99 }
]
```

Going forward, `statusline.py` automatically appends a timestamped line to `~/.gemini/antigravity-cli/plan-history.jsonl` **only when `plan_tier` changes** (zero disk writes on normal turns). When `plans.json` is absent, `agy-cost` reads `plan-history.jsonl` automatically.

</details>

<details>
<summary><strong>Built-in official API pricing table &amp; custom overrides</strong></summary>

`agy-cost` resolves model pricing in 3 layers (inspired by `ccusage`):
1. `~/.gemini/antigravity-cli/pricing.json` — user overrides (template: [examples/pricing.example.json](examples/pricing.example.json))
2. Built-in verified rate table below (100% offline by default)
3. Optional cached LiteLLM catalog (`agy-cost --update-pricing`)

Rates in USD per 1M tokens (checked 2026-12-02):

| Family | Model | Uncached Input | Cache Read | Output (incl. thinking) | Long-Context Tier |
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

</details>

<details>
<summary><strong>Color thresholds &amp; terminal compatibility</strong></summary>

| Row | Normal | Warning | Critical |
| --- | --- | --- | --- |
| **Context** (used %) | `< 70%` sage green | `70%–85%` amber | `≥ 85%` coral red |
| **Gemini** (used %) | `< 75%` cobalt blue | `75%–90%` amber | `≥ 90%` coral red |
| **3P** (used %) | `< 75%` terracotta | `75%–90%` soft magenta | `≥ 90%` coral red |
| **Cache** (hit %) | `≥ 70%` sage green | `30%–70%` amber | `< 30%` muted gray |

Uses 24-bit TrueColor ANSI escape codes. Works best in Ghostty, iTerm2, WezTerm, Kitty, Alacritty, Warp, VS Code, or Windows Terminal. macOS built-in `Terminal.app` does not support TrueColor and will approximate colors.

</details>

---

## Known Limitations & Help Wanted

Approximate or unconfirmed rows are explicitly marked with `~` rather than presented as exact bills:

1. **`gemini-flash-worker-agy` (clues wanted)**: appears as an internal fast worker inside Orchestrator sessions, but its exact underlying model (likely Hydrogen or Flash) is not officially documented. Currently estimated at the `gemini-4-hydrogen` rate (`~`). **[Have verified clues? Open a pricing issue →](https://github.com/at0rp1d0i-cell/agy-hud/issues/new?template=pricing-clue.yml)**
2. **Orchestrator mid-session model switching**: `gemini-pro-orchestrator-{neon,carbon,argon}` may switch sub-models dynamically without splitting them in `transcript.jsonl`; priced by its primary model (`~`).
3. **Claude prompt-cache write premium**: `transcript.jsonl` does not separate Anthropic's `cache_creation` tokens (1.25× 5m / 2× 1h TTL). Billing uncached input at 1× makes 3P Claude totals a **conservative lower bound**. (Gemini 4 uses implicit caching with no write surcharge.)
4. **Vertex AI endpoints**: 3P Claude uses standard / Vertex AI global pay-as-you-go pricing; regional endpoints with data residency may carry ~10% extra cost.
5. **Single-machine window valuation**: `implied_100% = local_spend / used_fraction` counts only local `agy` CLI transcripts. Using Antigravity IDE, Desktop App, or another machine on the same account during the active 5h/7d window makes the estimate a conservative lower bound. Windows below 3% usage display `--` (3%–8% are marked `*` as low-sample).
6. **Historical plan transitions**: older transcripts do not include `plan_tier`; use `plans.json` or `--since/--until` for historical Pro → Ultra splits.

---

## FAQ

- **Does `agy-hud` send any data over the network?**
  No. Both `statusline.py` and `agy_cost.py` are 100% local and offline by default. The only optional network request is if you explicitly run `agy-cost --update-pricing` to fetch LiteLLM's public JSON price list.
- **Does `agy-cost` slow down the bottom HUD in `agy`?**
  No. `statusline.py` never reads `brain/` transcripts — it only parses the small JSON piped from `agy` on stdin.
- **Why do my 5h/7d implied window values fluctuate early in a window?**
  Small rounding steps in `remaining_fraction` get amplified when dividing by a tiny `used_fraction`. Once usage passes ~10%, the estimate stabilizes quickly.

---

## Uninstall

**macOS / Linux:**

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash -s -- --uninstall
```

**Windows (PowerShell):**

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.ps1))) -Uninstall
```

Or from a local clone: `./install.sh --uninstall` / `.\install.ps1 -Uninstall`.

## Contributing & License

Built entirely with **Antigravity CLI (`agy`)** — for `agy` users.

Contributions (especially model pricing updates and clues for unconfirmed worker IDs) are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

Released under the [MIT License](LICENSE).

> *Disclaimer: `agy-hud` is an unofficial community tool and is not affiliated with, endorsed by, or sponsored by Google, Anthropic, or OpenAI. All API cost and quota-window figures are local estimates for personal reference only.*
