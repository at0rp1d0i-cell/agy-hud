# Contributing to agy-hud

Contributions are very welcome — especially **new model IDs, updated official API prices, and verified clues for internal models** (such as `gemini-flash-worker-agy`).

## Design Principles

Please keep these constraints in mind when opening a PR:

- **Zero third-party dependencies**: both `statusline.py` and `agy_cost.py` use the Python 3 standard library only so users can run them anywhere without a virtualenv.
- **Fast bottom HUD**: `statusline.py` runs on every `agy` refresh; never scan `brain/` transcripts or perform network I/O inside `statusline.py`.
- **Honest estimates**: if a model's exact pricing or sub-model routing is unconfirmed, mark it `"source": "estimated"` instead of presenting it as official.
- **Bilingual parity**: user-facing strings in CLI output and docs should stay in sync between English (`README.md`) and Simplified Chinese (`README.zh-CN.md`).

## Adding or Updating Model Prices

1. Edit `BUILTIN_PRICING` in [agy_cost.py](agy_cost.py) using USD per 1M tokens (`input`, `cache_read`, `output`, and optional `threshold` / `over_*` fields for tiered long-context models).
2. Cite the official pricing URL in the `note` field and your PR description.
3. Update the pricing table in both [README.md](README.md) and [README.zh-CN.md](README.zh-CN.md).
4. Add or update a test case in [tests/test_agy_cost.py](tests/test_agy_cost.py).

## Running Tests Locally

```bash
python3 -m unittest discover -s tests -v
bash -n install.sh
```

To preview both CLIs without touching your live `~/.gemini/antigravity-cli/` state:

```bash
python3 statusline.py --demo --hud
python3 statusline.py --demo --lang en
python3 statusline.py --demo --lang zh
python3 agy_cost.py --demo --lang en
python3 agy_cost.py --demo --lang zh
```

## Privacy Reminder

Never commit real `statusline-latest.json` snapshots or `transcript.jsonl` excerpts containing personal paths, emails, or prompt text. Always use synthetic fixtures.
