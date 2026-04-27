# feishu-bot

飞书对话机器人 — 长连接模式，接入 LLM 作为后端。

无需公网 IP、无需内网穿透。使用飞书 SDK 的 WebSocket 长连接，本地运行即可。

## 特性

- **零公网依赖** — WebSocket 长连接，局域网内直接运行
- **多轮对话** — 按会话自动维护上下文（默认 20 轮）
- **LLM 无关** — 支持 Claude、MiMo 等任何兼容 Anthropic Messages API 的模型
- **群聊 + 私聊** — 群聊中 @机器人 触发，私聊直接对话
- **自动启动** — 可配合 Claude Code hooks 实现打开项目即启动

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

> **Python 3.14 用户**：需先卸载 `chardet`（兼容性问题）：
> ```bash
> pip uninstall chardet -y
> ```

### 2. 配置

```bash
cp config.example.json config.json
```

编辑 `config.json`：

```json
{
  "feishu": {
    "app_id": "你的飞书应用 App ID",
    "app_secret": "你的飞书应用 App Secret"
  },
  "llm": {
    "api_key": "你的 LLM API Key",
    "base_url": "https://api.anthropic.com",
    "model": "claude-sonnet-4-20250514",
    "max_tokens": 4096,
    "system_prompt": "你是一个 helpful assistant。"
  },
  "memory": {
    "max_turns": 20
  }
}
```

**LLM 配置示例**：

| 服务 | base_url | model |
|------|----------|-------|
| Claude 官方 | `https://api.anthropic.com` | `claude-sonnet-4-20250514` |
| 自建兼容服务 | `http://your-server/anthropic` | `your-model-name` |

### 3. 飞书应用配置

在 [飞书开放平台](https://open.feishu.cn/) 确保：

1. 应用已开启 **机器人** 能力（应用功能 → 机器人）
2. 已订阅事件 **im.message.receive_v1**（事件与回调 → 添加事件）
3. 已 **发布应用版本**（或在测试企业中使用）

### 4. 启动

```bash
python bot.py
```

看到 `connected to wss://...` 即表示连接成功，可以在飞书中对话了。

## 使用方式

| 场景 | 操作 |
|------|------|
| 私聊 | 直接给机器人发消息 |
| 群聊 | @机器人 后发消息 |
| 清除记忆 | 发送 `/clear` 或 `/reset` |

## 自动启动（Claude Code hooks）

如果你使用 [Claude Code](https://docs.anthropic.com/en/docs/claude-code)，可以配置 hook 实现打开项目时自动启动 bot。

在项目的 `.claude/settings.local.json` 中添加：

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "python /path/to/feishu-bot/start_bot.py 2>/dev/null || true"
          }
        ]
      }
    ]
  }
}
```

`start_bot.py` 会检查 bot 是否已在运行，未运行则在后台启动（`pythonw` 无窗口模式）。

## 项目结构

```
feishu-bot/
├── bot.py              # 主入口：WebSocket 长连接 + 消息处理
├── llm.py              # LLM 客户端（Anthropic Messages API）
├── memory.py           # 对话历史管理（按 chat_id）
├── start_bot.py        # 后台启动器（幂等，可配合 hook）
├── config.example.json # 配置模板
├── config.json         # 实际配置（.gitignore 已排除）
├── requirements.txt
├── .gitignore
└── LICENSE
```

## 技术细节

- **长连接**：使用 `lark-oapi` SDK 的 `ws.Client`，通过 WebSocket 接收飞书事件
- **双客户端**：`ws.Client`（接收消息）+ `Client`（HTTP API 发送回复）
- **事件去重**：基于 `event_id` 的内存去重，防止重复回复
- **编码兼容**：自动修复 Windows 终端 GBK 编码问题
- **进程管理**：`start_bot.py` 通过 lock 文件 + `tasklist` 检测实现幂等启动

## License

MIT
