#!/usr/bin/env python3
"""Reads a Claude Code hook payload from stdin and shows a Windows toast notification."""
import json
import os
import subprocess
import sys

NOTIFY_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notify.ps1")

DEFAULT_MESSAGES = {
    "Stop": "任务已完成",
    "Notification": "Claude 需要你的输入",
}


def main():
    raw = sys.stdin.buffer.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        data = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except json.JSONDecodeError:
        data = {}

    event = data.get("hook_event_name", "")
    if event == "PreToolUse":
        if data.get("tool_name") != "AskUserQuestion":
            return
        message = "Claude 有问题需要你回答"
    else:
        message = data.get("message") or DEFAULT_MESSAGES.get(event, "Claude Code 通知")

    cwd = data.get("cwd", "")
    title = "Claude Code"
    if cwd:
        title += f" · {os.path.basename(cwd.rstrip('/\\')) or cwd}"

    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy", "Bypass",
            "-File", NOTIFY_SCRIPT,
            "-Title", title,
            "-Message", message,
        ],
        check=False,
    )


if __name__ == "__main__":
    main()
