# agy-hud

[English](README.md) | **简体中文**

为 **Antigravity CLI (`agy`)** 打造的零依赖 3 行底部状态栏（`statusLine`）、独立额度卡片（`agy-quota`），以及按官网 API 价格反推订阅价值与当前窗口估值的统计工具（`agy-cost`）。

![agy-hud 终端预览](assets/preview-zh.svg)

## 特性

- **`agy` 底部 3 行列对齐 HUD**：
  - **第 1 行（`Context`）**：当前上下文窗口占用条、百分比与 token 数、缓存命中率，以及本会话累计 `in / out` tokens。
  - **第 2 行（`Gemini`）**：5 小时与 7 天剩余额度条及重置倒计时。
  - **第 3 行（`3P`）**：5 小时与 7 天第三方模型剩余额度条及重置倒计时。
- **独立额度卡片（`agy-quota`）**：读取 `agy` 每次刷新时原子写入 `~/.gemini/antigravity-cli/statusline-latest.json` 的快照，随时在其他终端查看详细卡片，支持 `--watch`、`--hud`、`--json`。
- **API 等效价值与当前窗口反推估值（`agy-cost`）**：
  - 直接扫描本机 `agy` 对话日志（`~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl`）并带文件 `mtime` 缓存，绝不拖慢底部 HUD。
  - **Gemini 与 3P 模型分开统计，同时给出合并汇总**（支持 `--family all|gemini|3p`）。
  - 默认按**基础模型**聚合（如 `gemini-4-neon`、`gemini-4-hydrogen`），加 `--by-effort` 可按思考深度（`low` / `medium` / `high` / `xhigh`）展开对比影响。
  - **反推当前额度窗口值多少钱**：结合 `statusline-latest.json` 中的剩余比例与重置时间，统计 `[reset_time - 5h/7d, now]` 内的本机消耗，反推当前 5h / 7d 窗口满额价值与预计余额。
  - **跨订阅周期统计（如 Pro → Ultra）**：支持 `--since/--until`、`~/.gemini/antigravity-cli/plans.json` 分段统计；同时 `statusline.py` 会在 `plan_tier` 变化时自动记录到 `plan-history.jsonl`。
- **暖暗语义配色**：适配深色终端的 Gruvbox 风格 24-bit TrueColor，采用细进度条（`━` / `─`）。
- **中英文自动切换**：自动识别系统 `LANG` / `LC_ALL`，也支持通过 `--lang zh|en` 或环境变量 `AGY_HUD_LANG` 指定。
- **零依赖**：纯 Python 3 标准库实现。

## 快速安装

