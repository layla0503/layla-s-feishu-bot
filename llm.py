# -*- coding: utf-8 -*-
"""
LLM 客户端 — 调用 Anthropic Messages API（兼容接口）。
支持 Claude 官方 API 及任何兼容 Anthropic 协议的自建服务。
"""

from typing import Dict, List

import requests

SESSION = requests.Session()


def chat(
    messages: List[Dict[str, str]],
    *,
    api_key: str,
    base_url: str,
    model: str,
    system_prompt: str = "",
    max_tokens: int = 4096,
    timeout: int = 60,
) -> str:
    """
    调用 Anthropic Messages API，返回 assistant 回复文本。

    Args:
        messages: 对话历史 [{"role": "user"/"assistant", "content": "..."}]
        api_key: API 密钥
        base_url: API 基础地址（如 https://api.anthropic.com）
        model: 模型名称
        system_prompt: 系统提示词
        max_tokens: 最大输出 token 数
        timeout: 请求超时（秒）

    Returns:
        assistant 回复文本
    """
    url = f"{base_url.rstrip('/')}/v1/messages"

    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.7,
    }
    if system_prompt:
        payload["system"] = system_prompt

    resp = SESSION.post(url, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    # 提取 text 类型的 content 块
    parts = []
    for block in data.get("content", []):
        if block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts).strip()
