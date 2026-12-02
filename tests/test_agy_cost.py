import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import agy_cost  # noqa: E402


class AgyCostTests(unittest.TestCase):
    def test_split_model_and_effort(self) -> None:
        self.assertEqual(agy_cost.split_model_and_effort("gemini-4-neon-high"), ("gemini-4-neon", "high"))
        self.assertEqual(
            agy_cost.split_model_and_effort("gemini-4-hydrogen-tiered-xhigh"),
            ("gemini-4-hydrogen", "tiered-xhigh"),
        )
        self.assertEqual(agy_cost.split_model_and_effort("claude-opus-5-5-medium"), ("claude-opus-5-5", "medium"))
        self.assertEqual(
            agy_cost.split_model_and_effort("gemini-pro-orchestrator-neon"),
            ("gemini-pro-orchestrator-neon", "-"),
        )
        self.assertEqual(
            agy_cost.split_model_and_effort("gemini-flash-worker-agy"),
            ("gemini-flash-worker-agy", "-"),
        )

    def test_tiered_vs_flat_pricing(self) -> None:
        table = agy_cost.BUILTIN_PRICING
        # Gemini 4 Neon is flat even above 200k
        p_neon = agy_cost.resolve_price("gemini-4-neon-high", table)
        c_neon = agy_cost.compute_turn_cost(100_000, 300_000, 10_000, p_neon)
        self.assertAlmostEqual(c_neon, (0.1 * 3.0 + 0.3 * 0.15 + 0.01 * 15.0), places=6)

        # Gemini 3.1 Pro triggers >200k tier
        p_31 = agy_cost.resolve_price("gemini-3.1-pro-preview", table)
        c_le = agy_cost.compute_turn_cost(100_000, 50_000, 10_000, p_31)
        c_gt = agy_cost.compute_turn_cost(100_000, 150_000, 10_000, p_31)
        self.assertAlmostEqual(c_le, 0.1 * 2.0 + 0.05 * 0.2 + 0.01 * 12.0, places=6)
        self.assertAlmostEqual(c_gt, 0.1 * 4.0 + 0.15 * 0.4 + 0.01 * 18.0, places=6)

        # Claude Haiku 5.5 triggers >100k tier
        p_h = agy_cost.resolve_price("claude-haiku-5-5", table)
        c_h_gt = agy_cost.compute_turn_cost(60_000, 60_000, 10_000, p_h)
        self.assertAlmostEqual(c_h_gt, 0.06 * 0.50 + 0.06 * 0.05 + 0.01 * 2.50, places=6)

        # gpt-oss-120b Vertex AI MaaS
        p_oss = agy_cost.resolve_price("gpt-oss-120b", table)
        self.assertIsNotNone(p_oss)
        self.assertAlmostEqual(agy_cost.compute_turn_cost(1_000_000, 0, 1_000_000, p_oss), 0.45, places=6)

    def test_effort_aggregation_and_family_split(self) -> None:
        now = dt.datetime(2026, 12, 2, 10, 0, 0, tzinfo=dt.timezone.utc)
        events = [
            {"ts": "2026-12-02T09:00:00Z", "model": "gemini-4-neon-high", "in": 1_000_000, "cr": 0, "out": 0, "conv": "c1"},
            {"ts": "2026-12-02T09:05:00Z", "model": "gemini-4-neon-low", "in": 1_000_000, "cr": 0, "out": 0, "conv": "c1"},
            {"ts": "2026-12-02T09:10:00Z", "model": "claude-opus-5-5-high", "in": 1_000_000, "cr": 0, "out": 0, "conv": "c2"},
        ]
        table = agy_cost.BUILTIN_PRICING

        agg = agy_cost.aggregate_report(events, table, by_effort=False, now=now)
        self.assertEqual(len(agg["gemini"]["models"]), 1)
        self.assertEqual(agg["gemini"]["models"][0]["model"], "gemini-4-neon")
        self.assertAlmostEqual(agg["gemini"]["totals"]["cost_usd"], 6.0, places=4)
        self.assertAlmostEqual(agg["3p"]["totals"]["cost_usd"], 4.0, places=4)
        self.assertAlmostEqual(agg["combined"]["cost_usd"], 10.0, places=4)

        by_eff = agy_cost.aggregate_report(events, table, by_effort=True, now=now)
        self.assertEqual(len(by_eff["gemini"]["models"]), 2)
        efforts = {r["effort"] for r in by_eff["gemini"]["models"]}
        self.assertEqual(efforts, {"high", "low"})

        only_3p = agy_cost.aggregate_report(events, table, family_filter="3p", now=now)
        self.assertEqual(only_3p["gemini"]["totals"]["turns"], 0)
        self.assertAlmostEqual(only_3p["combined"]["cost_usd"], 4.0, places=4)

    def test_window_valuation_back_calculation(self) -> None:
        now = dt.datetime(2026, 12, 2, 10, 0, 0, tzinfo=dt.timezone.utc)
        # 5h window resets at 12:00 UTC -> started at 07:00 UTC
        events = [
            {"ts": "2026-12-02T06:00:00Z", "model": "gemini-4-neon-high", "in": 10_000_000, "cr": 0, "out": 0, "conv": "old"},
            {"ts": "2026-12-02T08:00:00Z", "model": "gemini-4-neon-high", "in": 10_000_000, "cr": 0, "out": 0, "conv": "inwin"},  # $30
            {"ts": "2026-12-02T09:00:00Z", "model": "claude-opus-5-5-high", "in": 5_000_000, "cr": 0, "out": 0, "conv": "inwin"},  # $20
        ]
        snapshot = {
            "quota": {
                "gemini-5h": {"remaining_fraction": 0.90, "reset_time": "2026-12-02T12:00:00Z"},  # 10% used -> $300 full
                "3p-5h": {"remaining_fraction": 0.0, "reset_time": "2026-12-02T12:00:00Z"},       # 100% used -> $20 full
                "3p-weekly": {"remaining_fraction": 0.99, "reset_time": "2026-12-09T10:00:00Z"},  # 1% used -> suppressed (<3%)
            }
        }
        wins = {w["key"]: w for w in agy_cost.compute_window_valuations(events, snapshot, agy_cost.BUILTIN_PRICING, now=now)}
        self.assertAlmostEqual(wins["gemini-5h"]["spent_usd"], 30.0, places=3)
        self.assertAlmostEqual(wins["gemini-5h"]["implied_full_usd"], 300.0, places=3)
        self.assertAlmostEqual(wins["gemini-5h"]["estimated_remaining_usd"], 270.0, places=3)
        self.assertFalse(wins["gemini-5h"]["low_sample"])

        self.assertAlmostEqual(wins["3p-5h"]["implied_full_usd"], 20.0, places=3)
        self.assertAlmostEqual(wins["3p-5h"]["estimated_remaining_usd"], 0.0, places=3)
        self.assertIsNone(wins["3p-weekly"]["implied_full_usd"])

    def test_checkpoint_inherits_previous_model_and_cli_demo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brain = Path(tmp) / "brain"
            log_dir = brain / "conv-1" / ".system_generated" / "logs"
            log_dir.mkdir(parents=True)
            lines = [
                json.dumps({"created_at": "2026-12-02T08:00:00Z", "model": "gemini-4-neon-high", "status": "DONE", "input_tokens": 1_000_000, "cache_read_tokens": 0, "output_tokens": 0}),
                json.dumps({"created_at": "2026-12-02T08:05:00Z", "type": "CHECKPOINT", "status": "DONE", "input_tokens": 1_000_000, "cache_read_tokens": 0, "output_tokens": 0}),
                json.dumps({"created_at": "2026-12-02T08:06:00Z", "model": "gemini-4-neon-high", "status": "ERROR", "input_tokens": 9_000_000, "cache_read_tokens": 0, "output_tokens": 0}),
            ]
            (log_dir / "transcript.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

            events, convs = agy_cost.load_transcript_events(brain, use_cache=False)
            self.assertEqual(convs, 1)
            self.assertEqual(len(events), 2)
            self.assertEqual(events[1]["model"], "gemini-4-neon-high")

            # CLI --demo --json and rendered EN/ZH output (verifies UTF-8 stdio on Windows too)
            for args in (["--demo", "--json"], ["--demo", "--lang", "en"], ["--demo", "--lang", "zh"]):
                proc = subprocess.run(
                    [sys.executable, str(REPO_ROOT / "agy_cost.py"), *args],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                if "--json" in args:
                    payload = json.loads(proc.stdout)
                    self.assertGreater(payload["combined"]["cost_usd"], 0)
                    self.assertEqual(len(payload["windows"]), 4)
                    self.assertEqual(len(payload["plans"]), 2)
                else:
                    self.assertIn("gemini-4-neon", proc.stdout)


if __name__ == "__main__":
    unittest.main()
