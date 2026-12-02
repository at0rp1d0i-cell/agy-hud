# Changelog

All notable changes to `agy-hud` are documented in this file.

## [0.2.0] - 2026-12-02

### Added
- `agy_cost.py` (`agy-cost` CLI): scans local `agy` transcripts with `mtime` caching, splits **Gemini** vs **3P** models plus combined totals, aggregates by base model by default with `--by-effort` reasoning-depth breakdown, supports `--daily`, `--since/--until`, `--plan`, `plans.json`, and optional LiteLLM pricing sync (`--update-pricing`).
- Active 5h / 7d quota window value back-calculation (`agy-cost --windows`) combining `statusline-latest.json` and in-window local spend.
- Built-in official API pricing for Gemini 4 (Carbon / Argon / Neon / Hydrogen), Gemini 3 / 3.1 Pro, Gemini 3.8 Flash / 3.5 Flash-Lite, Claude 5.5 / 4.6, and Vertex AI `gpt-oss-120b` / `gpt-oss-20b` MaaS.
- Automatic `plan_tier` transition logging (`plan-history.jsonl`) in `statusline.py` (writes only when tier changes).
- CJK display-width table alignment, `examples/plans.example.json`, `examples/pricing.example.json`, `assets/cost-preview*.svg`, GitHub Actions CI, issue templates, and `CONTRIBUTING.md`.

### Changed
- `install.sh` now installs and uninstalls both `statusline.py` (`agy-quota`) and `agy_cost.py` (`agy-cost`).

## [0.1.0] - 2026-12-02

### Added
- Initial public release of `statusline.py` (3-line column-aligned Gruvbox TrueColor HUD + standalone `agy-quota` card with `--watch`, `--hud`, `--json`, `--demo`, and auto EN/ZH).
- `install.sh` with lossless `settings.json` merging, automatic backup, and `--uninstall`.
- Bilingual documentation (`README.md`, `README.zh-CN.md`), terminal SVG previews, MIT license, and unit/integration tests.
