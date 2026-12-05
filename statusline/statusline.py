#!/usr/bin/env python3
"""Claude Code status line: rounded-corner box, slim context bar, detailed usage line."""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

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
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1
               for ch in ANSI_RE.sub("", s))


def fmt_k(n):
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def safe_text(value):
    return "".join(c for c in str(value) if not unicodedata.category(c).startswith("C"))[:80]


def progress_bar(percent, color, width=BAR_WIDTH):
    filled = round(max(0, min(100, percent)) / 100 * width)
    return color + "━" * filled + FRAME + "─" * (width - filled) + RESET


def usage_records(payload, provider=""):
    records = []

    def walk(node, inherited):
        if isinstance(node, list):
            for child in node:
                walk(child, inherited)
        elif isinstance(node, dict):
            meta = {**inherited, **{k: node[k] for k in ("provider", "name", "label")
                                    if node.get(k) is not None}}
            if node.get("status") == "unsupported" or any(
                k in node for k in ("remaining_percent", "used_percent", "amount")
            ):
                records.append({**meta, **node})
            else:
                for child in node.values():
                    walk(child, meta)

    walk(payload, {"provider": provider} if provider else {})
    return [record for record in records if not provider or record.get("provider") == provider]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_usage(url, provider):
    cache_file = os.path.join(tempfile.gettempdir(), "claude-toolkit-usage.json")
    try:
        with open(cache_file, encoding="utf-8") as f:
            cached = json.load(f)
        if (cached["url"] == url and cached["provider"] == provider
                and 0 <= time.time() - cached["ts"] < (10 if cached["error"] else 60)):
            return cached["records"], cached["error"]
    except (OSError, ValueError, TypeError, KeyError):
        pass

    records, error = [], None
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
            return [], "无效的额度接口地址"
        query = [(k, v) for k, v in urllib.parse.parse_qsl(parsed.query) if k != "provider"]
        query.append(("provider", provider))
        endpoint = parsed._replace(query=urllib.parse.urlencode(query), fragment="").geturl()
        req = urllib.request.Request(endpoint, headers={"Accept": "application/json"})
        token = os.environ.get("CLAUDE_USAGE_API_KEY", "").strip()
        if token:
            req.add_header("Authorization", "Bearer " + token)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=2) as response:
            records = usage_records(json.load(response), provider)
    except urllib.error.HTTPError as exc:
        error = "需鉴权" if exc.code in (401, 403) else f"HTTP {exc.code}"
    except (OSError, ValueError, TypeError):
        error = "服务不可用"

    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump({"url": url, "provider": provider, "ts": time.time(),
                       "records": records, "error": error}, f)
    except OSError:
        pass
    return records, error


def quota_target(model):
    identity = " ".join(str(model.get(k) or "") for k in ("id", "display_name")).lower()
    explicit = os.environ.get("CLAUDE_USAGE_PROVIDER", "").strip()
    if explicit:
        return explicit, identity
    if "codex" in identity or "gpt" in identity:
        return "openai-codex", identity
    if any(name in identity for name in ("claude", "fable", "opus", "sonnet", "haiku")):
        return "anthropic", identity
    return "", identity


def format_usage(records, error, identity=""):
    if error:
        return [f"{SUBTEXT}额度 {WARN}{error}{RESET}"]
    lines = []
    for record in records:
        provider = safe_text(record.get("provider") or "额度")
        if record.get("status") == "unsupported":
            lines.append(f"{SUBTEXT}{provider} 不支持查询{RESET}")
            continue
        window = record.get("window")
        window = window if isinstance(window, dict) else {}
        label = safe_text(record.get("label") or record.get("name") or window.get("label") or window.get("name") or "")
        scope = record.get("scope")
        tier = scope.get("tier") if isinstance(scope, dict) else None
        if provider == "anthropic" and ((tier and str(tier).lower() not in identity)
                                       or ("fable" in label.lower() and "fable" not in identity)):
            continue
        amount = record.get("amount")
        amount = amount if isinstance(amount, dict) else {}
        remaining = number(record.get("remaining_percent"))
        if remaining is None:
            used = number(record.get("used_percent"))
            if used is not None:
                remaining = 100 - used
            elif amount.get("unit") == "percent":
                remaining = number(amount.get("remaining"))
        values = []
        if remaining is not None:
            remaining = max(0, min(100, remaining))
            color = HOT if remaining <= 10 else WARN if remaining <= 30 else OK
            values.append(f"{progress_bar(remaining, color, width=12)} {SUBTEXT}剩余 {TEXT}{remaining:.0f}%{SUBTEXT}")
        if amount.get("remaining") is not None and amount.get("unit") != "percent":
            values.append(f"余额 {safe_text(amount['remaining'])} {safe_text(amount.get('unit') or '')}".rstrip())
        if values:
            prefix = f"{provider} {label}".rstrip()
            lines.append(f"{SUBTEXT}{prefix} " + " · ".join(values) + RESET)
    return lines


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
    used_pct = number(ctx.get("used_percentage"))
    total_in = ctx.get("total_input_tokens", 0) or 0
    total_out = ctx.get("total_output_tokens", 0) or 0

    usage = ctx.get("current_usage") or {}
    cur_input = usage.get("input_tokens", 0) or 0
    cache_read = usage.get("cache_read_input_tokens", 0) or 0
    cache_create = usage.get("cache_creation_input_tokens", 0) or 0

    quota_url = os.environ.get("CLAUDE_USAGE_URL", "").strip()
    if quota_url:
        provider, identity = quota_target(data.get("model") or {})
        quota_lines = format_usage(*fetch_usage(quota_url, provider), identity) if provider else []
    else:
        rate = data.get("rate_limits") or {}
        records = []
        for key, label in (("five_hour", "5h"), ("seven_day", "7d")):
            used = number((rate.get(key) or {}).get("used_percentage"))
            if used is not None:
                records.append({"label": label, "used_percent": used})
        quota_lines = format_usage(records, None)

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
        bar = progress_bar(used_pct, color)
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

    line3 = "  ".join(parts3)

    # Wrap all lines in a single rounded box, sized to the widest content line.
    lines = [l for l in (line1, line2, line3) if l] + quota_lines
    inner_width = max(visual_len(l) for l in lines)
    top = f"{FRAME}╭{'─' * (inner_width + 2)}╮{RESET}"
    bottom = f"{FRAME}╰{'─' * (inner_width + 2)}╯{RESET}"

    print(top)
    for l in lines:
        print(f"{FRAME}│{RESET} {l}{' ' * (inner_width - visual_len(l))} {FRAME}│{RESET}")
    print(bottom)


if __name__ == "__main__":
    main()
