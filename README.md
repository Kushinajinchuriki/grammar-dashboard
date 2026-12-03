# 🥨 Pretzel Logic

*German grammar, untangled.*

A German grammar review board built from the Google Doc **Grammer Dashboard**.

- `index.html`: the app (piles, read-aloud with the device's German voice, search, due reviews).
- `data.json`: the topics, rebuilt from the doc.
- `tools/parse.py`: turns the doc's Markdown export into `data.json`.
- `.github/workflows/sync-doc.yml`: every hour, downloads the doc, rebuilds `data.json`, and commits it if anything changed.

## Requirements

- The Google Doc is shared as **Anyone with the link → Viewer** (otherwise the hourly job can't read it and keeps the last good version).
- GitHub Pages is on: **Settings → Pages → Deploy from a branch → main / (root)**.

## Sync now

**Actions → Sync from Google Doc → Run workflow.** The site updates about a minute later.

## Progress

Piles are saved in each browser. Use **Use on another device** in the app to copy your progress to your phone or another computer.
