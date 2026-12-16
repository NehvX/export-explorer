# Export Explorer

**Turn your boring data download into a story — privately, on your own computer.**

![Claude Skill](https://img.shields.io/badge/Claude-Skill-6C5CE7)
![Python 3](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![100% Local](https://img.shields.io/badge/100%25-Local-1DB954)
![No upload](https://img.shields.io/badge/Data-Never%20Uploaded-E50914)

You know that giant "Download my data" ZIP you can request from Instagram, TikTok,
YouTube, Spotify, or Netflix? On its own it's thousands of unreadable files.

Drop it into Claude with this skill and you instantly get a clean visual report —
plus you can just *ask* things like **"who unfollowed me?"**, **"what did I watch
most this year?"**, or **"which artist did I play the most?"**

**100% local. No login. Nothing is ever uploaded.** Your data never leaves your machine.

---

## What it looks like

Your listening history, turned into this — automatically:

![Spotify overview — total listening time, top artists](assets/spotify-overview.jpg)

![Spotify charts — listening by month and by hour of day](assets/spotify-charts.jpg)

Works the same for Netflix, Instagram, TikTok and YouTube:

![Netflix overview — total watch time, most-watched shows](assets/netflix-overview.jpg)

Prefer no charts? Just ask for a **text summary** instead — your choice, and Claude
can remember it as your default.

---

## Why not just upload the ZIP to Claude normally?

You *can* hand Claude a raw export — but these files are huge and messy, and a plain
upload runs into real limits. Here's the difference:

| | Plain upload to Claude | With Export Explorer |
|---|---|---|
| **Big files** (100k+ rows) | Gets truncated / sampled — numbers can be off | Reads **every** row, exact totals every time |
| **"Who unfollowed me?"** | Can't — needs memory of a past export | Saves a private snapshot and compares over time |
| **Format quirks** | Re-guesses them each time (easy to get wrong) | Already knows each platform's exact format |
| **Charts** | Hit or miss | Clean, consistent charts every run |
| **Repeatable** | Different answer each try | Same structured report every time |

In short: **memory across runs** (so unfollow-tracking actually works) and **exact math
at full scale** — the two things a one-off upload can't do.

---

## Install

### Easiest way — just ask Claude

Paste this to Claude (in the Claude desktop app or Claude Code):

> **Install this skill for me:** https://github.com/NehvX/export-explorer

Claude will download it into your skills folder and it's ready to use. Done.

### Manual way

Clone it straight into your Claude skills folder:

```bash
git clone https://github.com/NehvX/export-explorer ~/.claude/skills/export-explorer
```

That's it — next time you start Claude, the skill is available.

**Requirements:** just Python 3 (the standard library — no `pip install`, no dependencies).

---

## How to use it

1. **Get your data** from the platform (links below) and wait for the download email.
2. **Drop the ZIP (or folder) into Claude** and say something like
   *"explore my Spotify data"* or just *"what's in this?"*
3. Claude asks if you want a **visual report** or a **text summary**, then shows it.
4. **Keep asking questions** — "who doesn't follow me back?", "my top 10 tracks?",
   "busiest month?" — Claude answers from the data it already parsed.

Want to focus on one year? Just say *"...for 2024"*.

---

## What you can learn from each source

| Source | You can find out... |
|---|---|
| **Spotify** | Total listening time, top artists & tracks, your peak listening hour, month-by-month trends |
| **Netflix** | Total watch time, most-watched shows, your biggest binge day, devices & profiles |
| **YouTube** (Google Takeout) | Videos watched, top channels, when you watch, your most common searches |
| **Instagram** | Followers / following / mutuals, who **doesn't follow you back**, fans you ignore, and **who unfollowed you** over time |
| **TikTok** | Videos watched, likes given, follows, and how your scrolling changes month to month |

> **Note — "Who unfollowed me?" needs two check-ins.** The first time you run it, Export
> Explorer quietly saves a private snapshot of your followers. Run it again weeks later
> with a fresh export and it tells you *exactly* who left. (A single export can never
> know this on its own — nobody's can.)

---

## Where to download your data

Request the **JSON** format where you're given a choice (not HTML), then wait for the
email with your download — it can take minutes to a couple of days.

- **Spotify** — Account - Privacy settings - *Download your data* (choose "Extended streaming history")
- **Netflix** — Account - *Download your personal information*
- **Instagram** — Settings - Accounts Center - *Your information and permissions* - *Download your information* - **JSON**
- **TikTok** — Settings - Account - *Download your data* - **JSON**
- **YouTube** — [Google Takeout](https://takeout.google.com) - select **YouTube** - history as **JSON**

---

## Your privacy, in plain terms

- **Nothing is uploaded, ever.** All parsing runs offline with Python's standard library — no network calls, no sync, no accounts, no telemetry.
- The only files written are **your report** (in a folder you choose) and, for Instagram, a small **followers snapshot** (so the unfollow-tracking works).
- The visual report is a single HTML file with your data baked in — it makes no outside requests when you open it.
- Want to wipe everything? Delete `~/.export-explorer/` and your output folder. Gone.

---

*Built to be simple, honest, and completely yours.*
