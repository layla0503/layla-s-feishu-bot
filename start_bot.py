# -*- coding: utf-8 -*-
"""
飞书 Bot 后台启动器（幂等）。

功能：
- 检查 .bot.lock，若 bot 已在运行则静默退出
- 否则用 pythonw（无窗口）在后台启动 bot.py
- 可配合 Claude Code hooks 实现自动启动

手动运行：python start_bot.py
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

BOT_DIR = Path(__file__).parent
LOCK_FILE = BOT_DIR / ".bot.lock"
LOG_FILE = BOT_DIR / "bot.log"
BOT_SCRIPT = BOT_DIR / "bot.py"
STALE_SECONDS = 120  # lock 超过 2 分钟视为过期


def is_process_alive(pid: int) -> bool:
    """检测进程是否存活"""
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            return str(pid) in result.stdout
        except Exception:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ProcessLookupError):
            return False


def read_lock() -> dict | None:
    """读取 lock 文件，过期则返回 None"""
    if not LOCK_FILE.exists():
        return None
    try:
        data = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
        ts = data.get("ts", 0)
        if time.time() - ts > STALE_SECONDS:
            return None
        return data
    except Exception:
        return None


def write_lock(pid: int) -> None:
    """写入 lock 文件"""
    data = {"pid": pid, "ts": time.time()}
    LOCK_FILE.write_text(json.dumps(data), encoding="utf-8")


def clear_lock() -> None:
    """删除 lock 文件"""
    if LOCK_FILE.exists():
        LOCK_FILE.unlink()


def start_bot() -> int | None:
    """在后台启动 bot.py，返回 PID"""
    python_dir = os.path.dirname(sys.executable)
    pythonw = os.path.join(python_dir, "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = sys.executable  # fallback

    cmd = [pythonw, str(BOT_SCRIPT)]

    if sys.platform == "win32":
        CREATE_NO_WINDOW = 0x08000000
        DETACHED_PROCESS = 0x00000008
        with open(LOG_FILE, "a", encoding="utf-8") as log:
            proc = subprocess.Popen(
                cmd,
                cwd=str(BOT_DIR),
                stdout=log,
                stderr=log,
                creationflags=CREATE_NO_WINDOW | DETACHED_PROCESS,
            )
        return proc.pid
    else:
        with open(LOG_FILE, "a", encoding="utf-8") as log:
            proc = subprocess.Popen(
                cmd,
                cwd=str(BOT_DIR),
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
        return proc.pid


def main() -> None:
    lock = read_lock()

    if lock:
        pid = lock["pid"]
        if is_process_alive(pid):
            return  # bot 已在运行
        clear_lock()

    pid = start_bot()
    if pid:
        write_lock(pid)


if __name__ == "__main__":
    main()
