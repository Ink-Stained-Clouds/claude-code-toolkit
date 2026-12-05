# claude-code-toolkit

Two small, dependency-light tools for [Claude Code](https://code.claude.com) on Windows:

- **`statusline/`** — model, directory, Git status, context use, session stats, and remaining quota bars for the current model.
- **`notifications/`** — Windows toast notifications when Claude finishes responding (`Stop`) or opens a structured question (`AskUserQuestion`).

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
       "PreToolUse": [
         { "matcher": "AskUserQuestion", "hooks": [{ "type": "command", "command": "python C:/path/to/claude-code-toolkit/notifications/notify-hook.py", "async": true }] }
       ]
     }
   }
   ```
   Use forward slashes in paths, and avoid wrapping the paths in quotes — some environments silently fail to execute a `statusLine`/hook command when the path is quoted, even without spaces in the path.
4. Restart Claude Code.

## How it works

- `statusline.py` reads the [status-line JSON](https://code.claude.com/docs/en/statusline) from stdin. It uses Claude Code's own context percentage and displays quota as remaining, not used.
- If upgrading from the previous setup, remove the old `Notification` entry that calls `notify-hook.py` to avoid idle popups. Plain-text questions do not trigger the structured-question toast.

### Optional upstream quotas

Set `CLAUDE_USAGE_URL` to your service's full usage endpoint (for example, `http://127.0.0.1:9000/v1/usage`) in the environment that launches Claude Code. By default, the script uses Claude Code's built-in `rate_limits` and makes no usage request. With the URL set, the script requests only the provider inferred from the model (Claude → `anthropic`, GPT/Codex → `openai-codex`). Set `CLAUDE_USAGE_PROVIDER` to override that mapping for a custom model alias. If the endpoint requires a bearer token, set `CLAUDE_USAGE_API_KEY` separately; use HTTPS on untrusted networks and never commit the key.

## Known limitations

- Clicking a notification does nothing (no error, no window) — Windows doesn't give unpackaged scripts a supported way to run custom code on toast click without a full MSIX package and a registered COM activator, which is out of scope for a couple of small scripts.
- The context bar requires `context_window` in the status line payload. Without an upstream URL, quota bars require Claude Code to supply `rate_limits` (Claude Code 2.1.80+).

## License

MIT — see [LICENSE](LICENSE).
