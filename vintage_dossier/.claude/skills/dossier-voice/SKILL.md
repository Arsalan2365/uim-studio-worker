---
name: dossier-voice
description: Voiceover for Vintage Dossier PRO - the viewer either sends their own recording or asks Claude to make it with the platform's voice feature. Covers the Stage 5 recording instructions, making the voice when asked, Stage 6 intake (multi-part files, checks), trimming, forced alignment with spoken overrides, mismatch handling, and re-voicing an existing video without breaking sync (warp_to_timeline.py).
---
# Voice = the clock
The viewer decides: own recording (sections 1-3) or "you make it" (section 1b). Never make it unless they chose that.
## 1. Handoff (end of Stage 5, in the viewer's language)
- Give `script.md` + `script_spoken.txt` (numbers/symbols spelled as spoken: "1982" -> "nineteen eighty-two").
- Instructions: read `script_spoken.txt` EXACTLY, any voice/TTS tool or own voice; calm serious documentary narrator;
  steady pace ~150 words/min; short breath between sentences; no music/SFX/reverb under the voice; quiet room; export mp3/wav
  (44.1/48 kHz). One file best; if split: `vo_01.mp3`, `vo_02.mp3`... in script order.
## 1b. When the viewer says "you make it"
- Generate from `script_spoken.txt` with the platform's voice feature (e.g. Abacus voice / ElevenLabs) using the voice the
  viewer named; if none, suggest 3 and let them pick. Calm documentary delivery, ~150 words/min.
- Send it for approval; redo if asked. Save to `02-videos/<slug>/voice/`, note in STATUS.md "voiceover made by Claude
  (<tool>, <voice>)", then continue with section 3 (trim + align).
## 2. Intake (Stage 6, own recording)
- Save to `02-videos/<slug>/voice/`. Several parts -> convert each to 48 kHz mono wav, put a 0.35 s silence wav between them,
  list all in `list.txt` (`file 'vo_01.wav'` lines, in order) and join: `ffmpeg -f concat -safe 0 -i list.txt -c copy vo_full.wav`.
  One part -> `ffmpeg -i vo.mp3 -ar 48000 -ac 1 vo_full.wav`.
- Check with ffprobe: duration, sample rate, channels; loudness (`ebur128`); clipping (peak > -0.3 dBFS) and music/noise
  (silence floor above -45 dB) -> tell the viewer politely if a re-record would help.
- Duration vs script: words / (duration/60) should be 120-190 wpm; otherwise mention it (the video follows the voice anyway).
## 3. Trim + align
- `python3 00-setup/tools/voice/trim.py voice/vo_full.wav voice` (pauses < 0.2 s untouched, longer ones shortened naturally;
  leading/trailing trimmed) -> `voiceover-trimmed.wav/.mp3` (deliver the mp3 later for the viewer's music edit).
- `python3 00-setup/tools/voice/align.py voice/voiceover-trimmed.wav script_spoken.txt words.json` (pocketsphinx).
  UNKNOWN WORDS -> `spoken.json` beside the script; keys are case-sensitive as written: `{"Exocet":"exit set","Seventy-four":"seventy four"}`.
- MISMATCH (viewer changed/skipped words): compare the transcript order, edit `script_spoken.txt` to what was actually said
  (keep a note), re-align. Never force the visuals onto words that were not spoken.
- Verify: word count matches, silences sit between sentences, last word end ~ duration - tail.
- Visual events start on `round(word.start * 30)`; glides start 0.3-0.5 s before the word that needs the new place.
## 4. Re-voicing an existing video (the viewer sends a NEW voiceover for a finished video; visuals untouched)
`voice/warp_to_timeline.py new.wav new_words.json old_words.json out.wav --anchors "Argentina,islands,Eight,..." --breaks "seizes,seven"`
- Anchors = sync-critical words (lock to old times). Breaks = words after which a real pause may be inserted (a time map
  cannot create time from nothing). Extra time goes into pauses first; speech tempo stays ~1.0 (clamped 0.8-1.25).
- Re-align the output and print per-word offsets in frames; key words must be within +-4 frames; list any speech segment
  stretched > 8 % and fix with another break/anchor choice. Demo result: all key words +-3 frames, one 11 % stretch.
- Then re-mix (`mix_studio.py`) + `mux.sh` - no re-render needed.
