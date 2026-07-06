#!/usr/bin/env python3
"""Claude Code status line: rounded-corner box, slim context bar, detailed usage line."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

# Catppuccin Mocha palette, true 24-bit color (not 256-color approximation).
def rgb(r, g, b):
    return f"\033[38;2;{r};{g};{b}m"


RESET = "\033[0m"
DIM = "\033[2m"
ACCENT = rgb(203, 166, 247)  # mauve
OK = rgb(166, 227, 161)      # green
WARN = rgb(250, 179, 135)    # peach
HOT = rgb(243, 139, 168)     # red
TEXT = rgb(205, 214, 244)    # text
SUBTEXT = rgb(166, 173, 200)  # subtext0
FRAME = rgb(108, 112, 134)   # overlay0

BAR_WIDTH = 28
CACHE_MAX_AGE = 5  # seconds, avoids running git on every fast-fired update

ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def visual_len(s):
    return len(ANSI_RE.sub("", s))


def fmt_k(n):
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def git_info(cwd, session_id):
    cache_file = os.path.join(tempfile.gettempdir(), f"claude-statusline-git-{session_id}")
    if os.path.exists(cache_file) and time.time() - os.path.getmtime(cache_file) <= CACHE_MAX_AGE:
        with open(cache_file, encoding="utf-8") as f:
            branch, staged, modified = f.read().split("|")
        return branch, staged, modified

    branch = staged = modified = ""
    try:
        subprocess.check_output(["git", "rev-parse", "--git-dir"], cwd=cwd, stderr=subprocess.DEVNULL)
        branch = subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=cwd, text=True, stderr=subprocess.DEVNULL
        ).strip()
        staged_out = subprocess.check_output(
            ["git", "diff", "--cached", "--numstat"], cwd=cwd, text=True, stderr=subprocess.DEVNULL
        ).strip()
        modified_out = subprocess.check_output(
            ["git", "diff", "--numstat"], cwd=cwd, text=True, stderr=subprocess.DEVNULL
        ).strip()
        staged = str(len(staged_out.splitlines())) if staged_out else "0"
        modified = str(len(modified_out.splitlines())) if modified_out else "0"
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        pass

    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            f.write(f"{branch}|{staged}|{modified}")
    except OSError:
        pass
    return branch, staged, modified


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    raw = sys.stdin.buffer.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    data = json.loads(raw.decode("utf-8"))

    model = data.get("model", {}).get("display_name", "Unknown Model")
    cwd = data.get("workspace", {}).get("current_dir") or data.get("cwd") or ""
    dirname = os.path.basename(cwd.rstrip("/\\")) or cwd or "?"
    session_id = data.get("session_id", "nosession")

    ctx = data.get("context_window") or {}
    used_pct = ctx.get("used_percentage")
    total_in = ctx.get("total_input_tokens", 0) or 0
    total_out = ctx.get("total_output_tokens", 0) or 0

    usage = ctx.get("current_usage") or {}
    cur_input = usage.get("input_tokens", 0) or 0
    cache_read = usage.get("cache_read_input_tokens", 0) or 0
    cache_create = usage.get("cache_creation_input_tokens", 0) or 0

    rate = data.get("rate_limits") or {}
    five_h = (rate.get("five_hour") or {}).get("used_percentage")
    seven_d = (rate.get("seven_day") or {}).get("used_percentage")

    cost = data.get("cost") or {}
    total_cost = cost.get("total_cost_usd", 0) or 0
    duration_ms = cost.get("total_duration_ms", 0) or 0

    # Content line 1: model, directory, git
    branch, staged, modified = git_info(cwd, session_id) if cwd else ("", "", "")
    line1 = f"{ACCENT}{model}{RESET}  {SUBTEXT}{dirname}{RESET}"
    if branch:
        line1 += f"  {SUBTEXT}on{RESET} {TEXT}{branch}{RESET}"
        if staged and staged != "0":
            line1 += f" {OK}+{staged}{RESET}"
        if modified and modified != "0":
            line1 += f" {WARN}~{modified}{RESET}"

    # Content line 2: slim context bar
    line2 = ""
    if used_pct is not None:
        color = HOT if used_pct >= 90 else WARN if used_pct >= 70 else OK
        filled = round(used_pct / 100 * BAR_WIDTH)
        bar = color + "━" * filled + FRAME + "─" * (BAR_WIDTH - filled) + RESET
        line2 = f"{bar} {color}{used_pct:>3.0f}%{RESET}"

    # Content line 3: tokens, cache hit rate, cost/duration, rate limits
    parts3 = []
    total_tokens = total_in + total_out
    if total_tokens > 0:
        parts3.append(f"{SUBTEXT}tok {TEXT}{fmt_k(total_in)}/{fmt_k(total_out)}{RESET}")

    cur_total = cur_input + cache_read + cache_create
    if cur_total > 0:
        cache_rate = cache_read * 100 / cur_total
        parts3.append(f"{SUBTEXT}cache {TEXT}{cache_rate:.0f}%{RESET}")

    mins, secs = divmod(int(duration_ms) // 1000, 60)
    parts3.append(f"{SUBTEXT}${total_cost:.2f}  {mins}m{secs:02d}s{RESET}")

    rate_bits = []
    if five_h is not None:
        rate_bits.append(f"5h {five_h:.0f}%")
    if seven_d is not None:
        rate_bits.append(f"7d {seven_d:.0f}%")
    if rate_bits:
        parts3.append(f"{SUBTEXT}{'  '.join(rate_bits)}{RESET}")

    line3 = "  ".join(parts3)

    # Wrap all lines in a single rounded box, sized to the widest content line.
    lines = [l for l in (line1, line2, line3) if l]
    inner_width = max(visual_len(l) for l in lines)
    top = f"{FRAME}╭{'─' * (inner_width + 2)}╮{RESET}"
    bottom = f"{FRAME}╰{'─' * (inner_width + 2)}╯{RESET}"

    print(top)
    for l in lines:
        print(f"{FRAME}│{RESET} {l}{' ' * (inner_width - visual_len(l))} {FRAME}│{RESET}")
    print(bottom)


if __name__ == "__main__":
    main()
