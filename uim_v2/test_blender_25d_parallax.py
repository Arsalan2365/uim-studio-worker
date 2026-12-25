"""UniverseInMinute v2.5 — Live 6s Blender 5.0 2.5D Parallax Engine Benchmark (CPU-Optimized).

Renders real multi-plane Z-depth documentary composition inside Blender Workbench
with textured archival image planes, extruded 3D title/metrics, real curved camera
dolly + orbit + DOF, ZERO slow Blender Compositor (post-glow/vignette/grain run in FFmpeg).
"""
import math
import os
import sys
import time
import urllib.request
import bpy

OUT_DIR = "/tmp/b25d_frames"
ASSET_DIR = "/tmp/b25d_assets"
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(ASSET_DIR, exist_ok=True)

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"

def download(url: str, dest: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = r.read()
    with open(dest, "wb") as f:
        f.write(data)
    return dest

# Fetch 2 real verified Wikimedia archival images (zero hardcoded local files!)
BG_URL = "https://upload.wikimedia.org/wikipedia/commons/1/1b/Marianatrenchmap.png"
CARD_URL = "https://upload.wikimedia.org/wikipedia/commons/3/36/Bathyscaphe_Trieste.jpg"

bg_path = download(BG_URL, os.path.join(ASSET_DIR, "bg_map.png"))
card_path = download(CARD_URL, os.path.join(ASSET_DIR, "hero_trieste.jpg"))
print(f"ASSETS_OK bg={os.path.getsize(bg_path)}B card={os.path.getsize(card_path)}B")

# Clean scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Fast CPU-optimized Workbench settings (720p @ 12 FPS -> FFmpeg upscale 1080p @ 24 FPS)
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.fps = 12
scene.frame_start = 1
scene.frame_end = 72  # 6.0 seconds @ 12 FPS
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 92
scene.render.filepath = os.path.join(OUT_DIR, "f_")

# Dark cinematic background (#0A0D14)
sh = scene.display.shading
sh.background_type = "VIEWPORT"
sh.background_color = (0.039, 0.051, 0.078)
sh.light = "MATCAP"
try:
    sh.studio_light = "metal_anisotropic.exr"
except Exception:
    pass
# TEXTURE color_type shows real archival photo textures + MatCap rim lighting!
sh.color_type = "TEXTURE"
sh.show_shadows = True
sh.shadow_intensity = 0.50
sh.show_cavity = True
sh.cavity_type = "BOTH"
sh.cavity_ridge_factor = 1.2
sh.cavity_valley_factor = 1.2
sh.show_specular_highlight = True

def make_textured_plane(name: str, img_path: str, width: float, height: float, location, rot_deg=(90, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=location, rotation=[math.radians(a) for a in rot_deg])
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (width, height, 1.0)
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(img_path, check_existing=True)
    tex.image = img
    if bsdf:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    obj.data.materials.append(mat)
    return obj

def make_solid_mat(name: str, rgba, metallic=0.8, roughness=0.2):
    m = bpy.data.materials.new(name)
    m.diffuse_color = rgba
    m.metallic = metallic
    m.roughness = roughness
    return m

# Plane 1 (Deep Background Z = +4.2m) — real Mariana Trench bathymetry map
bg_plane = make_textured_plane("BG_Map", bg_path, width=16.5, height=9.3, location=(0.0, 4.2, 0.2), rot_deg=(90, 0, 0))

# Plane 2 (Mid-ground frame + Archival Hero Card at Y = 0.8m)
# Dark steel backing bezel
m_bezel = make_solid_mat("SteelBezel", (0.07, 0.09, 0.14, 1.0), 0.9, 0.2)
m_cyan  = make_solid_mat("CyanEdge", (0.18, 0.88, 1.00, 1.0), 0.2, 0.1)
m_amber = make_solid_mat("AmberGold", (1.00, 0.72, 0.20, 1.0), 0.8, 0.15)

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.65, 0.88, 0.15), rotation=(0, math.radians(2.0), math.radians(-8.0)))
bezel = bpy.context.active_object
bezel.scale = (2.72, 0.06, 1.82)
bezel.data.materials.append(m_bezel)