### 方式一：一键脚本安装（macOS / Linux）

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash
```

脚本会自动完成：
1. 安装 `statusline.py` 和 `agy_cost.py` 到 `~/.gemini/antigravity-cli/`。
2. 无损合并 `statusLine` 到 `~/.gemini/antigravity-cli/settings.json`（首次修改前自动备份到 `settings.json.bak.agy-hud`，不覆盖已有配置）。
3. 创建 `~/.local/bin/agy-quota` 和 `~/.local/bin/agy-cost` 软链接。

### 方式二：直接让 `agy` 帮你装

把下面这句话发给 `agy`：

> 请帮我安装 https://github.com/at0rp1d0i-cell/agy-hud：运行其中的 `install.sh`（或下载 `statusline.py` 与 `agy_cost.py` 到 `~/.gemini/antigravity-cli/`，在 `~/.gemini/antigravity-cli/settings.json` 中启用 `statusLine`，并创建 `~/.local/bin/agy-quota` 与 `~/.local/bin/agy-cost` 软链接）。

### 方式三：手动安装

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

然后在 `~/.gemini/antigravity-cli/settings.json` 中添加 `statusLine`（把 `/path/to/home` 替换为你的实际 `$HOME`）：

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

## 使用方法

### 底部 HUD 与额度卡片（`agy-quota`）

```bash
agy-quota               # 详细汇总卡片（自动识别中/英文）
agy-quota --watch       # 每 2 秒刷新（也可用 --watch 5 指定间隔）
agy-quota --hud         # 输出与 agy 底部相同的 3 行紧凑 HUD
agy-quota --json        # 输出原始 JSON 快照
agy-quota --lang zh     # 强制中文卡片（或 --lang en 切换英文）
agy-quota --demo        # 用内置示例数据预览，无需先启动 agy
```

### API 等效费用与窗口反推（`agy-cost`）

```bash
agy-cost                                # Gemini / 3P 分表 + 合并汇总 + 当前窗口估值反推
agy-cost --by-effort                    # 按思考深度展开各模型（low / medium / high / xhigh）
agy-cost --family gemini                # 只看 Gemini（或 --family 3p 只看 3P）
agy-cost --daily                        # 显示按日明细表（Gemini / 3P / 合计）
agy-cost --windows                      # 仅看当前 5h/7d 窗口反推估值
agy-cost --since 2026-12-01 --plan 250  # 对比指定区间的订阅月费回本倍数
agy-cost --today                        # 只看今天（或 --days 7 看近 7 天）
agy-cost --update-pricing               # 可选：同步 LiteLLM 最新价格表到本地缓存
agy-cost --json                         # 输出机器可读 JSON
agy-cost --demo                         # 用内置示例数据预览，不读本机日志
```

#### 处理跨订阅升级（例如 Pro → Ultra）

历史 `transcript.jsonl` 日志本身不含 `plan_tier`。要分段统计不同订阅期的回本情况，可在 `~/.gemini/antigravity-cli/plans.json` 中配置（参考 [examples/plans.example.json](examples/plans.example.json)）：

```json
[
  { "tier": "Google AI Pro",   "from": "2026-11-19", "to": "2026-11-30", "monthly_usd": 19.99 },
  { "tier": "Google AI Ultra", "from": "2026-12-01", "to": null,         "monthly_usd": 249.99 }
]
```

装上新版 `statusline.py` 之后，每次 `plan_tier` 发生变化时都会自动追加一行到 `~/.gemini/antigravity-cli/plan-history.jsonl`（平时零写入）；未手写 `plans.json` 时 `agy-cost` 会自动读取它来切段。

#### 价格表机制（借鉴 `ccusage`）

三层优先级解析：
1. `~/.gemini/antigravity-cli/pricing.json`（用户自定义覆盖，参考 [examples/pricing.example.json](examples/pricing.example.json)）
2. 内置已核对官网离线价目表（默认完全离线、零外网请求）
3. 可选本地 LiteLLM 缓存（通过 `agy-cost --update-pricing` 按需更新）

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

## 已知限制与社区共建

我们对所有存在估算或口径不确定的项均用 `~` 显式标记，不冒充精确账单，也**欢迎开源社区提供线索、Issue 或 PR**：

1. **`gemini-flash-worker-agy`（征集线索）**：该模型 ID 出现在 Orchestrator 会话内部的快速执行 worker 中，但底层究竟是 Hydrogen 还是 Flash 尚无官方说明。当前暂按 `gemini-4-hydrogen` 估算并标记 `~`（可在 `pricing.json` 覆盖）。**如果你有确切线索，欢迎提 Issue / PR 一起完善！**
2. **Orchestrator 中途切模型**：`gemini-pro-orchestrator-neon` / `carbon` / `argon` 运行中可能动态切换内部模型，但 `transcript.jsonl` 不拆分子调用模型归属，因此统一按其主模型计费并标记 `~`。
3. **Claude 写缓存（Cache Write）溢价**：`transcript.jsonl` 未将 Anthropic 的 `cache_creation`（5 分钟 TTL 为 1.25×、1 小时 TTL 为 2×）从 `input_tokens` 中单独拆出，按 1× 计价使得 3P Claude 费用为**保守下界**（Gemini 4 隐式缓存本身无写缓存溢价）。
4. **Vertex AI 全局与区域端点**：3P Claude 默认按 Global / Anthropic 官方标准价计算；若实际路由至指定 Regional 端点可能存在约 +10% 区域溢价。
5. **当前窗口反推估值范围**：`反推满窗 = 本窗本机消耗 / 已用比例` 仅统计当前机器上的 `agy` CLI 日志。若同一 Google 账号在同一 5h/7d 窗口内还在 Antigravity IDE、桌面端或其他机器上使用过，反推结果偏**保守下界**。已用比例 `< 3%` 时显示 `--`（`3%–8%` 标 `*` 提示样本偏小），避免早期舍入抖动放大误差。
6. **跨订阅历史记录**：历史 `transcript.jsonl` 不含 `plan_tier`，请用 `plans.json` 或 `--since/--until` 分段。

## 配色阈值与终端兼容性

| 行 | 正常 | 预警 | 告警 |
| --- | --- | --- | --- |
| **Context**（已用 %） | `< 70%` 鼠尾草绿 | `70%–85%` 琥珀黄 | `≥ 85%` 珊瑚红 |
| **Gemini**（已用 %） | `< 75%` 钴蓝 | `75%–90%` 琥珀黄 | `≥ 90%` 珊瑚红 |
| **3P**（已用 %） | `< 75%` 陶土橙 | `75%–90%` 柔和洋红 | `≥ 90%` 珊瑚红 |
| **Cache**（命中 %） | `≥ 70%` 鼠尾草绿 | `30%–70%` 琥珀黄 | `< 30%` 柔灰 |

> **终端提示**：脚本使用 24-bit TrueColor ANSI 转义序列，推荐在 Ghostty、iTerm2、WezTerm、Kitty、Alacritty、Warp、VS Code 或 Windows Terminal 中使用；macOS 自带 `Terminal.app` 不支持 TrueColor，颜色会降级。

## 卸载

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash -s -- --uninstall
```

或在本地仓库目录运行：

```bash
./install.sh --uninstall
```

## 开源协议

[MIT](LICENSE)
