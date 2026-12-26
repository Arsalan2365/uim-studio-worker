---
name: dossier-script
description: Stages 1-5 of Vintage Dossier PRO - topic ideas with visual hooks, web research with sourced numbers, length menu, documentary narration script + spoken version, and the section storyboard (environment, editing device, moving objects, sound cue). Claude builds all visuals; real photos only when irreplaceable.
---
# Stage 1 - topics
10 ideas, format `N. Title (hook question) | era | why it hooks | signature visuals | map-friendly?`. Favour stories with
geography + vehicles + a decisive second + a number (they become globe/chart/illustration/data moments). Check `_ledger.md`.
# Stage 2 - research (`research.md`)
4-8 web searches; summary; timeline with lon/lat; people; places; numbers each with a source; disputed points with both
versions; markdown source list. Never invent numbers; if a figure is not confirmed, say "commonly cited" and flag it.
# Stage 3 - length
Menu from MASTER-PROMPT; give the render-time estimate.
# Stage 4 - script: SHOW IT IN THE CHAT as plain paragraphs (also save `script.md` + `script_spoken.txt`)
- Plain paragraphs only: no timestamps, headings, labels, brackets, notes or stage directions; nothing extra around it.
- Simple everyday English, short sentences, human storyteller voice - avoid AI phrasing ("delve", "tapestry", "testament",
  "unravel", "shrouded in mystery", "little did they know", "in a world where", em-dash flourishes).
- A proper, satisfying, meaningful ending that closes the story and leaves one thought.
- Cold open hook in the first 10 s (a date, a place, a decisive act). Short spoken sentences (8-16 words).
- Every sentence carries a concrete noun the screen can show: date (flap), place (globe/chart), number (counter/icon array),
  object (blueprint/document), vehicle (living illustration).
- Chapters every 45-120 s; last line lands on an image ("islands most of the world could not find on a map").
- `script_spoken.txt`: numbers and symbols spelled as spoken ("1982" -> "nineteen eighty-two", "HMS" stays "HMS").
- Word count +-5 % of the target (150 wpm).
# Stage 5 - storyboard (`storyboard.md`)
First choose THEME, MAIN MAP STYLE, OPENER and illustration scenes, all different from the previous video (`dossier-style`
VARIETY, `_ledger.md`). Then the table per section: `time | words | environment | editing device (#) | what moves | camera |
sound (the animation it belongs to)`.
- Living illustration in every chapter (~20-25 % runtime, see `dossier-illustration`). Map moment at least once per minute
  when geography matters. No two neighbouring sections with the same environment or device. Check `_ledger.md` and pick the
  least-used devices.
- Visual source policy: Claude builds everything (globes, charts, documents, blueprints, vehicles, cities, data). Mark the
  sections that show a REAL PERSON as `[PHOTO: full name]`; the list of those photos (file names + search queries) is given
  in Stage 7 (material check), after the voiceover. Never request any other material. Never fake a real person with AI.
- Photos (if any) are shown as `PaperCard` prints with tapes/red pen, never flat full-screen.
