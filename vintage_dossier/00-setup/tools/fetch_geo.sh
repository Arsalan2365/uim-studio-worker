#!/usr/bin/env bash
# usage: bash fetch_geo.sh [outdir=01-assets/maps] -> Natural Earth (public domain) modern borders: 50m land, 50m countries, 10m countries.
# Modern borders are right for topics after 1991 or regions whose borders did not change; otherwise use fetch_basemap.sh <year>.
set -e; O="${1:-01-assets/maps}"; mkdir -p "$O"; B=https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson
for f in ne_50m_land ne_50m_admin_0_countries ne_10m_admin_0_countries; do [ -s "$O/$f.geojson" ] || curl -sSL -m 180 -o "$O/$f.geojson" "$B/$f.geojson"; done
ls -la "$O" | grep geojson
