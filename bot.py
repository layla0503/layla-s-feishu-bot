# -*- coding: utf-8 -*-
"""
飞书对话机器人 — 长连接模式，接入 LLM 作为对话后端。

使用飞书 SDK 的 WebSocket 长连接，无需公网 IP / 内网穿透。
支持任何兼容 Anthropic Messages API 的 LLM 服务。

启动：python bot.py
"""

import json
import re
import sys
from pathlib import Path

import lark_oapi as lark
from lark_oapi.api.im.v1 import *

from llm import chat
from memory import ConversationMemory

# ─── 修复 Windows 终端 UTF-8 编码 ──────────────────────────

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ─── 加载配置 ────────────────────────────────────────────

CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print(
            "[FATAL] config.json 不存在。请复制 config.example.json 并填入你的凭证：\n"
            "  cp config.example.json config.json\n"
            "  然后编辑 config.json",
            file=sys.stderr,
        )
        sys.exit(1)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    # 校验必填项
    missing = []
    if not cfg.get("feishu", {}).get("app_id"):
        missing.append("feishu.app_id")
    if not cfg.get("feishu", {}).get("app_secret"):
        missing.append("feishu.app_secret")
    if not cfg.get("llm", {}).get("api_key"):
        missing.append("llm.api_key")
    if not cfg.get("llm", {}).get("base_url"):
        missing.append("llm.base_url")
    if not cfg.get("llm", {}).get("model"):
        missing.append("llm.model")
    if missing:
        print(f"[FATAL] config.json 缺少必填项: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)

    return cfg


CFG = load_config()
FEISHU_APP_ID = CFG["feishu"]["app_id"]
FEISHU_APP_SECRET = CFG["feishu"]["app_secret"]
LLM_API_KEY = CFG["llm"]["api_key"]
LLM_BASE_URL = CFG["llm"]["base_url"]
LLM_MODEL = CFG["llm"]["model"]
LLM_MAX_TOKENS = CFG["llm"].get("max_tokens", 4096)
SYSTEM_PROMPT = CFG["llm"].get("system_prompt", "")
MAX_TURNS = CFG.get("memory", {}).get("max_turns", 20)

# ─── 全局状态 ────────────────────────────────────────────

memory = ConversationMemory(max_turns=MAX_TURNS)
seen_events: set = set()
EVENT_CACHE_MAX = 500

# ─── 构建客户端 ──────────────────────────────────────────

api_client = (
    lark.Client.builder()
    .app_id(FEISHU_APP_ID)
    .app_secret(FEISHU_APP_SECRET)
    .log_level(lark.LogLevel.INFO)
    .build()
)


# ─── 工具函数 ────────────────────────────────────────────


def strip_at_tags(text: str) -> str:
    """去掉 @_user_1 等飞书 @ 标签"""
    return re.sub(r"@_user_\d+", "", text).strip()


def is_bot_mentioned(event_data) -> bool:
    """群聊中是否 @了机器人；私聊始终返回 True"""
    msg = event_data.event.message
    if msg.chat_type == "p2p":
        return True
    mentions = msg.mentions or []
    return any(m.id and m.id.open_id for m in mentions if m.name)


# ─── 消息处理 ────────────────────────────────────────────


def handle_message(data: lark.event.P2ImMessageReceiveV1) -> None:
    """处理收到的消息事件（在 WS 回调线程中执行）"""
    try:
        _handle_message_inner(data)
    except Exception as e:
        print(f"[ERROR] handle_message: {e}", file=sys.stderr)


def _handle_message_inner(data: lark.event.P2ImMessageReceiveV1) -> None:
    header = data.header
    event = data.event
    msg = event.message
    sender = event.sender

    # 事件去重
    event_id = header.event_id
    if event_id in seen_events:
        return
    seen_events.add(event_id)
    if len(seen_events) > EVENT_CACHE_MAX:
        to_remove = list(seen_events)[: EVENT_CACHE_MAX // 2]
        for eid in to_remove:
            seen_events.discard(eid)

    # 只处理文本消息
    if msg.message_type != "text":
        return

    # 群聊中只响应 @机器人 的消息
    if not is_bot_mentioned(data):
        return

    # 解析文本
    try:
        content_obj = json.loads(msg.content)
        user_text = content_obj.get("text", "")
    except (json.JSONDecodeError, TypeError):
        user_text = msg.content or ""

    user_text = strip_at_tags(user_text)
    if not user_text:
        return

    chat_id = msg.chat_id
    chat_type = msg.chat_type  # "p2p" or "group"
    sender_id = sender.sender_id.open_id if sender.sender_id else "unknown"

    print(f"[MSG] [{chat_type}] {sender_id}: {user_text[:80]}")

    # 特殊命令：清除记忆
    if user_text.strip() in ("/clear", "/reset", "清除记忆"):
        memory.clear(chat_id)
        reply_text(msg.message_id, "已清除对话历史。")
        return

    # 构建消息列表
    history = memory.get(chat_id)
    history.append({"role": "user", "content": user_text})

    # 调用 LLM
    try:
        reply_content = chat(
            history,
            api_key=LLM_API_KEY,
            base_url=LLM_BASE_URL,
            model=LLM_MODEL,
            system_prompt=SYSTEM_PROMPT,
            max_tokens=LLM_MAX_TOKENS,
        )
    except Exception as e:
        print(f"[ERROR] LLM call failed: {e}", file=sys.stderr)
        reply_text(msg.message_id, f"LLM 调用出错：{e}")
        return

    if not reply_content:
        reply_content = "（模型返回为空）"

    # 存储对话历史
    memory.add(chat_id, "user", user_text)
    memory.add(chat_id, "assistant", reply_content)

    # 回复
    reply_text(msg.message_id, reply_content)
    print(f"[REPLY] {reply_content[:80]}")


def reply_text(message_id: str, text: str) -> None:
    """回复一条文本消息"""
    if len(text) > 28000:
        text = text[:28000] + "\n\n（内容过长，已截断）"

    request = (
        ReplyMessageRequest.builder()
        .message_id(message_id)
        .request_body(
            ReplyMessageRequestBody.builder()
            .msg_type("text")
            .content(json.dumps({"text": text}, ensure_ascii=False))
            .build()
        )
        .build()
    )
    resp = api_client.im.v1.message.reply(request)
    if not resp.success():
        print(
            f"[ERROR] Reply failed: code={resp.code} msg={resp.msg}",
            file=sys.stderr,
        )


# ─── 启动 ────────────────────────────────────────────────


def main() -> None:
    print("=" * 50)
    print("  飞书对话机器人（长连接模式）")
    print(f"  Model: {LLM_MODEL}")
    print(f"  Endpoint: {LLM_BASE_URL}")
    print(f"  Memory: {MAX_TURNS} turns")
    print("=" * 50)

    # 事件处理器
    event_handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(handle_message)
        .build()
    )

    # WebSocket 长连接客户端
    ws_client = lark.ws.Client(
        app_id=FEISHU_APP_ID,
        app_secret=FEISHU_APP_SECRET,
        event_handler=event_handler,
        log_level=lark.LogLevel.INFO,
        auto_reconnect=True,
    )

    print("\n正在连接飞书 WebSocket ...")
    print("（Ctrl+C 退出）\n")

    try:
        ws_client.start()  # 阻塞
    except KeyboardInterrupt:
        print("\n已退出。")


if __name__ == "__main__":
    main()
