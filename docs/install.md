# OpenWebIntel — Installation Guide

## For Humans

Copy this to your AI Agent:

```
帮我安装 OpenWebIntel：https://raw.githubusercontent.com/liyongyan129-maker/open-web-intel-agent/main/docs/install.md
```

> 🛡️ **Safe by default:** `open-web-intel install` only checks the machine and lists
> missing dependencies. Use `--system` only after the user explicitly approves
> system-level installs.

---

## For AI Agents

### Goal

Install OpenWebIntel and its upstream tools so your user's agent can read public
internet content. After installation, you call the upstream tools directly
(yt-dlp, gh, bili, feedparser, ...) — OpenWebIntel is the installer, health
checker, and router, never a wrapper.

### ⚠️ Boundaries

- **DO NOT** run commands with `sudo` unless the user explicitly approved
- **DO NOT** modify system files outside `~/.open-web-intel/`
- **DO NOT** install packages not listed in this guide
- **DO NOT** disable firewalls, security settings, or system protections
- **DO NOT** clone repos, create files, or run commands inside the agent workspace
- If something requires elevated permissions, **tell the user** and let them decide

### 📁 Directory Rules

All OpenWebIntel files go in dedicated directories — **never in the agent workspace**:

| Purpose | Directory |
|---------|-----------|
| Config & tokens | `~/.open-web-intel/` |
| Temporary files | `/tmp/` |
| Skills | `~/.agents/skills/open-web-intel/` (or OpenCode/OpenClaw/Claude Code dirs) |

### Step 1: Install

```bash
# Recommended: pipx
pipx install https://github.com/liyongyan129-maker/open-web-intel-agent/archive/main.zip
open-web-intel install --env=auto               # Read-only check (default)

# After the user explicitly approves system changes:
open-web-intel install --env=auto --system
```

> 💡 **Homebrew Python / PEP 668?** Use a venv:
> ```bash
> python3 -m venv ~/.open-web-intel-venv
> source ~/.open-web-intel-venv/bin/activate
> pip install https://github.com/liyongyan129-maker/open-web-intel-agent/archive/main.zip
> open-web-intel install --env=auto
> ```

The `--system` step installs these core dependencies and activates these
zero-config channels:

- **Web** (local fetch), **YouTube** (yt-dlp), **GitHub** (gh CLI),
  **B站** (bili-cli, optional), **V2EX** (public API), **RSS** (feedparser)

**Install modes:**

```bash
open-web-intel install --env=auto             # Check only; safe default
open-web-intel install --env=auto --safe      # Same check-only behavior
open-web-intel install --env=auto --system    # Explicitly allow installs
open-web-intel install --env=auto --dry-run   # Preview what --system would do
```

### Step 2: Optional channel (bilibili)

Bilibili full features need bili-cli. If the user wants it:

```bash
open-web-intel install --env=auto --system --channels=bilibili
```

(Search works without it via the public search API; `--channels=bilibili`
installs `bili` for hot/rank/video detail.)

### Step 3: Fix what's broken

Run `open-web-intel doctor` and check the output. Try to get every channel to ✅.
If a fix requires elevated permissions, ask the user first.

### Step 4: Final check

Run `open-web-intel doctor` one final time and report the results.

---

## Quick Reference

| Command | What it does |
|---------|-------------|
| `open-web-intel install --env=auto` | Read-only dependency and channel check (default) |
| `open-web-intel install --env=auto --system` | Explicitly install core tools |
| `open-web-intel doctor` | Show channel status |
| `open-web-intel doctor --json` | Machine-readable status |
| `open-web-intel check-update` | Check for new versions |
| `open-web-intel watch` | Quick health + update check (for scheduled tasks) |
| `open-web-intel configure github-token` | Optional GitHub token (higher rate limit) |
| `open-web-intel configure proxy` | Save a network proxy for restricted networks |

After installation, use upstream tools directly:

| Platform | Upstream Tool | Example |
|----------|--------------|---------|
| Web | local fetch | `python3 -c "from open_web_intel.channels.web import WebChannel; print(WebChannel().read('URL'))"` |
| YouTube | yt-dlp | `yt-dlp --dump-json URL` |
| GitHub | gh CLI | `gh search repos "query"` |
| Bilibili | bili-cli | `bili search "query" --type video` |
| V2EX | public API | `curl -s "https://www.v2ex.com/api/topics/hot.json" -H "User-Agent: open-web-intel/1.0"` |
| RSS | feedparser | `python3 -c "import feedparser; ..."` |
