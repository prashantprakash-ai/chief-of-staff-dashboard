# Chief of Staff: a local dashboard for Claude Code and Codex sessions

A local dashboard that shows which of your AI coding agents are working, which are stuck waiting for you, and what finished while you were away.

![The board: summary counts, a "Needs you" list, and every recent session grouped by state](docs/board.png)

I run several Claude Code and Codex sessions at once. They stall on a question, finish quietly, or sit in a window I forgot about. I wrote this so I can see which sessions are waiting on me.

It reads the session files your agents already write to disk. Watching costs no model tokens, sends nothing anywhere, and changes nothing in your sessions.

## Try it in a minute

macOS, Python 3.9 or newer, no packages to install.

```bash
git clone https://github.com/prashantprakash-ai/chief-of-staff-dashboard.git
cd chief-of-staff-dashboard
CHIEF_DEMO=1 python3 scripts/chief_server.py
```

Open http://127.0.0.1:8765. Demo mode shows made-up sessions, so you can click around before it touches your real ones. Drop `CHIEF_DEMO=1` to read your own.

## What it does

**Session board.** Every Claude Code desktop session and Codex thread from the last 7 days, grouped as waiting on you, working, ready for review, and done. Codex threads show only working or idle, and at most 40 are read. Each row says what the session is waiting for ("which cutover window you prefer"), the folder it runs in, whether it is `reactive` (you started it) or `proactive` (a schedule did), and which session spawned it. Click a row to open it in the Claude desktop app.

**Needs you.** One list with the questions sessions are waiting on, your own open loops from a notes file, and agents that have gone quiet for more than a day.

**Alerts.** A macOS notification when a session starts waiting on you (with sound), is ready for review, or is marked done. A session has to hold its new state for two checks before it alerts, and nothing fires for the state sessions are in when you launch. A session that stops working appears in the page's alert list without a notification.

**Talk to it.** Tap the orb and say "what is waiting", "open Codex" or "status". Those answer from code, instantly and for free. Anything else goes to Haiku through your own `claude` CLI, or to Sonnet if you say "think harder" or "dig deeper".

**Reply to a session.** Type or dictate a message to one session. Nothing is sent until you confirm. This is the one feature that acts on your sessions, so read the Safety section before using it.

**Delegate a task.** Type a task and it is routed by cost: a matching shell runbook first (free), then Haiku, then Sonnet. Opus is never picked automatically.

## How it knows a session's state

Claude Code desktop writes one JSON file per session under `~/Library/Application Support/Claude/claude-code-sessions/`. The board reads three things from each file: when it last had activity, whether the last turn finished, and the short post-turn summary the app stores. A session counts as working when it was active in the last few minutes and its turn has not ended. It counts as waiting when the summary says it is blocked or needs an action, or when it is paused on a permission prompt. A summary that belongs to an earlier turn is ignored, so a session that moved on is not shown as blocked.

Codex threads come from a temporary copy of `~/.codex/state_5.sqlite`, so the live database is never locked. Copilot is only a "last log written" timestamp. Web and ChatGPT sessions run elsewhere, so they are listed as not observable from this Mac.

## Cost and limits

Collecting and alerting never call a model. Only voice questions, delegated tasks and session replies do. Voice questions and delegated tasks share the daily caps in `dashboard/runbooks.json`:

```json
"budget": {"max_model_runs_per_day": 6, "max_sonnet_per_day": 2, "timeout_sec": 300, "max_voice_turns_per_day": 40}
```

When a cap is reached the task shows as blocked, with the file to edit. Replies to sessions have their own limit of 5 a day, set in `scripts/chief_voice.py`. Model calls run through the `claude` CLI, so they count against your Claude plan.

## Safety

The server can resume a session, so it is meant to be trusted-local only. GET pages are open to loopback, and every POST needs a per-launch token. Any process on this Mac can read that token from the page it serves, so do not run this on a shared machine.

- It binds to `127.0.0.1` only and rejects any request whose `Host` is not loopback.
- Every POST needs a token generated at launch and embedded in the page it serves. A request with a missing or wrong token, or a foreign `Origin`, gets a 403.
- Apps to open come from an allowlist. Session IDs must match `local_[A-Za-z0-9-]{1,64}`.
- Notification text reaches AppleScript as arguments, never by string interpolation.
- Delegated tasks and voice answers start with only Read, Grep and Glob available (`--tools`), so they can read the project and cannot edit it. A test greps the source for the `--tools Read,Grep,Glob` flag and for `Edit Write`. Task text goes to `claude` on stdin, so text that starts with `--` cannot be read as a flag.
- A reply to a session is different: it resumes that session with the tools the session already has, so it can edit files. That is why it has the guards below.
- A reply to a session is two steps. Staging it tells you which session and model it will resume, and sending needs a confirm. The button carries a one-time code from the staging step, so it can only confirm the reply it staged, and confirming twice or from two tabs sends once. The spoken version needs the exact phrase `confirm send to <session>`. A pending reply expires after two minutes.
- It will not send to a session that is working, so two writers cannot collide. It refuses any session whose recorded model is Opus.

Two things leave your machine. Model calls send your text to Anthropic through the `claude` CLI. Dictation uses your browser's speech recognition, and in Chrome that audio goes to the browser vendor. Typing avoids the second one.

## Configure it

| Variable | Default | Purpose |
| --- | --- | --- |
| `CHIEF_DEMO` | off | Use made-up sessions |
| `CHIEF_HOME` | the repo folder | Where `dashboard/` lives and where model calls run |
| `CHIEF_LOOPS_FILE` | `loops.md` | Notes file; bullets under `## Open loops` appear in "Needs you" |
| `CHIEF_OWNER` | `the user` | Name the voice assistant uses for you |

`dashboard/registry.json` lists the agents to track: name, goal, whether you can observe it (`auto`) or not (`manual`), and the app or link to open. `dashboard/runbooks.json` holds the free shell shortcuts and the budget. Both ship with generic examples.

To run it on a different port: `python3 scripts/chief_server.py 9000`.

## Layout

```
scripts/chief.py            collects agents and open loops
scripts/chief_sessions.py   per-session state from Claude Desktop and Codex
scripts/chief_alerts.py     cache, state transitions, notifications
scripts/chief_dispatch.py   cost-ordered task router
scripts/chief_voice.py      local commands, then Haiku; session replies
scripts/chief_server.py     the HTTP server and its checks
scripts/demo_data.py        made-up data for CHIEF_DEMO=1
dashboard/template.html     the whole UI, one file, no build step
tests/test_chief.py         16 tests, including the server's security checks
```

Run the tests with `python3 tests/test_chief.py`. The tests run against a temporary copy of the dashboard folder, so they leave your real files alone. One test parses the page's JavaScript and needs Node.

## Limits

- macOS only. It uses `osascript` for notifications and `open` for deep links.
- It depends on file formats that Claude Desktop and Codex do not document. An app update can change a field name and break session states until `chief_sessions.py` is adjusted. The tests use synthetic sessions, so they will not catch that.
- Only Claude Desktop sessions can receive replies. Codex threads and CLI sessions are display only.
- The page uses the browser's built-in speech APIs, so voice quality and availability depend on your browser. The screenshot above was taken in Chromium; I have not compared browsers.
- It is single-user and local. Do not put it behind a tunnel or a reverse proxy.

## License

MIT. See `LICENSE`.