hero_card = make_textured_plane("Hero_Trieste", card_path, width=5.15, height=3.40, location=(-0.68, 0.76, 0.15), rot_deg=(90, 0, -8))
hero_card.scale = (5.15, 3.40, 1.0)

# Glowing cyan border bar under hero card
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.68, 0.72, -1.58), rotation=(0, math.radians(2.0), math.radians(-8.0)))
accent_bar = bpy.context.active_object
accent_bar.scale = (2.62, 0.04, 0.045)
accent_bar.data.materials.append(m_cyan)

# Plane 3 (Right-side extruded 3D stat monument at Y = -0.25m)
bpy.ops.object.text_add(location=(1.85, -0.25, 0.55), rotation=(math.radians(90), 0, math.radians(8)))
t_num = bpy.context.active_object
t_num.data.body = "10,984 M"
t_num.data.size = 0.86
t_num.data.extrude = 0.09
t_num.data.bevel_depth = 0.015
t_num.data.materials.append(m_amber)

bpy.ops.object.text_add(location=(1.90, -0.22, -0.10), rotation=(math.radians(90), 0, math.radians(8)))
t_sub = bpy.context.active_object
t_sub.data.body = "CHALLENGER DEEP"
t_sub.data.size = 0.34
t_sub.data.extrude = 0.03
t_sub.data.materials.append(m_cyan)

bpy.ops.object.text_add(location=(1.90, -0.22, -0.58), rotation=(math.radians(90), 0, math.radians(8)))
t_yr = bpy.context.active_object
t_yr.data.body = "US NAVY TRIESTE • 1960"
t_yr.data.size = 0.22
t_yr.data.extrude = 0.02
t_yr.data.materials.append(m_bezel)

# Subtle rising 3D floating depth spheres (foreground + midground parallax cues!)
motes = [
    (-3.2, -1.2, -0.9, 0.14, m_cyan),
    (-1.9, -2.0, 1.35, 0.11, m_amber),
    (0.8, -1.8, -1.15, 0.10, m_cyan),
    (3.4, -0.8, 1.45, 0.16, m_amber),
    (2.6, 1.8, -1.3, 0.22, m_cyan),
]
for i, (mx, my, mz, mr, mm) in enumerate(motes):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=mr, location=(mx, my, mz))
    sp = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    sp.data.materials.append(mm)
    sp.keyframe_insert(data_path="location", frame=1)
    sp.location = (mx + (0.28 if i % 2 == 0 else -0.22), my, mz + 0.55)
    sp.keyframe_insert(data_path="location", frame=72)

# Subtle gentle float animation on hero bezel + text
for obj, dz in [(hero_card, 0.18), (bezel, 0.18), (accent_bar, 0.18), (t_num, 0.26)]:
    obj.keyframe_insert(data_path="location", frame=1)
    obj.location.z += dz
    obj.keyframe_insert(data_path="location", frame=72)

# Camera (50mm cinema lens + real DOF focused on Hero Card + smooth Bezier crane orbit!)
cam_data = bpy.data.cameras.new("Cam25D")
cam_data.lens = 42
cam_data.dof.use_dof = True
cam_data.dof.focus_object = hero_card
cam_data.dof.aperture_fstop = 4.0
cam = bpy.data.objects.new("Cam25D", cam_data)
bpy.context.collection.objects.link(cam)
scene.camera = cam

# Target empty for rock-steady cinematic aim
target = bpy.data.objects.new("AimTarget", None)
target.location = (0.35, 0.65, 0.12)
bpy.context.collection.objects.link(target)
track = cam.constraints.new(type="TRACK_TO")
track.target = target
track.track_axis = "TRACK_NEGATIVE_Z"
track.up_axis = "UP_Y"

# Start -> Mid -> End curved parallax dolly + orbit
cam.location = (-2.6, -7.8, 0.85)
cam.keyframe_insert(data_path="location", frame=1)
cam.location = (0.35, -6.9, 0.35)
cam.keyframe_insert(data_path="location", frame=36)
cam.location = (2.15, -6.2, 0.10)
cam.keyframe_insert(data_path="location", frame=72)

t0 = time.time()
bpy.ops.render.render(animation=True)
elapsed = time.time() - t0
print(f"B25D_RENDER_DONE frames=72 res=1280x720 fps=12 total_sec={elapsed:.2f} sec_per_frame={elapsed/72:.3f}")
