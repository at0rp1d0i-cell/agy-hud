#!/usr/bin/env python3
"""Antigravity CLI HUD statusLine & standalone quota viewer.

Warm-dark / Gruvbox-harmonized truecolor palette with thin horizontal bars
(━ / ─) so stacked lines breathe cleanly without merging into a solid block.

Usage:
  - As agy statusLine command: reads status JSON from stdin, atomically saves
    snapshot to ~/.gemini/antigravity-cli/statusline-latest.json, and prints
    a 3-line column-aligned HUD.
  - Standalone CLI (`agy-quota`): reads the latest snapshot and renders a
    detailed summary card. Supports `--watch [sec]`, `--hud`, `--json`,
    `--lang en|zh`, `--snapshot PATH`, and `--demo`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SNAPSHOT_PATH = Path.home() / ".gemini" / "antigravity-cli" / "statusline-latest.json"
PLAN_HISTORY_PATH = Path.home() / ".gemini" / "antigravity-cli" / "plan-history.jsonl"


def fg_hex(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"\033[38;2;{r};{g};{b}m"


RESET = "\033[0m"
DIM = "\033[2m"

# Semantic truecolor palette tuned for warm-dark terminals
C_MUTED = fg_hex("#8a8279")      # warm muted gray for labels & dividers
C_TRACK = fg_hex("#57504a")      # subtle track line for empty bar segments
C_VALUE = fg_hex("#ebdbb2")      # warm cream for secondary numbers

# Line 1: Context (sage green -> amber -> coral red)
C_CTX_OK = fg_hex("#8ec07c")
C_CTX_WARN = fg_hex("#fabd2f")
C_CTX_CRIT = fg_hex("#fb4934")

# Line 2: Gemini quota (sky cobalt blue -> amber -> coral red)
C_GEM_OK = fg_hex("#7aa2f7")
C_GEM_WARN = fg_hex("#e0af68")
C_GEM_CRIT = fg_hex("#f7768e")

# Line 3: 3P quota (warm terracotta coral -> soft magenta -> coral red)
C_3P_OK = fg_hex("#e08a58")
C_3P_WARN = fg_hex("#d3869b")
C_3P_CRIT = fg_hex("#fb4934")

# Cache & header accents
C_CACHE_HIGH = fg_hex("#8ec07c")
C_CACHE_MID = fg_hex("#fabd2f")
C_HEADER = fg_hex("#83a598")

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
BAR_FILLED = "━"
BAR_EMPTY = "─"

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "cli_desc": "Inspect the latest Antigravity CLI quota, context window, and cache hit rate",
        "arg_watch": "Continuously refresh the display (default every 2s)",
        "arg_hud": "Print the same 3-line aligned HUD shown at the bottom of agy",
        "arg_json": "Print the raw JSON snapshot",
        "arg_lang": "Display language for the summary card (default: auto-detect from locale)",
        "arg_snapshot": "Read from a specific JSON snapshot file instead of the default path",
        "arg_demo": "Preview using built-in sample data without modifying your saved snapshot",
        "full_unstarted": "full (timer idle)",
        "refreshed": "refreshed",
        "today_prefix": "today ",
        "reset_after": "in {dur} ({prefix}{hm})",
        "just_now": "just now",
        "ago": "{dur} ago",
        "updated_at": "updated {ts} ({age})",
        "no_data": "no data",
        "reset_label": "reset:",
        "cache_none": "n/a",
        "cache_hit_label": "cache hit:",
        "no_snapshot": (
            "No usage snapshot captured yet ({path}).\n"
            "Start `agy` once to trigger a statusLine update, or run with `--demo` to preview.\n"
        ),
    },
    "zh": {
        "cli_desc": "查看 Antigravity CLI 捕获的最新模型额度、上下文与缓存命中率",
        "arg_watch": "持续刷新显示（默认每 2 秒）",
        "arg_hud": "输出与 agy 底部相同的 3 行对齐 HUD",
        "arg_json": "输出原始 JSON 快照",
        "arg_lang": "卡片界面语言（默认按系统 locale 自动识别）",
        "arg_snapshot": "从指定的 JSON 快照文件读取，而不使用默认快照路径",
        "arg_demo": "使用内置示例数据预览效果（不会改写本机快照）",
        "full_unstarted": "满额未计时",
        "refreshed": "已刷新",
        "today_prefix": "今天 ",
        "reset_after": "{dur} 后 ({prefix}{hm})",
        "just_now": "刚刚",
        "ago": "{dur}前",
        "updated_at": "更新于 {ts} ({age})",
        "no_data": "无数据",
        "reset_label": "重置:",
        "cache_none": "暂无",
        "cache_hit_label": "缓存命中:",
        "no_snapshot": (
            "尚未捕获到用量快照 ({path})。\n"
            "请先启动一次 `agy` 触发 statusLine 更新，或加 `--demo` 预览效果。\n"
        ),
    },
}


def detect_lang(explicit: str | None = None) -> str:
    candidate = explicit or os.environ.get("AGY_HUD_LANG")
    if candidate:
        norm = candidate.strip().lower()
        if norm.startswith("zh"):
            return "zh"
        if norm.startswith("en"):
            return "en"
    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(key, "").strip().lower()
        if val:
            return "zh" if val.startswith("zh") else "en"
    return "en"


def strip_ansi(s: str) -> str:
    return ANSI_RE.sub("", s)


def parse_iso_utc(value: str | None) -> dt.datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.year <= 1970:
            return None
        return parsed
    except ValueError:
        return None


def fmt_duration(seconds: float | int | None) -> str:
    if seconds is None or seconds <= 0:
        return ""
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {mins:02d}m"
    if mins > 0:
        return f"{mins}m"
    return f"{total}s"


def remaining_seconds(entry: dict[str, Any], live: bool = False) -> int:
    if live:
        reset_dt = parse_iso_utc(entry.get("reset_time"))
        if reset_dt is not None:
            delta = (reset_dt - dt.datetime.now(dt.timezone.utc)).total_seconds()
            return max(0, int(delta))
    val = entry.get("reset_in_seconds")
    return int(val) if isinstance(val, (int, float)) and val > 0 else 0


def context_color(used_pct: float) -> str:
    if used_pct >= 85:
        return C_CTX_CRIT
    if used_pct >= 70:
        return C_CTX_WARN
    return C_CTX_OK


def quota_color(remaining_frac: float, family: str = "gemini") -> str:
    used_pct = (1.0 - max(0.0, min(1.0, remaining_frac))) * 100.0
    if family == "3p":
        if used_pct >= 90:
            return C_3P_CRIT
        if used_pct >= 75:
            return C_3P_WARN
        return C_3P_OK
    if used_pct >= 90:
        return C_GEM_CRIT
    if used_pct >= 75:
        return C_GEM_WARN
    return C_GEM_OK


def cache_color(hit_pct: float) -> str:
    if hit_pct >= 70:
        return C_CACHE_HIGH
    if hit_pct >= 30:
        return C_CACHE_MID
    return C_MUTED


def hud_bar(fill_ratio: float, color: str, width: int = 10) -> str:
    clamped = max(0.0, min(1.0, fill_ratio))
    filled = round(clamped * width)
    if clamped > 0 and filled == 0:
        filled = 1
    empty = width - filled
    out = ""
    if filled > 0:
        out += f"{color}{BAR_FILLED * filled}{RESET}"
    if empty > 0:
        out += f"{C_TRACK}{BAR_EMPTY * empty}{RESET}"
    return out


def fmt_tokens(n: int | float | None) -> str:
    if not isinstance(n, (int, float)) or n <= 0:
        return "0"
    if n >= 1_000_000:
        val = n / 1_000_000
        return f"{val:.1f}M" if val < 10 else f"{val:.0f}M"
    if n >= 100_000:
        return f"{n / 1_000:.0f}k"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(int(n))


def fmt_ctx_max(size: int | float | None) -> str:
    if not isinstance(size, (int, float)) or size <= 0:
        return "?"
    s = int(size)
    if s % 1_048_576 == 0:
        return f"{s // 1_048_576}M"
    if s % 1_000_000 == 0:
        return f"{s // 1_000_000}M"
    if s % 1_024 == 0 and s >= 65_536:
        return f"{s // 1_024}k"
    if s >= 1_000:
        return f"{round(s / 1_000)}k"
    return str(s)


def fmt_pct_compact(frac: float) -> str:
    pct = max(0.0, min(100.0, frac * 100.0))
    if 0 < pct < 10:
        return f"{pct:.1f}%"
    return f"{pct:.0f}%"


def extract_context_metrics(ctx: dict[str, Any]) -> dict[str, Any]:
    win_size = ctx.get("context_window_size") or 0
    raw_used_pct = ctx.get("used_percentage")
    raw_used_pct = float(raw_used_pct) if isinstance(raw_used_pct, (int, float)) else 0.0

    usage = ctx.get("current_usage") if isinstance(ctx.get("current_usage"), dict) else {}

    base_in = usage.get("input_tokens")
    base_in = int(base_in) if isinstance(base_in, (int, float)) else 0

    cache_read = (
        usage.get("cache_read_input_tokens")
        or usage.get("cached_input_tokens")
        or usage.get("cached_tokens")
        or usage.get("cache_read_tokens")
        or 0
    )
    cache_read = int(cache_read) if isinstance(cache_read, (int, float)) else 0

    cache_create = (
        usage.get("cache_creation_input_tokens")
        or usage.get("cache_write_input_tokens")
        or 0
    )
    cache_create = int(cache_create) if isinstance(cache_create, (int, float)) else 0

    additive_total = base_in + cache_read + cache_create
    pct_est = (win_size * raw_used_pct / 100.0) if (win_size > 0 and raw_used_pct > 0) else 0.0

    # Providers differ on whether input_tokens already includes cached tokens;
    # pick whichever total agrees with used_percentage when cache_create == 0.
    if usage and additive_total > 0:
        if (
            cache_create == 0
            and cache_read > 0
            and base_in >= cache_read
            and pct_est > 0
            and abs(base_in - pct_est) < abs(additive_total - pct_est)
        ):
            turn_input = base_in
        else:
            turn_input = additive_total
        used_pct = min(100.0, turn_input / win_size * 100.0) if win_size > 0 else raw_used_pct
    elif pct_est > 0:
        turn_input = int(round(pct_est))
        used_pct = raw_used_pct
    else:
        turn_input = 0
        used_pct = 0.0

    cache_hit_pct: float | None = None
    if usage and turn_input > 0 and (
        "cache_read_input_tokens" in usage
        or "cached_input_tokens" in usage
        or "cached_tokens" in usage
        or "cache_read_tokens" in usage
    ):
        cache_hit_pct = min(100.0, max(0.0, cache_read / turn_input * 100.0))

    return {
        "used_tokens": turn_input,
        "window_size": win_size,
        "used_pct": used_pct,
        "cache_read": cache_read,
        "cache_hit_pct": cache_hit_pct,
        "total_in": ctx.get("total_input_tokens") or 0,
        "total_out": ctx.get("total_output_tokens") or 0,
    }


def save_snapshot(raw_bytes: bytes, path: Path = SNAPSHOT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".statusline-", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw_bytes)
        os.replace(tmp_name, path)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def align_on_first_sep(lines: list[str], sep_token: str) -> list[str]:
    """Pad each line so its first separator lands in the exact same column."""
    positions: list[tuple[int, int] | None] = []
    for line in lines:
        idx = line.find(sep_token)
        if idx < 0:
            positions.append(None)
        else:
            vis_head = len(strip_ansi(line[:idx]))
            positions.append((idx, vis_head))

    target = max((p[1] for p in positions if p is not None), default=0)
    aligned: list[str] = []
    for line, pos in zip(lines, positions):
        if pos is None:
            aligned.append(line)
        else:
            idx, vis_head = pos
            aligned.append(line[:idx] + (" " * (target - vis_head)) + line[idx:])
    return aligned


def fmt_quota_bar_segment(
    entry: dict[str, Any] | None,
    *,
    family: str,
    bar_width: int = 10,
    live: bool = False,
) -> str:
    if not isinstance(entry, dict) or not isinstance(
        entry.get("remaining_fraction"), (int, float)
    ):
        return f"{C_MUTED}--{RESET}"
    frac = float(entry["remaining_fraction"])
    color = quota_color(frac, family=family)
    bar = hud_bar(frac, color, width=bar_width)
    pct_str = f"{color}{fmt_pct_compact(frac)}{RESET}"
    dur = fmt_duration(remaining_seconds(entry, live=live))
    reset_str = f" {C_MUTED}({dur}){RESET}" if dur else ""
    return f"{bar} {pct_str}{reset_str}"


def render_hud(data: dict[str, Any], *, live: bool = False) -> str:
    quota = data.get("quota") or {}
    ctx = data.get("context_window") or {}
    ctx_m = extract_context_metrics(ctx)
    width = data.get("terminal_width") or 120

    sep = f" {C_TRACK}│{RESET} "
    dot = f" {C_TRACK}·{RESET} "
    bar_w = 10 if width >= 100 else 8

    # Line 1: Context (sage green) + Cache + Tokens
    c_color = context_color(ctx_m["used_pct"])
    c_bar = hud_bar(ctx_m["used_pct"] / 100.0, c_color, width=bar_w)
    used_tok = fmt_tokens(ctx_m["used_tokens"])
    max_tok = fmt_ctx_max(ctx_m["window_size"])
    pct_txt = f"{ctx_m['used_pct']:.1f}%" if ctx_m["used_pct"] < 10 else f"{ctx_m['used_pct']:.0f}%"

    ctx_left = (
        f"{C_MUTED}Context{RESET} {c_bar} "
        f"{c_color}{pct_txt}{RESET} {C_MUTED}({used_tok}/{max_tok}){RESET}"
    )

    hit = ctx_m["cache_hit_pct"]
    if hit is not None:
        hit_detail = f" {C_MUTED}({fmt_tokens(ctx_m['cache_read'])}){RESET}" if ctx_m["cache_read"] > 0 else ""
        cache_part = f"{C_MUTED}Cache{RESET} {cache_color(hit)}{hit:.0f}%{RESET}{hit_detail}"
    else:
        cache_part = f"{C_MUTED}Cache --{RESET}"

    tok_part = (
        f"{C_MUTED}Tokens in{RESET} {C_VALUE}{fmt_tokens(ctx_m['total_in'])}{RESET}"
        f" {C_MUTED}/ out{RESET} {C_VALUE}{fmt_tokens(ctx_m['total_out'])}{RESET}"
    )
    line1 = f"{ctx_left}{sep}{cache_part}{dot}{tok_part}"

    # Line 2: Gemini (sky cobalt blue)
    g5 = quota.get("gemini-5h")
    g7 = quota.get("gemini-weekly")
    gem_left = f"{C_MUTED}Gemini {RESET} {fmt_quota_bar_segment(g5, family='gemini', bar_width=bar_w, live=live)}"
    gem_7d = f"{C_MUTED}7d{RESET} {fmt_quota_bar_segment(g7, family='gemini', bar_width=bar_w, live=live)}"
    line2 = f"{gem_left}{sep}{gem_7d}"

    # Line 3: 3P (warm terracotta coral)
    p5 = quota.get("3p-5h")
    p7 = quota.get("3p-weekly")
    tp_left = f"{C_MUTED}3P     {RESET} {fmt_quota_bar_segment(p5, family='3p', bar_width=bar_w, live=live)}"
    tp_7d = f"{C_MUTED}7d{RESET} {fmt_quota_bar_segment(p7, family='3p', bar_width=bar_w, live=live)}"
    line3 = f"{tp_left}{sep}{tp_7d}"

    return "\n".join(align_on_first_sep([line1, line2, line3], sep))


def fmt_local_reset(entry: dict[str, Any], lang: str = "en") -> str:
    msg = MESSAGES[lang]
    reset_dt = parse_iso_utc(entry.get("reset_time"))
    if reset_dt is None:
        return f"{C_MUTED}{msg['full_unstarted']}{RESET}"
    local_dt = reset_dt.astimezone()
    now_local = dt.datetime.now().astimezone()
    rem = int((reset_dt - dt.datetime.now(dt.timezone.utc)).total_seconds())
    if rem <= 0:
        return f"{C_CTX_OK}{msg['refreshed']}{RESET}"
    day_prefix = (
        msg["today_prefix"]
        if local_dt.date() == now_local.date()
        else local_dt.strftime("%m-%d ")
    )
    return msg["reset_after"].format(
        dur=fmt_duration(rem),
        prefix=day_prefix,
        hm=local_dt.strftime("%H:%M"),
    )


def render_card(data: dict[str, Any], mtime: float, *, lang: str = "en") -> str:
    msg = MESSAGES[lang]
    quota = data.get("quota") or {}
    ctx = data.get("context_window") or {}
    ctx_m = extract_context_metrics(ctx)
    model = (data.get("model") or {}).get("display_name") or "-"
    tier = data.get("plan_tier") or "-"
    version = data.get("version") or "-"

    age_sec = max(0, int(time.time() - mtime))
    age_str = msg["just_now"] if age_sec < 5 else msg["ago"].format(dur=fmt_duration(age_sec))
    updated_local = dt.datetime.fromtimestamp(mtime).strftime("%H:%M:%S")
    updated_str = msg["updated_at"].format(ts=updated_local, age=age_str)

    lines = [
        f"{C_HEADER}[{model} | {tier}]{RESET}  {C_MUTED}agy v{version} · {updated_str}{RESET}",
        f"{C_TRACK}{'─' * 76}{RESET}",
    ]

    rows = [
        ("Gemini 5h", quota.get("gemini-5h"), "gemini"),
        ("Gemini 7d", quota.get("gemini-weekly"), "gemini"),
        ("3P     5h", quota.get("3p-5h"), "3p"),
        ("3P     7d", quota.get("3p-weekly"), "3p"),
    ]
    for label, entry, family in rows:
        if not isinstance(entry, dict) or not isinstance(
            entry.get("remaining_fraction"), (int, float)
        ):
            lines.append(f"  {C_MUTED}{label}{RESET}   {C_MUTED}{msg['no_data']}{RESET}")
            continue
        frac = float(entry["remaining_fraction"])
        color = quota_color(frac, family=family)
        bar = hud_bar(frac, color, width=16)
        reset_info = fmt_local_reset(entry, lang=lang)
        lines.append(
            f"  {C_MUTED}{label}{RESET}  {bar}  {color}{frac * 100:5.1f}%{RESET}  "
            f"{C_MUTED}{msg['reset_label']}{RESET} {reset_info}"
        )

    lines.append(f"{C_TRACK}{'─' * 76}{RESET}")
    c_color = context_color(ctx_m["used_pct"])
    c_bar = hud_bar(ctx_m["used_pct"] / 100.0, c_color, width=16)
    used_tok = fmt_tokens(ctx_m["used_tokens"])
    max_tok = fmt_ctx_max(ctx_m["window_size"])
    hit = ctx_m["cache_hit_pct"]
    if hit is not None:
        cache_str = f"{cache_color(hit)}{hit:.1f}%{RESET} {C_MUTED}(hit {fmt_tokens(ctx_m['cache_read'])}){RESET}"
    else:
        cache_str = f"{C_MUTED}{msg['cache_none']}{RESET}"

    lines.append(
        f"  {C_MUTED}Context  {RESET}  {c_bar}  {c_color}{ctx_m['used_pct']:5.1f}%{RESET}  "
        f"{C_MUTED}({used_tok}/{max_tok}) · {msg['cache_hit_label']}{RESET} {cache_str}"
    )
    lines.append(
        f"  {C_MUTED}Tokens   {RESET}  {C_MUTED}in{RESET} {C_VALUE}{fmt_tokens(ctx_m['total_in'])}{RESET}"
        f" {C_MUTED}/ out{RESET} {C_VALUE}{fmt_tokens(ctx_m['total_out'])}{RESET}"
    )
    return "\n".join(lines)


def build_demo_snapshot() -> dict[str, Any]:
    now = dt.datetime.now(dt.timezone.utc)

    def future_iso(seconds: int) -> str:
        return (now + dt.timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "model": {"id": "gemini-pro", "display_name": "Gemini Pro (High)", "effort": "high"},
        "version": "2.0.0",
        "plan_tier": "Ultra",
        "terminal_width": 120,
        "context_window": {
            "total_input_tokens": 1_840_000,
            "total_output_tokens": 42_600,
            "context_window_size": 1_048_576,
            "used_percentage": 34.2,
            "remaining_percentage": 65.8,
            "current_usage": {
                "input_tokens": 68_400,
                "output_tokens": 2_150,
                "cache_creation_input_tokens": 14_200,
                "cache_read_input_tokens": 276_000,
            },
        },
        "quota": {
            "gemini-5h": {
                "remaining_fraction": 0.72,
                "reset_time": future_iso(3 * 3600 + 24 * 60),
                "reset_in_seconds": 3 * 3600 + 24 * 60,
            },
            "gemini-weekly": {
                "remaining_fraction": 0.86,
                "reset_time": future_iso(4 * 86400 + 11 * 3600),
                "reset_in_seconds": 4 * 86400 + 11 * 3600,
            },
            "3p-5h": {
                "remaining_fraction": 0.45,
                "reset_time": future_iso(1 * 3600 + 48 * 60),
                "reset_in_seconds": 1 * 3600 + 48 * 60,
            },
            "3p-weekly": {
                "remaining_fraction": 1.0,
                "reset_time": "",
                "reset_in_seconds": 0,
            },
        },
    }


def record_plan_tier_change(plan_tier: str | None, path: Path = PLAN_HISTORY_PATH) -> None:
    """Append a timestamped record only when plan_tier changes (zero writes on normal turns)."""
    tier = (plan_tier or "").strip()
    if not tier:
        return
    last_tier: str | None = None
    try:
        if path.exists():
            lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if lines:
                last_obj = json.loads(lines[-1])
                if isinstance(last_obj, dict):
                    last_tier = str(last_obj.get("plan_tier") or "").strip()
        if last_tier == tier:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "plan_tier": tier,
        }
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except (OSError, json.JSONDecodeError):
        pass


def run_statusline_mode() -> int:
    raw = sys.stdin.buffer.read()
    if not raw.strip():
        return 0
    save_snapshot(raw)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 0
    if isinstance(data, dict):
        record_plan_tier_change(data.get("plan_tier"))
        sys.stdout.write(render_hud(data, live=False))
    return 0


def run_viewer_mode(args: argparse.Namespace) -> int:
    lang = detect_lang(args.lang)
    msg = MESSAGES[lang]
    snap_path = Path(args.snapshot).expanduser() if args.snapshot else SNAPSHOT_PATH

    if not args.demo and not snap_path.exists():
        sys.stderr.write(msg["no_snapshot"].format(path=snap_path))
        return 1

    def show_once() -> None:
        if args.demo:
            data = build_demo_snapshot()
            raw = json.dumps(data, indent=2)
            mtime = time.time()
        else:
            raw = snap_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            mtime = snap_path.stat().st_mtime

        if args.json:
            print(raw)
            return
        if args.hud:
            print(render_hud(data, live=True))
        else:
            print(render_card(data, mtime, lang=lang))

    if args.watch is not None:
        interval = max(0.5, args.watch)
        try:
            while True:
                sys.stdout.write("\033[2J\033[H")
                show_once()
                sys.stdout.flush()
                time.sleep(interval)
        except KeyboardInterrupt:
            return 0
    else:
        show_once()
    return 0


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main() -> int:
    _ensure_utf8_stdio()
    if not sys.stdin.isatty() and len(sys.argv) == 1:
        return run_statusline_mode()

    help_lang = detect_lang()
    msg = MESSAGES[help_lang]

    parser = argparse.ArgumentParser(
        prog="agy-quota",
        description=msg["cli_desc"],
    )
    parser.add_argument(
        "-w",
        "--watch",
        nargs="?",
        const=2.0,
        type=float,
        metavar="SEC",
        help=msg["arg_watch"],
    )
    parser.add_argument(
        "--hud",
        action="store_true",
        help=msg["arg_hud"],
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help=msg["arg_json"],
    )
    parser.add_argument(
        "--lang",
        choices=("en", "zh"),
        default=None,
        help=msg["arg_lang"],
    )
    parser.add_argument(
        "--snapshot",
        metavar="PATH",
        default=None,
        help=msg["arg_snapshot"],
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help=msg["arg_demo"],
    )
    args = parser.parse_args()
    return run_viewer_mode(args)


if __name__ == "__main__":
    raise SystemExit(main())
