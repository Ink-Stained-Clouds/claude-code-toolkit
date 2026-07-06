# claude-code-toolkit

Two small, dependency-light tools for [Claude Code](https://code.claude.com) on Windows:

- **`statusline/`** — a status line showing model, directory, git branch/status, a color-coded context-window bar, token usage, cache hit rate, session cost/duration, and 5-hour/7-day rate limits.
- **`notifications/`** — Windows 11 toast notifications when Claude finishes responding (`Stop`) or needs your input (`Notification`), using a properly registered notification identity so toasts display reliably and persist in Notification Center.

## Requirements

- Windows 10/11
- Python 3 on PATH
- PowerShell (Windows PowerShell 5.1 or PowerShell 7)

## Install

1. Clone this repo somewhere permanent (don't put it somewhere temporary — the paths get written into your Claude Code settings).
2. One-time setup for notifications:
   ```powershell
   notifications\register-aumid.ps1
   ```
   This registers a Windows notification identity ("Claude Code") via a Start Menu shortcut with an explicit `AppUserModelID`. Toast notifications sent under a made-up/unregistered identity get silently dropped by Windows — this is the same mechanism a properly installed app uses to be allowed to send toasts.
3. Add to `~/.claude/settings.json` (merge with your existing settings, don't overwrite):
   ```json
   {
     "statusLine": {
       "type": "command",
       "command": "python C:/path/to/claude-code-toolkit/statusline/statusline.py"
     },
     "hooks": {
       "Stop": [
         { "hooks": [{ "type": "command", "command": "python C:/path/to/claude-code-toolkit/notifications/notify-hook.py" }] }
       ],
       "Notification": [
         { "hooks": [{ "type": "command", "command": "python C:/path/to/claude-code-toolkit/notifications/notify-hook.py" }] }
       ]
     }
   }
   ```
   Use forward slashes in paths, and avoid wrapping the paths in quotes — some environments silently fail to execute a `statusLine`/hook command when the path is quoted, even without spaces in the path.
4. Restart Claude Code.

## How it works

- `statusline.py` reads the JSON Claude Code passes on stdin (documented at [code.claude.com/docs/en/statusline](https://code.claude.com/docs/en/statusline)) and prints a three-line status.
- `notify-hook.py` reads a hook payload from stdin, extracts a message, and calls `notify.ps1` to show a toast via the Windows Runtime `ToastNotificationManager` API under the registered `ClaudeCode.Notify` identity.

## Known limitations

- Clicking a notification does nothing (no error, no window) — Windows doesn't give unpackaged scripts a supported way to run custom code on toast click without a full MSIX package and a registered COM activator, which is out of scope for a couple of small scripts.
- The context-window bar and rate-limit fields only populate once your Claude Code version reports `context_window`/`rate_limits` in the status line payload (Claude Code 2.1.80+ for rate limits; check `claude --version` if fields stay empty).

## License

MIT — see [LICENSE](LICENSE).
