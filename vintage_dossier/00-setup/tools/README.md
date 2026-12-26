# Tools (run from the pack root unless noted)
| tool | what |
|---|---|
| voice/trim.py | shorten long pauses naturally, write voiceover-trimmed.wav/.mp3 |
| voice/align.py | word timestamps (pocketsphinx) -> words.json; spoken.json overrides |
| voice/warp_to_timeline.py | re-time a new voice onto an existing video's word timings (rubberband time map) |
| fetch_geo.sh / fetch_basemap.sh | Natural Earth modern borders / historical basemaps (year) |
| make_geo.py | compact geo pack for a video (globe land, countries, detailed chart shapes) |
| make_map.py | legacy flat map plate for kit.MapBase |
| make_textures.py / make_textures_pro.py | desk, paper, map plate, grain / big desk + fibre paper (new --seed per video) |
| make_sfx_studio.py | STUDIO SFX pack (48 kHz stereo) |
| sfx_prompts.json / import_sfx.py | prompts to generate a premium SFX library with an AI sound tool / import any SFX files into the pack format |
| mix_studio.py | studio mix: loudness placement, ducking, glue, -14 LUFS master, stems; prints placed/silent counts |
| mux.sh | muted render + mix -> master MP4 + share MP4 + loudness readout |
| stills.mjs | QA stills at given seconds (run from 00-setup/engine) |
| contact_sheets.py | tiled frames of a video for QA |
| render_long.sh | chunked, resumable muted render + mux for long videos |
| bench_render.sh / env_report.sh | speed benchmark / environment capabilities |
