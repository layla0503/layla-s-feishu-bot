# -*- coding: utf-8 -*-
"""
对话历史管理 — 按 chat_id 存储最近 N 轮消息。
重启后历史清空（内存存储，简单够用）。
"""

from typing import Dict, List


class ConversationMemory:
    def __init__(self, max_turns: int = 20):
        self.max_turns = max_turns
        self._store: Dict[str, List[dict]] = {}

    def get(self, chat_id: str) -> List[dict]:
        """获取某个会话的对话历史"""
        return list(self._store.get(chat_id, []))

    def add(self, chat_id: str, role: str, content: str) -> None:
        """添加一条消息到历史"""
        if chat_id not in self._store:
            self._store[chat_id] = []
        self._store[chat_id].append({"role": role, "content": content})
        # 保留最近 max_turns * 2 条（每轮 = user + assistant）
        limit = self.max_turns * 2
        if len(self._store[chat_id]) > limit:
            self._store[chat_id] = self._store[chat_id][-limit:]

    def clear(self, chat_id: str) -> None:
        """清除某个会话的历史"""
        self._store.pop(chat_id, None)
