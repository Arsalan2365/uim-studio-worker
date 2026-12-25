"""UniverseInMinute v2 — Module 4: 3D Extrusion Builders (rembg Cutout + MapLibre 3D Maps).

CPU-only, ₹0:
- `remove_bg_cutout(...)` uses `rembg` ONNX (`u2netp`) when available to produce transparent cutouts.
- `css_3d_extruded_cutout_html(...)` builds stacked Z-offset layers (`preserve-3d`) with brightness falloff & floor shadow.
- `maplibre_3d_config(...)` emits a real 3D `fill-extrusion` GeoJSON map block (never flat map images).
"""
from __future__ import annotations

import pathlib
from typing import Any


def remove_bg_cutout(src_path: pathlib.Path, out_png: pathlib.Path) -> bool:
    """Create transparent cutout PNG on CPU via rembg (`u2netp`); returns False cleanly if unavailable."""
    if not src_path.exists():
        return False
    try:
        from rembg import new_session, remove  # type: ignore
        session = new_session("u2netp")
        raw = src_path.read_bytes()
        cut = remove(raw, session=session)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        out_png.write_bytes(cut)
        return out_png.exists()
    except Exception:
        return False


def css_3d_extruded_cutout_html(img_src: str, alt: str = "", layers: int = 8, offset_px: float = 2.6) -> str:
    """Stacked CSS 3D extrusion so flat cutouts lift off the canvas with real physical thickness."""
    divs = []
    for i in range(layers, 0, -1):
        brightness = round(0.35 + (1.0 - i / (layers + 1)) * 0.55, 2)
        z = round(-i * offset_px, 1)
        divs.append(
            f'<img class="ext-layer" src="{img_src}" alt="" aria-hidden="true" '
            f'style="transform:translateZ({z}px);filter:brightness({brightness}) saturate(0.85);" />'
        )
    divs.append(f'<img class="ext-front" src="{img_src}" alt="{alt}" />')
    return (
        '<div class="ext-scene">'
        '<div class="ext-shadow"></div>'
        f'<div class="ext-stack">{"".join(divs)}</div>'
        '</div>'
    )


def maplibre_3d_layer_spec(geojson_feature_collection: dict[str, Any], accent_hex: str = "#f59e0b", height_m: int = 450000) -> dict[str, Any]:
    """Build real MapLibre GL JS `fill-extrusion` 3D map layer spec for tilted fly-to shots."""
    return {
        "type": "fill-extrusion",
        "source": {"type": "geojson", "data": geojson_feature_collection},
        "paint": {
            "fill-extrusion-color": accent_hex,
            "fill-extrusion-height": height_m,
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": 0.88,
        },
        "camera": {"pitch": 52, "bearing": -18, "zoom": 3.4},
    }
