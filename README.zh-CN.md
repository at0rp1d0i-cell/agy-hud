<div align="center">

# agy-hud

**为 Antigravity CLI (`agy`) 打造的零依赖底部 HUD 状态栏、额度卡片（`agy-quota`），以及 API 等效价值与窗口估值反推工具（`agy-cost`）。**

[![CI](https://github.com/at0rp1d0i-cell/agy-hud/actions/workflows/ci.yml/badge.svg)](https://github.com/at0rp1d0i-cell/agy-hud/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-8ec07c.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-7aa2f7.svg)](https://www.python.org/)
[![零依赖](https://img.shields.io/badge/依赖-0%20(仅标准库)-e08a58.svg)](#)
[![Built with agy](https://img.shields.io/badge/由%20agy%20全程生成-Antigravity%20CLI-83a598.svg)](#)

[English](README.md) · **简体中文**

</div>

<p align="center">
  <img src="assets/preview-zh.svg" alt="agy-hud 底部 3 行状态栏与 agy-quota 卡片预览" width="840"/>
</p>

## 为什么用 agy-hud？

- **上下文、缓存命中率与双窗口额度一眼看完**：在 `agy` 底部展示 3 行列对齐的 Gruvbox TrueColor HUD——第 1 行 Context + Cache 命中率 + 会话累计 Token，第 2 行 Gemini 5h/7d，第 3 行 3P 5h/7d。
- **算清订阅到底值多少钱（`agy-cost`）**：带 `mtime` 缓存扫描本机 `agy` 日志，按官网 API 价格分开统计 Gemini / 3P 并给出合并汇总，还能**结合当前余额反推本 5h / 7d 窗口满额值多少钱**。
- **零依赖、默认完全离线**：纯 Python 3 标准库实现，自动中英文切换，无损合并 `settings.json`。

---

## 快速开始

### 一键安装

**macOS / Linux：**

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash
```

**Windows（PowerShell）：**

```powershell
irm https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.ps1 | iex
```

自动安装 `statusline.py` 与 `agy_cost.py` 到 `~/.gemini/antigravity-cli/`，无损写入 `settings.json`（首次自动备份为 `settings.json.bak.agy-hud`），并在 `~/.local/bin/` 下创建 `agy-quota` 与 `agy-cost` 命令入口。

无需先启动 `agy`，可立刻预览效果：

```bash
agy-quota --demo
agy-cost --demo
```

<details>
<summary><strong>方式二：直接让 <code>agy</code> 帮你装</strong></summary>

把下面这句话发给 `agy`：

> 请帮我安装 https://github.com/at0rp1d0i-cell/agy-hud：运行其中的 `install.sh`（或下载 `statusline.py` 与 `agy_cost.py` 到 `~/.gemini/antigravity-cli/`，在 `~/.gemini/antigravity-cli/settings.json` 中启用 `statusLine`，并创建 `~/.local/bin/agy-quota` 与 `~/.local/bin/agy-cost` 软链接）。

</details>

<details>
<summary><strong>方式三：手动安装</strong></summary>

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

在 `~/.gemini/antigravity-cli/settings.json` 中加入 `statusLine`（将 `/path/to/home` 替换为你的实际 `$HOME`）：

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

## 底部 HUD 与额度卡片（`agy-quota`）

安装后启动 `agy` 即可在底部看到 3 行 HUD；每次刷新都会原子写入 `~/.gemini/antigravity-cli/statusline-latest.json`，随时在任意终端标签页查看：

```bash
agy-quota               # 详细汇总卡片（自动识别中/英文）
agy-quota --watch       # 每 2 秒刷新（也可用 --watch 5）
agy-quota --hud         # 输出与 agy 底部相同的 3 行紧凑 HUD
agy-quota --json        # 输出原始 JSON 快照
agy-quota --lang zh     # 强制指定语言：zh | en
```

---

## API 等效价值与当前窗口反推（`agy-cost`）

<p align="center">
  <img src="assets/cost-preview-zh.svg" alt="agy-cost API 等效价值与当前额度窗口反推预览" width="880"/>
</p>

`agy-cost` 扫描本机日志（`~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`），**Gemini 与 3P 分表统计 + 合并汇总**，默认按基础模型聚合，并结合 `statusline-latest.json` 反推当前 5h/7d 额度窗口的满额估值与预计余额。

```bash
agy-cost                                # 完整报表：Gemini + 3P + 合并汇总 + 当前窗口反推
agy-cost --by-effort                    # 按思考深度展开各模型（low / medium / high / xhigh）
agy-cost --family gemini                # 只看 Gemini（或 --family 3p 只看 3P）
agy-cost --daily                        # 附带按日明细表（Gemini / 3P / 合计）
agy-cost --windows                      # 仅看当前 5h/7d 窗口估值反推
agy-cost --since 2026-12-01 --plan 199.99  # 对比指定区间与月费（如 $199.99/月）的回本倍数
agy-cost --today                        # 只看今天（或 --days 7 看近 7 天）
agy-cost --update-pricing               # 可选：同步 LiteLLM 最新价格表到本地缓存
agy-cost --json                         # 输出机器可读 JSON
```

<details>
<summary><strong>跨订阅升级统计（如 Pro → Ultra）</strong></summary>

历史 `transcript.jsonl` 不含 `plan_tier`。要分段统计不同订阅期的回本情况，可创建 `~/.gemini/antigravity-cli/plans.json`（模板见 [examples/plans.example.json](examples/plans.example.json)）：

```json
[
  { "tier": "Google AI Pro",   "from": "2026-11-19", "to": "2026-11-30", "monthly_usd": 19.99 },
  { "tier": "Google AI Ultra", "from": "2026-12-01", "to": null,         "monthly_usd": 199.99 }
]
```

装上新版 `statusline.py` 后，仅当 `plan_tier` 发生变化时会自动追加一行到 `~/.gemini/antigravity-cli/plan-history.jsonl`（平时零写入）；未手写 `plans.json` 时 `agy-cost` 会自动读取它来切段。

</details>

<details>
<summary><strong>内置官网 API 价目表与自定义覆盖</strong></summary>

借鉴 `ccusage` 的三层价格解析：
1. `~/.gemini/antigravity-cli/pricing.json` — 用户自定义覆盖（模板见 [examples/pricing.example.json](examples/pricing.example.json)）
2. 下方内置已核对官网离线价目表（默认完全离线、零外网请求）
3. 可选本地 LiteLLM 缓存（`agy-cost --update-pricing`）

内置参考价（USD / 每百万 tokens，2026-12-02 核对）：

| 家族 | 模型 | 新输入 | 缓存读取 | 输出（含 thinking） | 长上下文阶梯 |
| --- | --- | ---: | ---: | ---: | --- |
| Gemini | `gemini-4-carbon` / `argon` | `$4.00` | `$0.20` (5%) | `$20.00` | 统一费率 |
| Gemini | `gemini-4-neon` | `$3.00` | `$0.15` (5%) | `$15.00` | 统一费率 |
| Gemini | `gemini-4-hydrogen` | `$1.50` | `$0.075` (5%) | `$7.50` | 统一费率 |
| Gemini | `gemini-3.8-flash` | `$0.75` | `$0.075` (10%) | `$3.75` | 统一费率（促销价） |
| Gemini | `gemini-3.5-flash-lite` | `$0.30` | `$0.03` (10%) | `$2.50` | 统一费率 |
| Gemini | `gemini-3.1-pro` / `3-pro` | `$2.00` | `$0.20` | `$12.00` | `>200k`: `$4 / $0.40 / $18` |
| 3P | `claude-opus-5-5` | `$4.00` | `$0.20` (5%) | `$20.00` | 1M 统一费率 |
| 3P | `claude-sonnet-5-5` | `$2.00` | `$0.10` (5%) | `$10.00` | 1M 统一费率 |
| 3P | `claude-haiku-5-5` | `$0.10` | `$0.01` | `$0.50` | `>100k`: `$0.50 / $0.05 / $2.50` |
| 3P | `gpt-oss-120b`（Vertex AI MaaS） | `$0.09` | `$0.009` | `$0.36` | 统一费率 |
| 3P | `gpt-oss-20b`（Vertex AI MaaS） | `$0.07` | `$0.007` | `$0.25` | 统一费率 |

</details>

<details>
<summary><strong>配色阈值与终端兼容性</strong></summary>

| 行 | 正常 | 预警 | 告警 |
| --- | --- | --- | --- |
| **Context**（已用 %） | `< 70%` 鼠尾草绿 | `70%–85%` 琥珀黄 | `≥ 85%` 珊瑚红 |
| **Gemini**（已用 %） | `< 75%` 钴蓝 | `75%–90%` 琥珀黄 | `≥ 90%` 珊瑚红 |
| **3P**（已用 %） | `< 75%` 陶土橙 | `75%–90%` 柔和洋红 | `≥ 90%` 珊瑚红 |
| **Cache**（命中 %） | `≥ 70%` 鼠尾草绿 | `30%–70%` 琥珀黄 | `< 30%` 柔灰 |

使用 24-bit TrueColor ANSI 转义序列，推荐 Ghostty、iTerm2、WezTerm、Kitty、Alacritty、Warp、VS Code 或 Windows Terminal；macOS 自带 `Terminal.app` 不支持 TrueColor，颜色会降级。

</details>

---

## 已知限制与社区共建

我们对所有估算或未完全确认的模型显式标记 `~`，不冒充精确账单：

1. **`gemini-flash-worker-agy`（征集社区线索）**：出现在 Orchestrator 会话内部的快速执行 worker 中，但底层究竟对应 Hydrogen 还是 Flash 尚无官方说明。当前暂按 `gemini-4-hydrogen` 估算并标 `~`。**[有确切线索？点此提交定价 / 模型映射 Issue →](https://github.com/at0rp1d0i-cell/agy-hud/issues/new?template=pricing-clue.yml)**
2. **Orchestrator 中途切模型**：`gemini-pro-orchestrator-{neon,carbon,argon}` 运行中可能动态切换模型，日志不拆分子调用归属，统一按其主模型计费并标 `~`。
3. **Claude 写缓存（Cache Write）溢价**：`transcript.jsonl` 未将 Anthropic 的 `cache_creation`（5 分钟 TTL 1.25× / 1 小时 TTL 2×）从 `input_tokens` 中拆出，按 1× 计价使得 3P Claude 费用偏**保守下界**（Gemini 4 隐式缓存无写缓存溢价）。
4. **Vertex AI 全局与区域端点**：3P Claude 默认按 Global / Anthropic 官方标准价算；若实际路由至指定 Regional 端点可能存在约 +10% 区域溢价。
5. **当前窗口反推估值范围**：`反推满窗 = 本窗本机消耗 / 已用比例` 仅统计当前机器上的 `agy` CLI 日志。若同一账号在同一 5h/7d 窗口内还在 Antigravity IDE、桌面端或其他机器使用过，反推结果偏**保守下界**。已用 `< 3%` 时显示 `--`（`3%–8%` 标 `*` 提示样本偏小）。
6. **跨订阅历史记录**：历史日志不含 `plan_tier`，请用 `plans.json` 或 `--since/--until` 分段。

---

## 常见问题（FAQ）

- **会上传任何本地数据或对话内容吗？**
  不会。`statusline.py` 与 `agy_cost.py` 默认 100% 本地离线运行，唯一可选外网请求是手动执行 `agy-cost --update-pricing` 拉取 LiteLLM 公开价格表。
- **`agy-cost` 会拖慢 `agy` 底部状态栏吗？**
  不会。`statusline.py` 从不扫描 `brain/` 目录，只解析 `agy` 通过 stdin 传来的单条状态 JSON。
- **为什么窗口刚用了一点点时，反推满窗波动较大？**
  已用比例很小时，百分比舍入误差会被除法放大；一般消耗超过 10% 后估值就会迅速趋稳。

---

## 卸载

**macOS / Linux：**

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash -s -- --uninstall
```

**Windows（PowerShell）：**

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.ps1))) -Uninstall
```

或在本地仓库目录运行：`./install.sh --uninstall` / `.\install.ps1 -Uninstall`。

## 参与贡献与开源协议

本项目代码、文档、预览图与 CI 均完全由 **Antigravity CLI (`agy`)** 生成，献给同样使用 `agy` 的开发者。

欢迎补充新模型价格、已知限制线索或改进建议——详见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [CHANGELOG.md](CHANGELOG.md)。

本项目基于 [MIT License](LICENSE) 开源。

> *免责声明：`agy-hud` 为非官方社区开源工具，与 Google、Anthropic 或 OpenAI 无隶属、背书或赞助关系。所有 API 等效费用与窗口反推估值均基于本机日志估算，仅供个人参考。*
