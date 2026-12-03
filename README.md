# 🥨 Pretzel Logic

*German grammar, untangled.*

**Live app: [kushinajinchuriki.github.io/grammar-dashboard](https://kushinajinchuriki.github.io/grammar-dashboard/)**

A German grammar trainer I designed for my own language learning. It turns my study notes into a spaced-repetition board that reads conjugations and grammatical cases aloud, and stays in sync with my Google Doc automatically.

![The review board: grammar sections sorted into four review piles](docs/board.png)

## The problem

I learn German from a long Google Doc of grammar notes: conjugation tables, about 400 verbs with their past forms and cases, prepositions, adjectives and connectors. It was a good reference but a poor way to practise. I couldn't hear the words, I couldn't tell what I had already learned, and reviewing meant scrolling through dozens of pages.

## What it does

- **Review piles.** Every section starts in *Not started* and moves to *Every 2 days*, *Once a week* or *Once a month* as I learn it (the Leitner flash-card method). Sections that are due are marked, and **Review due** plays them all.
- **Read aloud.** Each entry is spoken in a fixed order: the German word, its forms, its grammatical case, then the English meaning.
  *sein → to be → Nominativ → ich bin, du bist, er ist …*
  *glauben → glaubte → hat geglaubt → to believe → Dativ und Akkusativ*
- **Flashcards and Listen mode.** The *Practise* view works like a language app: pick a group or section, then go through today's cards. Each card shows the German side; flip it to see the meaning, forms and case, then grade it *Again*, *Good* or *Easy* (keys 1–3). Hard cards come back the same session and again in 2 days. In *Listen* mode the cards play hands-free, one after another. Ten new entries join each day, and a streak counter keeps me going.
- **Case at a glance.** Coloured badges show whether a verb or preposition takes Nominativ, Akkusativ, Dativ or both.
- **Always up to date.** When I edit the doc, the app picks up the change within the hour, with no copy-pasting.
- **Works everywhere.** Phone, tablet or laptop, and offline once loaded. Progress moves between devices with a short code.

| Opening a section | A flashcard on a phone | The board on a phone |
| --- | --- | --- |
| ![A section with conjugation tables, case badges and per-entry piles](docs/section.png) | ![A flipped flashcard with grading buttons](docs/flashcard-phone.png) | ![The board on a phone](docs/phone.png) |

## How it works

```
Google Doc ──(hourly GitHub Action)──▶ Markdown export ──▶ tools/parse.py ──▶ data.json ──▶ index.html on GitHub Pages
```

- **`tools/parse.py`** reads the doc's Markdown export and recognises each kind of table in it: pronoun-by-verb conjugation grids, verb lists (Präteritum, Perfekt, case, example), preposition tables, two-way prepositions with Akkusativ/Dativ phrase lists, adjective comparison tables and connector lists. It turns them into one structured format of sections and entries. A safety check refuses to publish if far fewer entries come out than last time, so a sharing or formatting problem can never wipe the app.
- **`.github/workflows/sync-doc.yml`** runs the parser every hour and commits `data.json` only when the doc actually changed.
- **`index.html`** is a single page of plain HTML, CSS and JavaScript, with no framework and no build step. Speech uses the browser's built-in Web Speech API with a German voice for German text and an English voice for English, which is why it works offline. Progress (pile, last review date and streak) is stored in the browser per entry; scheduling is a simple Leitner system with 2-, 7- and 30-day intervals.
- **Hosting** is GitHub Pages: no server, no database, no tracking, no running costs.

## My role

I designed the app around how I actually study: the review piles, the order things are read aloud in, reading the grammatical case, and syncing from my own doc rather than retyping it. I wrote the requirements and tested every version on my phone and laptop. I asked for each change and reviewed the result. The code was written with an AI coding assistant (Claude).

## Run it locally

```bash
python3 -m http.server   # then open http://localhost:8000
```

To rebuild the data from a Markdown export of the doc: `python3 tools/parse.py doc.md data.json`.
To sync right away on GitHub: **Actions → Sync from Google Doc → Run workflow**.
