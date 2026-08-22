# OpenWebIntel — Update Guide

## For Humans

Copy this to your AI Agent:

```
帮我更新 OpenWebIntel：https://raw.githubusercontent.com/liyongyan129-maker/open-web-intel-agent/main/docs/update.md
```

---

## For AI Agents

### Goal

Update the OpenWebIntel package, its upstream tools, and the registered skill.

### ⚠️ Boundaries

- **DO NOT** run commands with `sudo` unless the user explicitly approved
- **DO NOT** modify files outside the directories below
- **DO NOT** disable firewalls, security settings, or system protections

### Step 1: Update the package

```bash
# pipx install
pipx upgrade open-web-intel || pipx install --force https://github.com/liyongyan129-maker/open-web-intel-agent/archive/main.zip

# Or plain pip / venv
python -m pip install --upgrade https://github.com/liyongyan129-maker/open-web-intel-agent/archive/main.zip
```

### Step 2: Update upstream tools

```bash
# yt-dlp (YouTube)
python -m pip install -U "yt-dlp[default]"

# bili-cli (Bilibili, if installed)
pipx upgrade bilibili-cli 2>/dev/null || true

# gh CLI
brew upgrade gh 2>/dev/null || true   # macOS
```

### Step 3: Refresh the skill files

```bash
open-web-intel skill --install
```

### Step 4: Verify

```bash
open-web-intel doctor
```

Report the results. If any channel regressed, follow the prescriptions in the
doctor output.
