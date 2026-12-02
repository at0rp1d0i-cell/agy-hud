#!/usr/bin/env python3
"""Antigravity CLI (agy) token usage, API cost & quota window value estimator.

Scans local agy transcripts (~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl),
separates Gemini and 3P models, aggregates by base model (or expands by reasoning effort),
maps against verified official API prices (with optional LiteLLM sync & local overrides),
and back-calculates implied dollar value of active 5h/7d quota windows from statusline-latest.json.

Zero third-party dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

AGY_DIR = Path.home() / ".gemini" / "antigravity-cli"
DEFAULT_BRAIN_DIR = AGY_DIR / "brain"
DEFAULT_SNAPSHOT_PATH = AGY_DIR / "statusline-latest.json"
DEFAULT_PRICING_PATH = AGY_DIR / "pricing.json"
DEFAULT_LITELLM_CACHE = AGY_DIR / "pricing-litellm-cache.json"
DEFAULT_PLANS_PATH = AGY_DIR / "plans.json"
DEFAULT_PLAN_HISTORY_PATH = AGY_DIR / "plan-history.jsonl"
DEFAULT_COST_CACHE_PATH = AGY_DIR / "cost-cache.json"

LITELLM_PRICING_URL = (
    "https://raw.githubusercontent.com/BerriAI/litellm/main/"
    "model_prices_and_context_window.json"
)
CACHE_SCHEMA_VERSION = 1


def fg_hex(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"\033[38;2;{r};{g};{b}m"


RESET = "\033[0m"
BOLD = "\033[1m"

# Warm-dark Gruvbox-harmonized palette (matching statusline.py)
C_MUTED = fg_hex("#8a8279")
C_TRACK = fg_hex("#57504a")
C_VALUE = fg_hex("#ebdbb2")
C_HEADER = fg_hex("#83a598")
C_OK = fg_hex("#8ec07c")
C_WARN = fg_hex("#fabd2f")
C_CRIT = fg_hex("#fb4934")
C_GEM = fg_hex("#7aa2f7")
C_3P = fg_hex("#e08a58")

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Built-in verified API pricing (USD per 1M tokens, checked 2026-12-02).
# Fields:
#   input / cache_read / output: base rates (USD / 1M tokens)
#   threshold: optional context size (input + cache_read) where long-context rates apply
#   over_input / over_cache_read / over_output: rates when context > threshold
#   source: "official" | "estimated"
#   note: short provenance note
BUILTIN_PRICING: dict[str, dict[str, Any]] = {
    # --- Gemini 4 (ai.google.dev, flat rate + 5% implicit caching, output includes thinking) ---
    "gemini-4-carbon": {
        "input": 4.00,
        "cache_read": 0.20,
        "output": 20.00,
        "source": "official",
        "note": "ai.google.dev paid tier (post-Dec 1 2026 standard)",
    },
    "gemini-4-argon": {
        "input": 4.00,
        "cache_read": 0.20,
        "output": 20.00,
        "source": "official",
        "note": "ai.google.dev paid tier",
    },
    "gemini-4-neon": {
        "input": 3.00,
        "cache_read": 0.15,
        "output": 15.00,
        "source": "official",
        "note": "ai.google.dev paid tier",
    },
    "gemini-4-hydrogen": {
        "input": 1.50,
        "cache_read": 0.075,
        "output": 7.50,
        "source": "official",
        "note": "ai.google.dev paid tier",
    },
    # --- Gemini 3 / 2.5 ---
    "gemini-3.8-flash": {
        "input": 0.75,
        "cache_read": 0.075,
        "output": 3.75,
        "source": "official",
        "note": "ai.google.dev introductory rate (through 2026-12-31)",
    },
    "gemini-3.5-flash-lite": {
        "input": 0.30,
        "cache_read": 0.03,
        "output": 2.50,
        "source": "official",
        "note": "ai.google.dev paid tier",
    },
    "gemini-3.1-pro": {
        "input": 2.00,
        "cache_read": 0.20,
        "output": 12.00,
        "threshold": 200_000,
        "over_input": 4.00,
        "over_cache_read": 0.40,
        "over_output": 18.00,
        "source": "official",
        "note": "ai.google.dev tiered at 200k",
    },
    "gemini-3-pro": {
        "input": 2.00,
        "cache_read": 0.20,
        "output": 12.00,
        "threshold": 200_000,
        "over_input": 4.00,
        "over_cache_read": 0.40,
        "over_output": 18.00,
        "source": "official",
        "note": "ai.google.dev tiered at 200k",
    },
    "gemini-2.5-pro": {
        "input": 1.25,
        "cache_read": 0.125,
        "output": 10.00,
        "threshold": 200_000,
        "over_input": 2.50,
        "over_cache_read": 0.25,
        "over_output": 15.00,
        "source": "official",
        "note": "ai.google.dev tiered at 200k",
    },
    "gemini-2.5-flash": {
        "input": 0.30,
        "cache_read": 0.03,
        "output": 2.50,
        "source": "official",
        "note": "ai.google.dev paid tier",
    },
    # --- Antigravity internal orchestrator & worker models (estimated) ---
    "gemini-pro-orchestrator-neon": {
        "input": 3.00,
        "cache_read": 0.15,
        "output": 15.00,
        "source": "estimated",
        "note": "priced by primary model (gemini-4-neon); sub-switches not separated",
    },
    "gemini-pro-orchestrator-argon": {
        "input": 4.00,
        "cache_read": 0.20,
        "output": 20.00,
        "source": "estimated",
        "note": "priced by primary model (gemini-4-argon); sub-switches not separated",
    },
    "gemini-pro-orchestrator": {
        "input": 4.00,
        "cache_read": 0.20,
        "output": 20.00,
        "source": "estimated",
        "note": "priced by primary model (gemini-4-carbon); sub-switches not separated",
    },
    "gemini-flash-worker-agy": {
        "input": 1.50,
        "cache_read": 0.075,
        "output": 7.50,
        "source": "estimated",
        "note": "internal orchestrator worker; proxy as gemini-4-hydrogen (unconfirmed)",
    },
    # --- 3P: Anthropic Claude (Vertex AI Global == Anthropic standard pay-as-you-go) ---
    "claude-opus-5-5": {
        "input": 4.00,
        "cache_read": 0.20,
        "output": 20.00,
        "source": "official",
        "note": "claude.com / Vertex AI global flat 1M; excludes 1.25x/2x cache-write premium",
    },
    "claude-sonnet-5-5": {
        "input": 2.00,
        "cache_read": 0.10,
        "output": 10.00,
        "source": "official",
        "note": "claude.com / Vertex AI global flat 1M; excludes 1.25x/2x cache-write premium",
    },
    "claude-haiku-5-5": {
        "input": 0.10,
        "cache_read": 0.01,
        "output": 0.50,
        "threshold": 100_000,
        "over_input": 0.50,
        "over_cache_read": 0.05,
        "over_output": 2.50,
        "source": "official",
        "note": "claude.com tiered at 100k",
    },
    "claude-opus-4-6": {
        "input": 5.00,
        "cache_read": 0.50,
        "output": 25.00,
        "source": "official",
        "note": "claude.com / Vertex AI global flat 1M",
    },
    "claude-opus-4-5": {
        "input": 5.00,
        "cache_read": 0.50,
        "output": 25.00,
        "source": "official",
        "note": "claude.com / Vertex AI global",
    },
    "claude-sonnet-4-6": {
        "input": 3.00,
        "cache_read": 0.30,
        "output": 15.00,
        "source": "official",
        "note": "claude.com / Vertex AI global flat 1M",
    },
    "claude-sonnet-4-5": {
        "input": 3.00,
        "cache_read": 0.30,
        "output": 15.00,
        "source": "official",
        "note": "claude.com / Vertex AI global",
    },
    # --- 3P: OpenAI gpt-oss on Vertex AI Model Garden MaaS ---
    "gpt-oss-120b": {
        "input": 0.09,
        "cache_read": 0.009,
        "output": 0.36,
        "source": "official",
        "note": "Vertex AI MaaS (openai/gpt-oss-120b-maas)",
    },
    "gpt-oss-20b": {
        "input": 0.07,
        "cache_read": 0.007,
        "output": 0.25,
        "source": "official",
        "note": "Vertex AI MaaS (openai/gpt-oss-20b-maas)",
    },
}

# Known monthly subscription list prices (USD) for auto-detected plan_tier names
DEFAULT_PLAN_MONTHLY_USD: dict[str, float] = {
    "google ai pro": 19.99,
    "pro": 19.99,
    "google ai ultra": 199.99,
    "ultra": 199.99,
}

EFFORT_SUFFIX_RE = re.compile(
    r"^(?P<base>.+?)-(?P<effort>(?:tiered-)?(?:minimal|low|medium|high|xhigh|max))$"
)

MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "cli_desc": "Estimate equivalent API cost & quota window value from local Antigravity CLI transcripts",
        "arg_family": "Filter by model family: all (default), gemini, or 3p",
        "arg_by_effort": "Break down models by reasoning effort (low / medium / high / xhigh)",
        "arg_daily": "Show daily breakdown table",
        "arg_windows": "Show only the current quota window value back-calculation",
        "arg_since": "Include turns on or after local date YYYY-MM-DD",
        "arg_until": "Include turns on or before local date YYYY-MM-DD",
        "arg_days": "Include only the last N local calendar days (including today)",
        "arg_today": "Include only today's usage",
        "arg_plan": "Compare total cost against a monthly subscription price in USD (e.g. 19.99 or 199.99)",
        "arg_plans_file": "Path to subscription periods JSON (default: ~/.gemini/antigravity-cli/plans.json)",
        "arg_pricing_file": "Path to custom pricing overrides JSON (default: ~/.gemini/antigravity-cli/pricing.json)",
        "arg_update_pricing": "Download latest LiteLLM pricing catalog to local cache and exit",
        "arg_brain_dir": "Path to agy brain directory (default: ~/.gemini/antigravity-cli/brain)",
        "arg_snapshot": "Path to statusline-latest.json for quota window back-calculation",
        "arg_include_errors": "Include ERROR steps in addition to DONE steps",
        "arg_no_cache": "Bypass the local mtime scan cache",
        "arg_json": "Output machine-readable JSON",
        "arg_lang": "Display language: en or zh (default: auto-detect from locale)",
        "arg_demo": "Preview using built-in sample data without reading local logs",
        "header_title": "agy-cost · API Value Report",
        "range_all": "all local history",
        "steps_unit": "turns",
        "convs_unit": "sessions",
        "sec_gemini": "Gemini Models",
        "sec_3p": "3P Models (Claude / gpt-oss / etc.)",
        "sec_combined": "Combined Summary",
        "sec_daily": "Daily Breakdown",
        "sec_windows": "Current Quota Window Valuation (Back-Calculated)",
        "sec_plans": "Subscription Periods (Pro / Ultra ROI)",
        "col_model": "Model",
        "col_effort": "Effort",
        "col_turns": "Turns",
        "col_in": "Uncached In",
        "col_cache": "Cache Read",
        "col_out": "Output",
        "col_hit": "Hit%",
        "col_cost": "API Value",
        "col_date": "Date",
        "col_total": "Total",
        "col_window": "Window",
        "col_used": "Used",
        "col_spent": "Local Spend",
        "col_implied": "Implied 100%",
        "col_rem_val": "Est. Left",
        "subtotal": "Subtotal",
        "empty_data": "No matching usage records found.",
        "note_est": "~ marked rows use estimated/proxy pricing (see README Known Limitations).",
        "note_unpriced": "Unpriced models (cost counted as $0; override in pricing.json): ",
        "note_window_caveat": "Implied value = local_spend / used_pct (lower bound if account was also used on another host/IDE).",
        "note_low_sample": "* low sample (<8% used); estimate stabilizes as usage grows.",
        "plan_roi_line": "Subscription check (${price:.2f}/mo): equivalent value ${cost:.2f} over {days}d ({roi:.2f}x of monthly fee · ~${runrate:.0f}/mo pace)",
        "window_idle": "full (idle)",
        "window_low": "-- (<3% used)",
        "no_snapshot": "No statusline-latest.json found; start `agy` once to enable window valuation.",
        "pricing_updated": "Saved LiteLLM pricing cache ({count} entries) to {path}",
        "pricing_update_err": "Failed to fetch LiteLLM pricing catalog: {err}",
    },
    "zh": {
        "cli_desc": "统计本地 Antigravity CLI 用量、按官方 API 价估算价值并反推当前额度窗口估值",
        "arg_family": "按模型家族筛选：all（默认）、gemini 或 3p",
        "arg_by_effort": "按思考深度（low / medium / high / xhigh）展开各模型",
        "arg_daily": "显示按日汇总表",
        "arg_windows": "仅显示当前额度窗口反推估值",
        "arg_since": "仅统计该本地日期及之后（YYYY-MM-DD）",
        "arg_until": "仅统计该本地日期及之前（YYYY-MM-DD）",
        "arg_days": "仅统计最近 N 个本地自然日（含今天）",
        "arg_today": "仅统计今天的用量",
        "arg_plan": "与指定订阅月费（美元，如 19.99 或 199.99）对比回本倍数",
        "arg_plans_file": "分段订阅配置文件路径（默认 ~/.gemini/antigravity-cli/plans.json）",
        "arg_pricing_file": "自定义价格覆盖 JSON 路径（默认 ~/.gemini/antigravity-cli/pricing.json）",
        "arg_update_pricing": "从 LiteLLM 拉取最新价格表缓存到本地并退出",
        "arg_brain_dir": "agy brain 目录路径（默认 ~/.gemini/antigravity-cli/brain）",
        "arg_snapshot": "用于反推当前窗口估值的 statusline-latest.json 路径",
        "arg_include_errors": "除 DONE 步外也纳入 ERROR 步",
        "arg_no_cache": "跳过本地文件 mtime 扫描缓存",
        "arg_json": "输出机器可读 JSON",
        "arg_lang": "显示语言：en 或 zh（默认按系统 locale 自动识别）",
        "arg_demo": "使用内置示例数据预览（不读取本机日志）",
        "header_title": "agy-cost · API 等效价值统计",
        "range_all": "全部本机历史",
        "steps_unit": "次调用",
        "convs_unit": "个会话",
        "sec_gemini": "Gemini 模型",
        "sec_3p": "3P 模型（Claude / gpt-oss 等）",
        "sec_combined": "合并汇总",
        "sec_daily": "按日明细",
        "sec_windows": "当前额度窗口反推估值",
        "sec_plans": "分段订阅回本统计（Pro / Ultra）",
        "col_model": "模型",
        "col_effort": "思考深度",
        "col_turns": "调用",
        "col_in": "新输入",
        "col_cache": "缓存读取",
        "col_out": "输出",
        "col_hit": "命中率",
        "col_cost": "API 价值",
        "col_date": "日期",
        "col_total": "合计",
        "col_window": "窗口",
        "col_used": "已用",
        "col_spent": "本窗本机消耗",
        "col_implied": "反推满窗",
        "col_rem_val": "预计余额",
        "subtotal": "小计",
        "empty_data": "未找到符合条件的用量记录。",
        "note_est": "带 ~ 标记的模型为估算/代理口径（详见 README 已知限制）。",
        "note_unpriced": "未定价模型（暂计 $0，可在 pricing.json 补充）：",
        "note_window_caveat": "反推公式 = 本窗本机消耗 / 已用比例（若同账号在 IDE/其他机器使用，本估值偏保守下界）。",
        "note_low_sample": "* 已用比例 <8%，样本偏小，随用量增加会趋稳。",
        "plan_roi_line": "订阅对比（${price:.2f}/月）：{days} 天等效价值 ${cost:.2f}（月费回本 {roi:.2f}x · 折合 ~${runrate:.0f}/月）",
        "window_idle": "满额未计时",
        "window_low": "-- (已用<3%)",
        "no_snapshot": "未找到 statusline-latest.json；请先启动一次 `agy` 以启用当前窗口反推。",
        "pricing_updated": "已保存 LiteLLM 价格缓存（{count} 条）到 {path}",
        "pricing_update_err": "拉取 LiteLLM 价格表失败：{err}",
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


def display_width(s: str) -> int:
    clean = strip_ansi(s)
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in clean)


def pad_right(s: str, width: int) -> str:
    return s + (" " * max(0, width - display_width(s)))


def pad_left(s: str, width: int) -> str:
    return (" " * max(0, width - display_width(s))) + s


def fmt_tokens(n: int | float | None) -> str:
    if not isinstance(n, (int, float)) or n <= 0:
        return "0"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        val = n / 1_000_000
        return f"{val:.2f}M" if val < 10 else f"{val:.1f}M"
    if n >= 100_000:
        return f"{n / 1_000:.0f}k"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(int(n))


def fmt_usd(amount: float) -> str:
    if amount >= 1000:
        return f"${amount:,.2f}"
    return f"${amount:.2f}"


def parse_iso_utc(value: str | None) -> dt.datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.year <= 1970:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except ValueError:
        return None


def model_family(model_id: str) -> str:
    ml = (model_id or "").strip().lower()
    if ml.startswith("gemini"):
        return "gemini"
    return "3p"


def split_model_and_effort(model_id: str) -> tuple[str, str]:
    raw = (model_id or "unknown").strip()
    low = raw.lower()
    if low.startswith("gemini-pro-orchestrator") or low == "gemini-flash-worker-agy":
        return low, "-"
    m = EFFORT_SUFFIX_RE.match(low)
    if m:
        return m.group("base"), m.group("effort")
    return low, "-"


def _extract_litellm_entry(raw: dict[str, Any]) -> dict[str, Any] | None:
    in_tok = raw.get("input_cost_per_token")
    out_tok = raw.get("output_cost_per_token")
    if not isinstance(in_tok, (int, float)) or not isinstance(out_tok, (int, float)):
        return None
    cr_tok = raw.get("cache_read_input_token_cost")
    entry: dict[str, Any] = {
        "input": float(in_tok) * 1_000_000.0,
        "cache_read": float(cr_tok) * 1_000_000.0 if isinstance(cr_tok, (int, float)) else float(in_tok) * 100_000.0,
        "output": float(out_tok) * 1_000_000.0,
        "source": "litellm",
    }
    in_over = raw.get("input_cost_per_token_above_200k_tokens")
    out_over = raw.get("output_cost_per_token_above_200k_tokens")
    cr_over = raw.get("cache_read_input_token_cost_above_200k_tokens")
    if isinstance(in_over, (int, float)) and isinstance(out_over, (int, float)):
        entry["threshold"] = 200_000
        entry["over_input"] = float(in_over) * 1_000_000.0
        entry["over_output"] = float(out_over) * 1_000_000.0
        entry["over_cache_read"] = (
            float(cr_over) * 1_000_000.0 if isinstance(cr_over, (int, float)) else entry["cache_read"]
        )
    return entry


def load_pricing_table(
    user_pricing_path: Path = DEFAULT_PRICING_PATH,
    litellm_cache_path: Path = DEFAULT_LITELLM_CACHE,
) -> dict[str, dict[str, Any]]:
    # Layer 1 (lowest): optional cached LiteLLM table
    table: dict[str, dict[str, Any]] = {}
    if litellm_cache_path.exists():
        try:
            raw = json.loads(litellm_cache_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, dict):
                        norm_k = k.split("/")[-1].lower()
                        parsed = _extract_litellm_entry(v)
                        if parsed and norm_k not in table:
                            table[norm_k] = parsed
        except (OSError, json.JSONDecodeError):
            pass

    # Layer 2: built-in verified official table (beats generic LiteLLM entries for agy model IDs)
    for k, v in BUILTIN_PRICING.items():
        table[k.lower()] = dict(v)

    # Layer 3 (highest): user custom overrides
    if user_pricing_path.exists():
        try:
            user_raw = json.loads(user_pricing_path.read_text(encoding="utf-8"))
            if isinstance(user_raw, dict):
                for k, v in user_raw.items():
                    if isinstance(v, dict) and "input" in v and "output" in v:
                        entry = dict(v)
                        entry.setdefault("cache_read", float(v["input"]) * 0.1)
                        entry.setdefault("source", "custom")
                        table[k.strip().lower()] = entry
        except (OSError, json.JSONDecodeError):
            pass

    return table


def resolve_price(model_id: str, pricing_table: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    base, _ = split_model_and_effort(model_id)
    for candidate in (model_id.strip().lower(), base):
        if candidate in pricing_table:
            return pricing_table[candidate]
    # Longest prefix match (handles dated snapshots like claude-opus-5-5-20260901)
    for key in sorted(pricing_table.keys(), key=len, reverse=True):
        if base.startswith(key) or model_id.strip().lower().startswith(key):
            return pricing_table[key]
    return None


def compute_turn_cost(
    inp: int,
    cache_read: int,
    out: int,
    price: dict[str, Any] | None,
) -> float:
    if price is None:
        return 0.0
    threshold = price.get("threshold")
    ctx_total = inp + cache_read
    if isinstance(threshold, (int, float)) and threshold > 0 and ctx_total > threshold:
        p_in = float(price.get("over_input", price["input"]))
        p_cr = float(price.get("over_cache_read", price["cache_read"]))
        p_out = float(price.get("over_output", price["output"]))
    else:
        p_in = float(price["input"])
        p_cr = float(price["cache_read"])
        p_out = float(price["output"])
    return (inp * p_in + cache_read * p_cr + out * p_out) / 1_000_000.0


def update_litellm_cache(cache_path: Path = DEFAULT_LITELLM_CACHE) -> int:
    req = urllib.request.Request(
        LITELLM_PRICING_URL,
        headers={"User-Agent": "agy-hud/agy-cost"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()
    parsed = json.loads(raw.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("unexpected LiteLLM JSON root")
    # Keep only relevant providers to keep the local cache small and fast
    filtered = {
        k: v
        for k, v in parsed.items()
        if isinstance(v, dict)
        and any(tok in k.lower() for tok in ("gemini", "claude", "gpt-oss", "openai/gpt-oss"))
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".pricing-", suffix=".tmp", dir=str(cache_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(filtered, f, indent=2)
        os.replace(tmp_name, cache_path)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return len(filtered)


def _parse_transcript_file(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    last_model: str | None = None
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return records
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(o, dict):
            continue
        if o.get("model"):
            last_model = str(o["model"])
        if not any(k in o for k in ("input_tokens", "output_tokens", "cache_read_tokens")):
            continue
        records.append(
            {
                "ts": o.get("created_at") or "",
                "model": str(o.get("model") or last_model or "unknown"),
                "status": str(o.get("status") or ""),
                "in": int(o.get("input_tokens") or 0),
                "cr": int(o.get("cache_read_tokens") or 0),
                "out": int(o.get("output_tokens") or 0),
            }
        )
    return records


def load_transcript_events(
    brain_dir: Path = DEFAULT_BRAIN_DIR,
    *,
    include_errors: bool = False,
    use_cache: bool = True,
    cache_path: Path = DEFAULT_COST_CACHE_PATH,
) -> tuple[list[dict[str, Any]], int]:
    if not brain_dir.exists():
        return [], 0

    cache_data: dict[str, Any] = {"version": CACHE_SCHEMA_VERSION, "files": {}}
    if use_cache and cache_path.exists():
        try:
            loaded = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("version") == CACHE_SCHEMA_VERSION:
                cache_data = loaded
        except (OSError, json.JSONDecodeError):
            pass

    cached_files: dict[str, Any] = cache_data.get("files") or {}
    new_cached_files: dict[str, Any] = {}
    events: list[dict[str, Any]] = []
    conv_ids: set[str] = set()
    dirty = False

    for path in sorted(brain_dir.glob("*/.system_generated/logs/transcript.jsonl")):
        try:
            st = path.stat()
        except OSError:
            continue
        key = str(path)
        entry = cached_files.get(key)
        if (
            use_cache
            and isinstance(entry, dict)
            and entry.get("mtime_ns") == st.st_mtime_ns
            and entry.get("size") == st.st_size
            and isinstance(entry.get("records"), list)
        ):
            recs = entry["records"]
        else:
            recs = _parse_transcript_file(path)
            dirty = True
        new_cached_files[key] = {
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
            "records": recs,
        }
        conv_id = path.parents[2].name
        for r in recs:
            if not include_errors and r.get("status") != "DONE":
                continue
            ev = dict(r)
            ev["conv"] = conv_id
            events.append(ev)
            conv_ids.add(conv_id)

    if use_cache and (dirty or len(new_cached_files) != len(cached_files)):
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".costcache-", suffix=".tmp", dir=str(cache_path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": CACHE_SCHEMA_VERSION, "files": new_cached_files}, f)
            os.replace(tmp_name, cache_path)
        except OSError:
            pass

    return events, len(conv_ids)


def load_plan_periods(
    plans_path: Path = DEFAULT_PLANS_PATH,
    history_path: Path = DEFAULT_PLAN_HISTORY_PATH,
) -> list[dict[str, Any]]:
    # Explicit user plans.json takes precedence
    if plans_path.exists():
        try:
            raw = json.loads(plans_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                out = []
                for item in raw:
                    if isinstance(item, dict) and item.get("from"):
                        out.append(
                            {
                                "tier": str(item.get("tier") or "Plan"),
                                "from": str(item["from"]),
                                "to": str(item["to"]) if item.get("to") else None,
                                "monthly_usd": float(item["monthly_usd"])
                                if isinstance(item.get("monthly_usd"), (int, float))
                                else DEFAULT_PLAN_MONTHLY_USD.get(str(item.get("tier") or "").lower()),
                            }
                        )
                if out:
                    return out
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    # Fallback: auto-recorded plan-history.jsonl (only if >= 1 transition recorded)
    if history_path.exists():
        entries: list[tuple[str, str]] = []
        try:
            for line in history_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                obj = json.loads(line)
                ts = parse_iso_utc(obj.get("timestamp"))
                tier = str(obj.get("plan_tier") or "").strip()
                if ts and tier:
                    day = ts.astimezone().strftime("%Y-%m-%d")
                    if not entries or entries[-1][1] != tier:
                        entries.append((day, tier))
        except (OSError, json.JSONDecodeError):
            entries = []
        if entries:
            periods = []
            for idx, (start_day, tier) in enumerate(entries):
                end_day = None
                if idx + 1 < len(entries):
                    next_d = dt.date.fromisoformat(entries[idx + 1][0]) - dt.timedelta(days=1)
                    end_day = next_d.isoformat()
                periods.append(
                    {
                        "tier": tier,
                        "from": start_day,
                        "to": end_day,
                        "monthly_usd": DEFAULT_PLAN_MONTHLY_USD.get(tier.lower()),
                    }
                )
            return periods

    return []


def compute_window_valuations(
    all_events: list[dict[str, Any]],
    snapshot: dict[str, Any] | None,
    pricing_table: dict[str, dict[str, Any]],
    *,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    if not isinstance(snapshot, dict):
        return []
    quota = snapshot.get("quota")
    if not isinstance(quota, dict):
        return []

    now_utc = now or dt.datetime.now(dt.timezone.utc)
    # Pre-parse UTC timestamps and costs once
    timed: list[tuple[dt.datetime, str, float]] = []
    for ev in all_events:
        ts = parse_iso_utc(ev.get("ts"))
        if ts is None:
            continue
        p = resolve_price(ev["model"], pricing_table)
        cost = compute_turn_cost(ev["in"], ev["cr"], ev["out"], p)
        timed.append((ts, model_family(ev["model"]), cost))

    specs = [
        ("gemini-5h", "Gemini 5h", "gemini", dt.timedelta(hours=5)),
        ("gemini-weekly", "Gemini 7d", "gemini", dt.timedelta(days=7)),
        ("3p-5h", "3P     5h", "3p", dt.timedelta(hours=5)),
        ("3p-weekly", "3P     7d", "3p", dt.timedelta(days=7)),
    ]
    results: list[dict[str, Any]] = []
    for key, label, fam, duration in specs:
        entry = quota.get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("remaining_fraction"), (int, float)):
            continue
        rem = max(0.0, min(1.0, float(entry["remaining_fraction"])))
        used = 1.0 - rem
        reset_dt = parse_iso_utc(entry.get("reset_time"))
        if reset_dt is None:
            results.append(
                {
                    "key": key,
                    "label": label,
                    "family": fam,
                    "remaining_fraction": rem,
                    "used_fraction": used,
                    "window_start": None,
                    "reset_time": None,
                    "spent_usd": 0.0,
                    "implied_full_usd": None,
                    "estimated_remaining_usd": None,
                    "low_sample": False,
                    "idle": True,
                }
            )
            continue

        start_dt = reset_dt - duration
        spent = sum(c for ts, f, c in timed if f == fam and start_dt <= ts <= now_utc)
        implied = (spent / used) if used >= 0.03 else None
        est_rem = (implied * rem) if implied is not None else None
        results.append(
            {
                "key": key,
                "label": label,
                "family": fam,
                "remaining_fraction": rem,
                "used_fraction": used,
                "window_start": start_dt.isoformat(),
                "reset_time": reset_dt.isoformat(),
                "spent_usd": round(spent, 4),
                "implied_full_usd": round(implied, 4) if implied is not None else None,
                "estimated_remaining_usd": round(est_rem, 4) if est_rem is not None else None,
                "low_sample": 0.03 <= used < 0.08,
                "idle": False,
            }
        )
    return results


def aggregate_report(
    events: list[dict[str, Any]],
    pricing_table: dict[str, dict[str, Any]],
    *,
    family_filter: str = "all",
    by_effort: bool = False,
    since_date: str | None = None,
    until_date: str | None = None,
    plan_periods: list[dict[str, Any]] | None = None,
    snapshot: dict[str, Any] | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    filtered: list[dict[str, Any]] = []
    active_convs: set[str] = set()
    active_days: set[str] = set()

    for ev in events:
        fam = model_family(ev["model"])
        if family_filter != "all" and fam != family_filter:
            continue
        ts = parse_iso_utc(ev.get("ts"))
        local_day = ts.astimezone().strftime("%Y-%m-%d") if ts else ""
        if since_date and (not local_day or local_day < since_date):
            continue
        if until_date and (not local_day or local_day > until_date):
            continue
        item = dict(ev)
        item["local_day"] = local_day
        item["family"] = fam
        filtered.append(item)
        if ev.get("conv"):
            active_convs.add(ev["conv"])
        if local_day:
            active_days.add(local_day)

    def empty_bucket() -> dict[str, Any]:
        return {
            "turns": 0,
            "in": 0,
            "cr": 0,
            "out": 0,
            "cost": 0.0,
            "estimated": False,
            "unpriced": False,
        }

    by_family_models: dict[str, dict[tuple[str, str], dict[str, Any]]] = {
        "gemini": defaultdict(empty_bucket),
        "3p": defaultdict(empty_bucket),
    }
    by_family_totals: dict[str, dict[str, Any]] = {
        "gemini": empty_bucket(),
        "3p": empty_bucket(),
    }
    by_day: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"gemini_cost": 0.0, "3p_cost": 0.0, "gemini_turns": 0, "3p_turns": 0}
    )
    unpriced_models: set[str] = set()
    estimated_models: set[str] = set()

    for ev in filtered:
        fam = ev["family"]
        base, effort = split_model_and_effort(ev["model"])
        key = (base, effort) if by_effort else (base, "-")
        price = resolve_price(ev["model"], pricing_table)
        cost = compute_turn_cost(ev["in"], ev["cr"], ev["out"], price)
        is_est = bool(price and price.get("source") == "estimated")
        is_unpriced = price is None
        if is_unpriced:
            unpriced_models.add(ev["model"])
        if is_est:
            estimated_models.add(base)

        for bucket in (by_family_models[fam][key], by_family_totals[fam]):
            bucket["turns"] += 1
            bucket["in"] += ev["in"]
            bucket["cr"] += ev["cr"]
            bucket["out"] += ev["out"]
            bucket["cost"] += cost
            bucket["estimated"] = bucket["estimated"] or is_est
            bucket["unpriced"] = bucket["unpriced"] or is_unpriced

        day = ev["local_day"] or "unknown"
        by_day[day][f"{fam}_cost"] += cost
        by_day[day][f"{fam}_turns"] += 1

    def serialize_rows(d: dict[tuple[str, str], dict[str, Any]]) -> list[dict[str, Any]]:
        rows = []
        for (base, eff), s in sorted(d.items(), key=lambda kv: (-kv[1]["cost"], -kv[1]["turns"])):
            tot_in = s["in"] + s["cr"]
            hit = (s["cr"] / tot_in * 100.0) if tot_in > 0 else 0.0
            rows.append(
                {
                    "model": base,
                    "effort": eff,
                    "turns": s["turns"],
                    "input_tokens": s["in"],
                    "cache_read_tokens": s["cr"],
                    "output_tokens": s["out"],
                    "cache_hit_pct": round(hit, 1),
                    "cost_usd": round(s["cost"], 4),
                    "estimated": s["estimated"],
                    "unpriced": s["unpriced"],
                }
            )
        return rows

    combined = empty_bucket()
    for fam in ("gemini", "3p"):
        t = by_family_totals[fam]
        combined["turns"] += t["turns"]
        combined["in"] += t["in"]
        combined["cr"] += t["cr"]
        combined["out"] += t["out"]
        combined["cost"] += t["cost"]
        combined["estimated"] = combined["estimated"] or t["estimated"]
        combined["unpriced"] = combined["unpriced"] or t["unpriced"]

    # Subscription periods breakdown (from full events, respecting family_filter)
    plan_summaries: list[dict[str, Any]] = []
    for period in (plan_periods or []):
        p_from = period["from"]
        p_to = period.get("to")
        g_cost = p_cost = 0.0
        p_days: set[str] = set()
        for ev in events:
            fam = model_family(ev["model"])
            if family_filter != "all" and fam != family_filter:
                continue
            ts = parse_iso_utc(ev.get("ts"))
            day = ts.astimezone().strftime("%Y-%m-%d") if ts else ""
            if not day or day < p_from:
                continue
            if p_to and day > p_to:
                continue
            p_days.add(day)
            price = resolve_price(ev["model"], pricing_table)
            c = compute_turn_cost(ev["in"], ev["cr"], ev["out"], price)
            if fam == "gemini":
                g_cost += c
            else:
                p_cost += c
        tot_c = g_cost + p_cost
        monthly = period.get("monthly_usd")
        start_d = dt.date.fromisoformat(p_from)
        end_d = dt.date.fromisoformat(p_to) if p_to else (now.astimezone().date() if now else dt.date.today())
        span_days = max(1, (end_d - start_d).days + 1)
        plan_summaries.append(
            {
                "tier": period["tier"],
                "from": p_from,
                "to": p_to or "now",
                "span_days": span_days,
                "active_days": len(p_days),
                "gemini_usd": round(g_cost, 4),
                "3p_usd": round(p_cost, 4),
                "total_usd": round(tot_c, 4),
                "monthly_usd": monthly,
                "roi_vs_monthly": round(tot_c / monthly, 2) if monthly and monthly > 0 else None,
            }
        )

    windows = compute_window_valuations(events, snapshot, pricing_table, now=now)
    if family_filter != "all":
        windows = [w for w in windows if w["family"] == family_filter]

    sorted_days = sorted(active_days)
    span_days = 0
    if sorted_days:
        d0 = dt.date.fromisoformat(sorted_days[0])
        d1 = dt.date.fromisoformat(sorted_days[-1])
        span_days = max(1, (d1 - d0).days + 1)

    return {
        "range": {
            "since": since_date or (sorted_days[0] if sorted_days else None),
            "until": until_date or (sorted_days[-1] if sorted_days else None),
            "span_days": span_days,
            "active_days": len(active_days),
            "sessions": len(active_convs),
        },
        "family_filter": family_filter,
        "by_effort": by_effort,
        "gemini": {
            "models": serialize_rows(by_family_models["gemini"]),
            "totals": _serialize_totals(by_family_totals["gemini"]),
        },
        "3p": {
            "models": serialize_rows(by_family_models["3p"]),
            "totals": _serialize_totals(by_family_totals["3p"]),
        },
        "combined": _serialize_totals(combined),
        "daily": [
            {
                "date": d,
                "gemini_usd": round(v["gemini_cost"], 4),
                "3p_usd": round(v["3p_cost"], 4),
                "total_usd": round(v["gemini_cost"] + v["3p_cost"], 4),
                "gemini_turns": v["gemini_turns"],
                "3p_turns": v["3p_turns"],
            }
            for d, v in sorted(by_day.items())
        ],
        "windows": windows,
        "plans": plan_summaries,
        "estimated_models": sorted(estimated_models),
        "unpriced_models": sorted(unpriced_models),
    }


def _serialize_totals(s: dict[str, Any]) -> dict[str, Any]:
    tot_in = s["in"] + s["cr"]
    hit = (s["cr"] / tot_in * 100.0) if tot_in > 0 else 0.0
    return {
        "turns": s["turns"],
        "input_tokens": s["in"],
        "cache_read_tokens": s["cr"],
        "output_tokens": s["out"],
        "cache_hit_pct": round(hit, 1),
        "cost_usd": round(s["cost"], 4),
    }


def _render_model_table(
    title: str,
    accent: str,
    rows: list[dict[str, Any]],
    totals: dict[str, Any],
    *,
    by_effort: bool,
    msg: dict[str, str],
    name_w: int,
) -> list[str]:
    if not rows:
        return []
    eff_w = 13 if by_effort else 0

    lines = [f"{accent}{BOLD}{title}{RESET}"]
    if by_effort:
        header = (
            f"  {C_MUTED}{pad_right(msg['col_model'], name_w)}  {pad_right(msg['col_effort'], eff_w)}  "
            f"{pad_left(msg['col_turns'], 6)}  {pad_left(msg['col_in'], 11)}  {pad_left(msg['col_cache'], 10)}  "
            f"{pad_left(msg['col_out'], 8)}  {pad_left(msg['col_hit'], 6)}  {pad_left(msg['col_cost'], 10)}{RESET}"
        )
    else:
        header = (
            f"  {C_MUTED}{pad_right(msg['col_model'], name_w)}  "
            f"{pad_left(msg['col_turns'], 6)}  {pad_left(msg['col_in'], 11)}  {pad_left(msg['col_cache'], 10)}  "
            f"{pad_left(msg['col_out'], 8)}  {pad_left(msg['col_hit'], 6)}  {pad_left(msg['col_cost'], 10)}{RESET}"
        )
    rule_w = display_width(header) - 2
    lines.append(header)
    lines.append(f"  {C_TRACK}{'─' * max(60, rule_w)}{RESET}")

    for r in rows:
        suffix = ""
        if r["unpriced"]:
            suffix = " ?"
        elif r["estimated"]:
            suffix = " ~"
        name_txt = f"{r['model']}{suffix}"
        hit_s = f"{r['cache_hit_pct']:4.0f}%"
        cost_s = fmt_usd(r["cost_usd"])
        if by_effort:
            lines.append(
                f"  {C_VALUE}{pad_right(name_txt, name_w)}{RESET}  {C_MUTED}{pad_right(r['effort'], eff_w)}{RESET}  "
                f"{C_VALUE}{r['turns']:>6,d}  {fmt_tokens(r['input_tokens']):>11}  "
                f"{fmt_tokens(r['cache_read_tokens']):>10}  {fmt_tokens(r['output_tokens']):>8}  "
                f"{C_OK if r['cache_hit_pct'] >= 70 else C_MUTED}{hit_s:>6}{RESET}  "
                f"{accent}{cost_s:>10}{RESET}"
            )
        else:
            lines.append(
                f"  {C_VALUE}{pad_right(name_txt, name_w)}{RESET}  "
                f"{C_VALUE}{r['turns']:>6,d}  {fmt_tokens(r['input_tokens']):>11}  "
                f"{fmt_tokens(r['cache_read_tokens']):>10}  {fmt_tokens(r['output_tokens']):>8}  "
                f"{C_OK if r['cache_hit_pct'] >= 70 else C_MUTED}{hit_s:>6}{RESET}  "
                f"{accent}{cost_s:>10}{RESET}"
            )

    lines.append(f"  {C_TRACK}{'─' * max(60, rule_w)}{RESET}")
    sub_label = msg["subtotal"]
    hit_s = f"{totals['cache_hit_pct']:4.0f}%"
    if by_effort:
        lines.append(
            f"  {C_MUTED}{pad_right(sub_label, name_w)}  {'':<{eff_w}}{RESET}  "
            f"{C_VALUE}{totals['turns']:>6,d}  {fmt_tokens(totals['input_tokens']):>11}  "
            f"{fmt_tokens(totals['cache_read_tokens']):>10}  {fmt_tokens(totals['output_tokens']):>8}  "
            f"{C_VALUE}{hit_s:>6}  {accent}{BOLD}{fmt_usd(totals['cost_usd']):>10}{RESET}"
        )
    else:
        lines.append(
            f"  {C_MUTED}{pad_right(sub_label, name_w)}{RESET}  "
            f"{C_VALUE}{totals['turns']:>6,d}  {fmt_tokens(totals['input_tokens']):>11}  "
            f"{fmt_tokens(totals['cache_read_tokens']):>10}  {fmt_tokens(totals['output_tokens']):>8}  "
            f"{C_VALUE}{hit_s:>6}  {accent}{BOLD}{fmt_usd(totals['cost_usd']):>10}{RESET}"
        )
    return lines


def render_windows_section(windows: list[dict[str, Any]], *, lang: str) -> list[str]:
    msg = MESSAGES[lang]
    lines = [f"{C_HEADER}{BOLD}{msg['sec_windows']}{RESET}"]
    if not windows:
        lines.append(f"  {C_MUTED}{msg['no_snapshot']}{RESET}")
        return lines

    header = (
        f"  {C_MUTED}{pad_right(msg['col_window'], 11)}  {pad_left(msg['col_used'], 6)}  "
        f"{pad_left(msg['col_spent'], 12)}  {pad_left(msg['col_implied'], 13)}  {pad_left(msg['col_rem_val'], 11)}{RESET}"
    )
    lines.append(header)
    lines.append(f"  {C_TRACK}{'─' * (display_width(header) - 2)}{RESET}")
    any_low = False
    for w in windows:
        accent = C_GEM if w["family"] == "gemini" else C_3P
        used_pct = f"{w['used_fraction'] * 100:5.1f}%"
        if w["idle"]:
            lines.append(
                f"  {C_MUTED}{pad_right(w['label'], 11)}{RESET}  {C_MUTED}{used_pct:>6}  "
                f"{C_MUTED}{'--':>12}  {pad_left(msg['window_idle'], 13)}  {'--':>11}{RESET}"
            )
            continue
        spent_s = fmt_usd(w["spent_usd"])
        if w["implied_full_usd"] is None:
            implied_s = msg["window_low"]
            rem_s = "--"
            lines.append(
                f"  {C_VALUE}{pad_right(w['label'], 11)}{RESET}  {accent}{used_pct:>6}{RESET}  "
                f"{C_VALUE}{spent_s:>12}{RESET}  {C_MUTED}{pad_left(implied_s, 13)}  {rem_s:>11}{RESET}"
            )
        else:
            star = "*" if w["low_sample"] else ""
            if w["low_sample"]:
                any_low = True
            implied_s = f"~{fmt_usd(w['implied_full_usd'])}{star}"
            rem_s = f"~{fmt_usd(w['estimated_remaining_usd'])}"
            lines.append(
                f"  {C_VALUE}{pad_right(w['label'], 11)}{RESET}  {accent}{used_pct:>6}{RESET}  "
                f"{C_VALUE}{spent_s:>12}{RESET}  {accent}{BOLD}{implied_s:>13}{RESET}  "
                f"{C_OK}{rem_s:>11}{RESET}"
            )
    lines.append(f"  {C_MUTED}{msg['note_window_caveat']}{RESET}")
    if any_low:
        lines.append(f"  {C_WARN}{msg['note_low_sample']}{RESET}")
    return lines


def render_report(
    report: dict[str, Any],
    *,
    lang: str = "en",
    show_daily: bool = False,
    windows_only: bool = False,
    plan_monthly_usd: float | None = None,
) -> str:
    msg = MESSAGES[lang]
    if windows_only:
        return "\n".join(render_windows_section(report["windows"], lang=lang))

    rng = report["range"]
    if rng["since"] and rng["until"]:
        range_txt = f"{rng['since']} .. {rng['until']} ({rng['span_days']}d)"
    else:
        range_txt = msg["range_all"]

    comb = report["combined"]
    lines = [
        f"{C_HEADER}{BOLD}[{msg['header_title']}]{RESET}  "
        f"{C_MUTED}{range_txt} · {rng['sessions']} {msg['convs_unit']} · {comb['turns']:,d} {msg['steps_unit']}{RESET}",
        f"{C_TRACK}{'═' * 86}{RESET}",
    ]

    if comb["turns"] == 0:
        lines.append(f"  {C_MUTED}{msg['empty_data']}{RESET}")
        if report["windows"]:
            lines.append("")
            lines.extend(render_windows_section(report["windows"], lang=lang))
        return "\n".join(lines)

    gem_rows = report["gemini"]["models"]
    tp_rows = report["3p"]["models"]
    all_rows = gem_rows + tp_rows
    shared_name_w = max(
        26,
        max(
            (len(r["model"]) + (2 if r["estimated"] or r["unpriced"] else 0) for r in all_rows),
            default=26,
        ),
    )

    if gem_rows:
        lines.extend(
            _render_model_table(
                msg["sec_gemini"],
                C_GEM,
                gem_rows,
                report["gemini"]["totals"],
                by_effort=report["by_effort"],
                msg=msg,
                name_w=shared_name_w,
            )
        )
        lines.append("")

    if tp_rows:
        lines.extend(
            _render_model_table(
                msg["sec_3p"],
                C_3P,
                tp_rows,
                report["3p"]["totals"],
                by_effort=report["by_effort"],
                msg=msg,
                name_w=shared_name_w,
            )
        )
        lines.append("")

    # Combined Summary bar
    g_cost = report["gemini"]["totals"]["cost_usd"]
    p_cost = report["3p"]["totals"]["cost_usd"]
    t_cost = comb["cost_usd"]
    lines.append(f"{C_OK}{BOLD}{msg['sec_combined']}{RESET}")
    lines.append(
        f"  {C_GEM}Gemini {fmt_usd(g_cost)}{RESET}  {C_TRACK}+{RESET}  "
        f"{C_3P}3P {fmt_usd(p_cost)}{RESET}  {C_TRACK}={RESET}  "
        f"{C_OK}{BOLD}{fmt_usd(t_cost)}{RESET}  "
        f"{C_MUTED}(in {fmt_tokens(comb['input_tokens'])} · cache {fmt_tokens(comb['cache_read_tokens'])} "
        f"[{comb['cache_hit_pct']:.0f}%] · out {fmt_tokens(comb['output_tokens'])}){RESET}"
    )

    if plan_monthly_usd and plan_monthly_usd > 0:
        days = max(1, rng["span_days"] or 1)
        roi = t_cost / plan_monthly_usd
        runrate = t_cost / days * 30.0
        lines.append(
            f"  {C_WARN}{msg['plan_roi_line'].format(price=plan_monthly_usd, cost=t_cost, days=days, roi=roi, runrate=runrate)}{RESET}"
        )

    # Plan periods (Pro -> Ultra, etc.)
    if report["plans"]:
        lines.append("")
        lines.append(f"{C_HEADER}{BOLD}{msg['sec_plans']}{RESET}")
        for p in report["plans"]:
            roi_txt = f" ({p['roi_vs_monthly']:.2f}x of ${p['monthly_usd']:.2f}/mo)" if p["roi_vs_monthly"] is not None else ""
            lines.append(
                f"  {C_VALUE}{p['tier']:<18}{RESET} {C_MUTED}{p['from']}..{p['to']:<10} ({p['span_days']}d){RESET}  "
                f"{C_GEM}Gemini {fmt_usd(p['gemini_usd']):>8}{RESET}  {C_3P}3P {fmt_usd(p['3p_usd']):>7}{RESET}  "
                f"{C_OK}{BOLD}{fmt_usd(p['total_usd']):>9}{RESET}{C_WARN}{roi_txt}{RESET}"
            )

    # Daily breakdown
    if show_daily and report["daily"]:
        lines.append("")
        lines.append(f"{C_HEADER}{BOLD}{msg['sec_daily']}{RESET}")
        d_header = (
            f"  {C_MUTED}{pad_right(msg['col_date'], 12)}  {'Gemini':>10}  {'3P':>10}  "
            f"{pad_left(msg['col_total'], 10)}  {pad_left(msg['col_turns'], 8)}{RESET}"
        )
        lines.append(d_header)
        lines.append(f"  {C_TRACK}{'─' * (display_width(d_header) - 2)}{RESET}")
        for d in report["daily"]:
            turns = d["gemini_turns"] + d["3p_turns"]
            lines.append(
                f"  {C_VALUE}{d['date']:<12}{RESET}  {C_GEM}{fmt_usd(d['gemini_usd']):>10}{RESET}  "
                f"{C_3P}{fmt_usd(d['3p_usd']):>10}{RESET}  {C_OK}{fmt_usd(d['total_usd']):>10}{RESET}  "
                f"{C_MUTED}{turns:>8,d}{RESET}"
            )

    # Current quota window valuation
    if report["windows"]:
        lines.append("")
        lines.extend(render_windows_section(report["windows"], lang=lang))

    # Footnotes
    notes: list[str] = []
    if report["estimated_models"]:
        notes.append(f"  {C_MUTED}{msg['note_est']}{RESET}")
    if report["unpriced_models"]:
        notes.append(f"  {C_WARN}{msg['note_unpriced']}{', '.join(report['unpriced_models'])}{RESET}")
    if notes:
        lines.append("")
        lines.extend(notes)

    return "\n".join(lines)


def build_demo_data() -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    now = dt.datetime.now(dt.timezone.utc)

    def iso_ago(hours: float) -> str:
        return (now - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def iso_ahead(hours: float) -> str:
        return (now + dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")

    events = [
        {"ts": iso_ago(1.2), "model": "gemini-4-neon-high", "status": "DONE", "in": 6_400_000, "cr": 124_000_000, "out": 820_000, "conv": "demo-1"},
        {"ts": iso_ago(2.5), "model": "gemini-4-neon-medium", "status": "DONE", "in": 1_800_000, "cr": 28_000_000, "out": 190_000, "conv": "demo-1"},
        {"ts": iso_ago(18.0), "model": "gemini-4-carbon-high", "status": "DONE", "in": 710_000, "cr": 8_600_000, "out": 98_000, "conv": "demo-2"},
        {"ts": iso_ago(20.0), "model": "gemini-4-hydrogen-high", "status": "DONE", "in": 1_450_000, "cr": 15_200_000, "out": 180_000, "conv": "demo-2"},
        {"ts": iso_ago(1.8), "model": "claude-opus-5-5-high", "status": "DONE", "in": 1_900_000, "cr": 41_500_000, "out": 310_000, "conv": "demo-3"},
        {"ts": iso_ago(30.0), "model": "claude-sonnet-5-5-medium", "status": "DONE", "in": 900_000, "cr": 12_000_000, "out": 140_000, "conv": "demo-3"},
        {"ts": iso_ago(72.0), "model": "gemini-4-neon-high", "status": "DONE", "in": 9_500_000, "cr": 180_000_000, "out": 1_250_000, "conv": "demo-4"},
    ]
    snapshot = {
        "plan_tier": "Google AI Ultra",
        "quota": {
            "gemini-5h": {"remaining_fraction": 0.86, "reset_time": iso_ahead(2.2)},
            "gemini-weekly": {"remaining_fraction": 0.89, "reset_time": iso_ahead(140.0)},
            "3p-5h": {"remaining_fraction": 0.10, "reset_time": iso_ahead(1.5)},
            "3p-weekly": {"remaining_fraction": 0.48, "reset_time": iso_ahead(132.0)},
        },
    }
    today = now.astimezone().date()
    plans = [
        {"tier": "Google AI Pro", "from": (today - dt.timedelta(days=5)).isoformat(), "to": (today - dt.timedelta(days=2)).isoformat(), "monthly_usd": 19.99},
        {"tier": "Google AI Ultra", "from": (today - dt.timedelta(days=1)).isoformat(), "to": None, "monthly_usd": 199.99},
    ]
    return events, snapshot, plans


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    help_lang = detect_lang()
    msg = MESSAGES[help_lang]

    parser = argparse.ArgumentParser(prog="agy-cost", description=msg["cli_desc"])
    parser.add_argument("--family", choices=("all", "gemini", "3p"), default="all", help=msg["arg_family"])
    parser.add_argument("--by-effort", action="store_true", help=msg["arg_by_effort"])
    parser.add_argument("--daily", action="store_true", help=msg["arg_daily"])
    parser.add_argument("--windows", action="store_true", help=msg["arg_windows"])
    parser.add_argument("--since", metavar="YYYY-MM-DD", default=None, help=msg["arg_since"])
    parser.add_argument("--until", metavar="YYYY-MM-DD", default=None, help=msg["arg_until"])
    parser.add_argument("--days", type=int, metavar="N", default=None, help=msg["arg_days"])
    parser.add_argument("--today", action="store_true", help=msg["arg_today"])
    parser.add_argument("--plan", type=float, metavar="USD", default=None, help=msg["arg_plan"])
    parser.add_argument("--plans-file", metavar="PATH", default=None, help=msg["arg_plans_file"])
    parser.add_argument("--pricing-file", metavar="PATH", default=None, help=msg["arg_pricing_file"])
    parser.add_argument("--update-pricing", action="store_true", help=msg["arg_update_pricing"])
    parser.add_argument("--brain-dir", metavar="PATH", default=None, help=msg["arg_brain_dir"])
    parser.add_argument("--snapshot", metavar="PATH", default=None, help=msg["arg_snapshot"])
    parser.add_argument("--include-errors", action="store_true", help=msg["arg_include_errors"])
    parser.add_argument("--no-cache", action="store_true", help=msg["arg_no_cache"])
    parser.add_argument("--json", action="store_true", help=msg["arg_json"])
    parser.add_argument("--lang", choices=("en", "zh"), default=None, help=msg["arg_lang"])
    parser.add_argument("--demo", action="store_true", help=msg["arg_demo"])
    args = parser.parse_args(argv)

    lang = detect_lang(args.lang)
    lmsg = MESSAGES[lang]

    if args.update_pricing:
        try:
            count = update_litellm_cache(DEFAULT_LITELLM_CACHE)
            print(lmsg["pricing_updated"].format(count=count, path=DEFAULT_LITELLM_CACHE))
            return 0
        except (OSError, urllib.error.URLError, ValueError, json.JSONDecodeError) as exc:
            sys.stderr.write(lmsg["pricing_update_err"].format(err=exc) + "\n")
            return 1

    pricing_path = Path(args.pricing_file).expanduser() if args.pricing_file else DEFAULT_PRICING_PATH
    pricing_table = load_pricing_table(pricing_path, DEFAULT_LITELLM_CACHE)

    since_date = args.since
    until_date = args.until
    today_local = dt.date.today()
    if args.today:
        since_date = today_local.isoformat()
        until_date = today_local.isoformat()
    elif args.days is not None and args.days > 0:
        since_date = (today_local - dt.timedelta(days=args.days - 1)).isoformat()

    if args.demo:
        events, snapshot, plan_periods = build_demo_data()
    else:
        brain_dir = Path(args.brain_dir).expanduser() if args.brain_dir else DEFAULT_BRAIN_DIR
        events, _ = load_transcript_events(
            brain_dir,
            include_errors=args.include_errors,
            use_cache=not args.no_cache,
        )
        snap_path = Path(args.snapshot).expanduser() if args.snapshot else DEFAULT_SNAPSHOT_PATH
        snapshot = None
        if snap_path.exists():
            try:
                snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                snapshot = None
        plans_path = Path(args.plans_file).expanduser() if args.plans_file else DEFAULT_PLANS_PATH
        plan_periods = load_plan_periods(plans_path, DEFAULT_PLAN_HISTORY_PATH)

    report = aggregate_report(
        events,
        pricing_table,
        family_filter=args.family,
        by_effort=args.by_effort,
        since_date=since_date,
        until_date=until_date,
        plan_periods=plan_periods,
        snapshot=snapshot,
    )

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    print(
        render_report(
            report,
            lang=lang,
            show_daily=args.daily,
            windows_only=args.windows,
            plan_monthly_usd=args.plan,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
