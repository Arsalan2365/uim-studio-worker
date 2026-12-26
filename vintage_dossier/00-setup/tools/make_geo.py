#!/usr/bin/env python3
"""make_geo.py <out.json> --globe-borders "Argentina,Chile,United Kingdom" --detail "Argentina,Falkland Islands" --box lon0,lat0,lon1,lat1
             [--maps 01-assets/maps] [--hist 01-assets/maps/world_1938.geojson]
Writes the compact geo pack a video imports (see the example World.tsx):
  land      : world land for the globe (50m, thinned)            -> Globe land=
  countries : named countries (50m) for globe borders/highlights   -> InkHighlight d={g.path(C("X"))}
  detail    : named countries (10m) clipped to --box for flat charts -> geoMercator().fitExtent(...)
With --hist, 'countries' come from a historical basemap (property NAME) instead of Natural Earth (borders of that year)."""
import json, argparse, os
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--globe-borders', default=''); ap.add_argument('--detail', default='')
ap.add_argument('--box', default='-180,-90,180,90'); ap.add_argument('--maps', default='01-assets/maps'); ap.add_argument('--hist'); a = ap.parse_args()
def rnd(g, nd):
    def r(c): return [round(c[0], nd), round(c[1], nd)] if isinstance(c[0], (int, float)) else [r(x) for x in c]
    return {'type': g['type'], 'coordinates': r(g['coordinates'])}
def thin(g, step):
    ring = lambda rg: rg if len(rg) < 40 else rg[::step] + [rg[-1]]
    if g['type'] == 'Polygon': return {'type': 'Polygon', 'coordinates': [ring(x) for x in g['coordinates']]}
    return {'type': 'MultiPolygon', 'coordinates': [[ring(x) for x in p] for p in g['coordinates']]}
land = json.load(open(f'{a.maps}/ne_50m_land.geojson'))
out = {'land': {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': rnd(thin(f['geometry'], 2), 2)} for f in land['features'] if f['geometry']]}, 'countries': {}, 'detail': {}}
want = [x.strip() for x in a.globe_borders.split(',') if x.strip()]
if a.hist:
    for f in json.load(open(a.hist))['features']:
        n = (f.get('properties') or {}).get('NAME')
        if n in want and f.get('geometry'): out['countries'][n] = {'type': 'Feature', 'properties': {'name': n}, 'geometry': rnd(f['geometry'], 2)}
else:
    for f in json.load(open(f'{a.maps}/ne_50m_admin_0_countries.geojson'))['features']:
        n = f['properties']['ADMIN']
        if n in want: out['countries'][n] = {'type': 'Feature', 'properties': {'name': n}, 'geometry': rnd(f['geometry'], 2)}
lo0, la0, lo1, la1 = map(float, a.box.split(',')); dw = [x.strip() for x in a.detail.split(',') if x.strip()]
if dw:
    for f in json.load(open(f'{a.maps}/ne_10m_admin_0_countries.geojson'))['features']:
        n = f['properties']['ADMIN']
        if n not in dw: continue
        g = f['geometry']; polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
        keep = [p for p in polys if not (max(c[0] for c in p[0]) < lo0 or min(c[0] for c in p[0]) > lo1 or max(c[1] for c in p[0]) < la0 or min(c[1] for c in p[0]) > la1)]
        out['detail'][n] = {'type': 'Feature', 'properties': {'name': n}, 'geometry': rnd({'type': 'MultiPolygon', 'coordinates': keep}, 3)}
missing = [n for n in want if n not in out['countries']] + [n for n in dw if n not in out['detail']]
json.dump(out, open(a.out, 'w'), separators=(',', ':'))
print(f'geo ok {os.path.getsize(a.out) / 1e6:.2f} MB | countries {sorted(out["countries"])} | detail {sorted(out["detail"])}' + (f' | NOT FOUND {missing}' if missing else ''))
