# agy-hud

[English](README.md) | **简体中文**

为 **Antigravity CLI (`agy`)** 打造的零依赖 3 行底部状态栏（`statusLine`）与独立额度查看工具（`agy-quota`）。

![agy-hud 终端预览](assets/preview-zh.svg)

## 特性

- **`agy` 底部 3 行列对齐 HUD**：
  - **第 1 行（`Context`）**：当前上下文窗口占用条、百分比与 token 数、缓存命中率，以及本会话累计 `in / out` tokens。
  - **第 2 行（`Gemini`）**：5 小时与 7 天剩余额度条及重置倒计时。
  - **第 3 行（`3P`）**：5 小时与 7 天第三方模型剩余额度条及重置倒计时。
- **独立命令行（`agy-quota`）**：读取 `agy` 每次刷新时原子写入 `~/.gemini/antigravity-cli/statusline-latest.json` 的快照，随时在其他终端标签页查看详细卡片，支持 `--watch`、`--hud`、`--json`。
- **暖暗语义配色**：适配深色终端的 Gruvbox 风格 24-bit TrueColor，采用细进度条（`━` / `─`），三行堆叠也保持清爽透气。
- **中英文自动切换**：自动识别系统 `LANG` / `LC_ALL`，也支持通过 `--lang zh|en` 或环境变量 `AGY_HUD_LANG` 手动指定。
- **单文件、零依赖**：纯 Python 3 标准库实现（`statusline.py`）。

## 快速安装

### 方式一：一键脚本安装（macOS / Linux）

```bash
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/install.sh | bash
```

脚本会自动完成三件事：
1. 安装 `statusline.py` 到 `~/.gemini/antigravity-cli/statusline.py`。
2. 无损合并 `statusLine` 到 `~/.gemini/antigravity-cli/settings.json`（首次修改前自动备份到 `settings.json.bak.agy-hud`，不覆盖已有配置）。
3. 创建 `~/.local/bin/agy-quota` 软链接。

### 方式二：直接让 `agy` 帮你装

把下面这句话发给 `agy`：

> 请帮我安装 https://github.com/at0rp1d0i-cell/agy-hud：下载 `statusline.py` 到 `~/.gemini/antigravity-cli/statusline.py` 并加执行权限，在 `~/.gemini/antigravity-cli/settings.json` 中启用 `statusLine`，再建 `~/.local/bin/agy-quota` 软链接。

### 方式三：手动安装

```bash
mkdir -p ~/.gemini/antigravity-cli ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/at0rp1d0i-cell/agy-hud/main/statusline.py \
  -o ~/.gemini/antigravity-cli/statusline.py
chmod +x ~/.gemini/antigravity-cli/statusline.py
ln -sf ~/.gemini/antigravity-cli/statusline.py ~/.local/bin/agy-quota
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

安装完成后，启动 `agy` 即可在底部看到 3 行 HUD。

也可以在任意终端窗口直接运行 `agy-quota` 查看最新快照：

```bash
agy-quota               # 详细汇总卡片（自动识别中/英文）
agy-quota --watch       # 每 2 秒刷新（也可用 --watch 5 指定间隔）
agy-quota --hud         # 输出与 agy 底部相同的 3 行紧凑 HUD
agy-quota --json        # 输出原始 JSON 快照
agy-quota --lang zh     # 强制中文卡片（或 --lang en 切换英文）
agy-quota --demo        # 用内置示例数据预览，无需先启动 agy
```

不安装直接预览：

```bash
python3 statusline.py --demo --hud
python3 statusline.py --demo --lang zh
python3 statusline.py --demo --lang en
```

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
