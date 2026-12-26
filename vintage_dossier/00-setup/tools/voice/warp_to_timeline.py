#!/usr/bin/env python3
"""warp_to_timeline.py new.wav new_words.json old_words.json out.wav [--anchors w1,w2#2,...] [--breaks w1,w2]
Re-time a NEW voice take onto an EXISTING video timeline (old word timings) without touching the visuals.
Anchor words are locked to their old start times; between anchors the extra/missing time goes into pauses first,
speech tempo changes only when needed (clamped 0.8-1.25). One smooth rubberband --timemap pass (R3 engine, no cuts)."""
import json, sys, subprocess, os, numpy as np
new_wav, nw, ow, out = sys.argv[1:5]
anch = sys.argv[sys.argv.index('--anchors') + 1].split(',') if '--anchors' in sys.argv else None
breaks = set(sys.argv[sys.argv.index('--breaks') + 1].lower().split(',')) if '--breaks' in sys.argv else set()  # words after which a pause may be inserted
SR = 48000
new = json.load(open(nw)); old = json.load(open(ow))
def norm(ws):  # old take had H M S as three words
    o = []; i = 0
    while i < len(ws):
        if ws[i]['word'] == 'H' and i + 2 < len(ws) and ws[i + 1]['word'] == 'M': o.append({'word': 'HMS', 'start': ws[i]['start'], 'end': ws[i + 2]['end']}); i += 3
        else: o.append(ws[i]); i += 1
    return o
old = norm(old); assert len(old) == len(new), (len(old), len(new))
# stage 1: physically insert silence after break words whose following gap is tiny (a timemap cannot create time from nothing)
import wave
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', new_wav, '-ar', str(SR), '-ac', '1', '-f', 's16le', '-'], capture_output=True).stdout
x = np.frombuffer(raw, np.int16).astype(np.float32); INS = 0.7; parts = []; last = 0; shift = 0.0; inserted = []
for i, w in enumerate(new[:-1]):
    if w['word'].lower().strip('.,') in breaks and new[i + 1]['start'] - w['end'] < 0.15:
        cut = int(((w['end'] + new[i + 1]['start']) / 2 - shift) * SR); f = int(0.006 * SR)
        seg = x[last:cut].copy(); seg[-f:] *= np.linspace(1, 0, f); parts.append(seg); parts.append(np.zeros(int(INS * SR), np.float32))
        nxt = x[cut:cut + f].copy(); last = cut
        x[cut:cut + f] *= np.linspace(0, 1, f)
        inserted.append(w['end'])
        for w2 in new[i + 1:]: w2['start'] += INS; w2['end'] += INS
        shift += INS
parts.append(x[last:]); x = np.concatenate(parts)
ins_wav = os.path.splitext(out)[0] + '.ins.wav'; wf = wave.open(ins_wav, 'wb'); wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(x.clip(-32768, 32767).astype(np.int16).tobytes()); wf.close()
new_wav = ins_wav
def idx(tag):
    w, _, k = tag.partition('#'); k = int(k or 1); c = 0
    for i, x in enumerate(old):
        if x['word'].lower() == w.lower():
            c += 1
            if c == k: return i
    raise SystemExit('anchor not found ' + tag)
A = sorted(set([0] + [idx(a) for a in anch])) if anch else list(range(len(old)))
keys = [(new[0]['start'], old[0]['start'])]
def segment(i0, i1, last=False):
    sa = new[i0]['start']; sb = new[i1]['start'] if not last else new[-1]['end']
    ta = old[i0]['start']; tb = old[i1]['start'] if not last else old[-1]['end']
    words = new[i0:i1] if not last else new[i0:]
    chunks = []  # merge words into speech chunks separated by gaps >= 0.08
    brk = False
    for w in words:
        if chunks and not brk and w['start'] - chunks[-1][1] < 0.08: chunks[-1][1] = max(chunks[-1][1], w['end'])
        else: chunks.append([w['start'], w['end']])
        brk = w['word'].lower().strip('.,') in breaks
    chunks[-1][1] = min(chunks[-1][1], sb)
    gaps = [(chunks[k][1], chunks[k + 1][0]) for k in range(len(chunks) - 1)] + ([] if last else [(chunks[-1][1], sb)])
    S = sum(b - a for a, b in chunks); G = [b - a for a, b in gaps]; L = tb - ta
    gmin = [0.04 if any(abs(a - e) < 0.02 for e in inserted) else min(g, 0.16) for (a, b), g in zip(gaps, G)]; gmax = [g + 0.9 for g in G]
    if last: gmin = G; gmax = G; L = S + sum(G)
    r = 1.0; Gt = L - S
    if Gt < sum(gmin): r = (L - sum(gmin)) / S; newG = gmin
    elif Gt > sum(gmax) or not G: newG = gmax if G else []; r = (L - sum(newG)) / S
    else:
        extra = Gt - sum(G); wt = np.array(G) + 0.15; wt = wt / wt.sum(); newG = list(np.clip(np.array(G) + extra * wt, gmin, gmax))
        r = (L - sum(newG)) / S
    r = float(np.clip(r, 0.8, 1.25))
    t = ta; pts = []
    for k, (a, b) in enumerate(chunks):
        pts.append((a, t)); t += (b - a) * r; pts.append((b, t))
        if k < len(newG): t += newG[k]
    return pts, r
rs = []
for j in range(len(A)):
    last = j == len(A) - 1; pts, r = segment(A[j], A[j + 1] if not last else None, last); keys += pts; rs.append(round(r, 2))
keys.sort(); clean = [keys[0]]
for s, t in keys[1:]:
    if s > clean[-1][0] + 1e-3 and t > clean[-1][1] + 1e-3: clean.append((s, t))
dur = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', new_wav]))
tail = 0.6; clean.append((min(dur, clean[-1][0] + tail), clean[-1][1] + tail))
lead = clean[0]; pre = os.path.splitext(out)[0]
# shift so source start maps to target start: trim nothing, timemap handles it (prepend 0->0 if needed)
if lead[0] > 0 and lead[1] > 0: clean.insert(0, (0.0, max(0.0, lead[1] - lead[0]) if lead[1] >= lead[0] else 0.0))
open(pre + '.timemap', 'w').write('\n'.join(f'{int(round(s * SR))} {int(round(t * SR))}' for s, t in clean))
src48 = pre + '.src48.wav'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', new_wav, '-ar', str(SR), '-ac', '1', src48], check=True)
total = clean[-1][1]
subprocess.run(['rubberband', '-3', '--duration', f'{total:.4f}', '--timemap', pre + '.timemap', src48, out], check=True, capture_output=True)
os.remove(src48)
print('segments', len(A), 'speech ratios', rs, 'out', round(total, 3), 's')
