import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import statusline  # noqa: E402


class StatuslineTests(unittest.TestCase):
    def test_hud_columns_align(self) -> None:
        data = statusline.build_demo_snapshot()
        lines = statusline.strip_ansi(statusline.render_hud(data)).splitlines()
        self.assertEqual(len(lines), 3)
        cols = [line.index("│") for line in lines]
        self.assertEqual(len(set(cols)), 1, f"Separators misaligned: {lines}")

    def test_render_card_en_and_zh(self) -> None:
        data = statusline.build_demo_snapshot()
        en = statusline.strip_ansi(statusline.render_card(data, 1_700_000_000.0, lang="en"))
        zh = statusline.strip_ansi(statusline.render_card(data, 1_700_000_000.0, lang="zh"))
        self.assertIn("reset:", en)
        self.assertIn("cache hit:", en)
        self.assertIn("full (timer idle)", en)
        self.assertIn("重置:", zh)
        self.assertIn("缓存命中:", zh)
        self.assertIn("满额未计时", zh)

    def test_detect_lang_precedence(self) -> None:
        old = {k: os.environ.get(k) for k in ("AGY_HUD_LANG", "LC_ALL", "LC_MESSAGES", "LANG")}
        try:
            for k in old:
                os.environ.pop(k, None)
            os.environ["LANG"] = "zh_CN.UTF-8"
            self.assertEqual(statusline.detect_lang(), "zh")
            self.assertEqual(statusline.detect_lang("en"), "en")
            os.environ["AGY_HUD_LANG"] = "en"
            self.assertEqual(statusline.detect_lang(), "en")
            os.environ.pop("AGY_HUD_LANG")
            os.environ["LANG"] = "en_US.UTF-8"
            self.assertEqual(statusline.detect_lang(), "en")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_extract_context_metrics_provider_variants(self) -> None:
        # Provider where input_tokens is incremental (additive with cache_read)
        m_add = statusline.extract_context_metrics(
            {
                "context_window_size": 1_000_000,
                "used_percentage": 30.0,
                "current_usage": {
                    "input_tokens": 50_000,
                    "cache_read_input_tokens": 250_000,
                    "cache_creation_input_tokens": 0,
                },
            }
        )
        self.assertEqual(m_add["used_tokens"], 300_000)
        self.assertAlmostEqual(m_add["cache_hit_pct"], 250_000 / 300_000 * 100.0, places=3)

        # Provider where input_tokens already includes cached_input_tokens
        m_incl = statusline.extract_context_metrics(
            {
                "context_window_size": 1_000_000,
                "used_percentage": 30.0,
                "current_usage": {
                    "input_tokens": 300_000,
                    "cached_input_tokens": 240_000,
                },
            }
        )
        self.assertEqual(m_incl["used_tokens"], 300_000)
        self.assertAlmostEqual(m_incl["cache_hit_pct"], 80.0, places=3)

    def test_cli_demo_does_not_create_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "HOME": tmp}
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "statusline.py"), "--demo", "--lang", "en"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Gemini Pro (High)", proc.stdout)
            snap = Path(tmp) / ".gemini" / "antigravity-cli" / "statusline-latest.json"
            self.assertFalse(snap.exists())

    def test_install_and_uninstall_preserve_existing_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            agy_dir = home / ".gemini" / "antigravity-cli"
            agy_dir.mkdir(parents=True)
            settings = agy_dir / "settings.json"
            settings.write_text(json.dumps({"model": "test-model"}) + "\n", encoding="utf-8")

            env = {**os.environ, "HOME": tmp}
            subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh")],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            installed_script = agy_dir / "statusline.py"
            self.assertTrue(installed_script.exists())
            self.assertTrue(os.access(installed_script, os.X_OK))
            bin_link = home / ".local" / "bin" / "agy-quota"
            self.assertTrue(bin_link.is_symlink())
            self.assertEqual(bin_link.resolve(), installed_script.resolve())

            updated = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(updated["model"], "test-model")
            self.assertEqual(updated["statusLine"]["command"], str(installed_script))
            self.assertTrue(updated["statusLine"]["enabled"])
            self.assertTrue((agy_dir / "settings.json.bak.agy-hud").exists())

            # Pipe demo.json into installed script to simulate agy statusLine invocation
            demo_bytes = (REPO_ROOT / "examples" / "demo.json").read_bytes()
            pipe_proc = subprocess.run(
                [str(installed_script)],
                input=demo_bytes,
                env=env,
                capture_output=True,
                check=True,
            )
            self.assertIn(b"Context", pipe_proc.stdout)
            self.assertTrue((agy_dir / "statusline-latest.json").exists())

            # Uninstall should remove statusLine, script, symlink, and keep user's other settings
            subprocess.run(
                ["bash", str(REPO_ROOT / "install.sh"), "--uninstall"],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertFalse(installed_script.exists())
            self.assertFalse(bin_link.exists())
            after = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(after, {"model": "test-model"})


if __name__ == "__main__":
    unittest.main()
