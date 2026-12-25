"""1-Frame Live Benchmark: Blender Headless Workbench (MATCAP+Shadow+Cavity+DOF) + Compositor (FOG_GLOW+Vignette) on CPU."""
import math
import os
import time
import bpy

# Clear default scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Render settings
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.fps = 15
scene.render.image_settings.file_format = "PNG"

# World background (dark MagnatesMedia slate)
world = bpy.data.worlds.new("DocWorld")
scene.world = world
scene.display.shading.background_type = "VIEWPORT"
scene.display.shading.background_color = (0.039, 0.051, 0.078)  # #0A0D14

# Workbench Studio shading
sh = scene.display.shading
sh.light = "MATCAP"
try:
    sh.studio_light = "metal_anisotropic.exr"
except Exception:
    pass
sh.color_type = "MATERIAL"
sh.show_shadows = True
sh.shadow_intensity = 0.65
sh.show_cavity = True
sh.cavity_type = "BOTH"
sh.cavity_ridge_factor = 1.5
sh.cavity_valley_factor = 1.5
sh.show_specular_highlight = True
sh.show_object_outline = False

# Helper: material
def make_mat(name, rgba, metallic=0.6, roughness=0.28):
    m = bpy.data.materials.new(name)
    m.diffuse_color = rgba
    m.metallic = metallic
    m.roughness = roughness
    return m

m_dark = make_mat("DarkSlab", (0.08, 0.11, 0.16, 1.0), 0.75, 0.25)
m_gold = make_mat("GoldAccent", (0.98, 0.72, 0.22, 1.0), 0.90, 0.18)
m_cyan = make_mat("CyanGlow", (0.18, 0.88, 1.00, 1.0), 0.20, 0.10)
m_red  = make_mat("CrimsonAlert", (0.96, 0.22, 0.22, 1.0), 0.25, 0.15)
m_hero = make_mat("HeroSteel", (0.72, 0.78, 0.86, 1.0), 0.92, 0.20)

# 1. Floor pedestal base
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=4.2, depth=0.35, location=(0, 0, -0.18))
base = bpy.context.active_object
base.data.materials.append(m_dark)

# 2. Concentric stepped rings
for r, z, mat in [(3.6, 0.04, m_cyan), (2.7, 0.08, m_gold), (1.8, 0.12, m_dark)]:
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.045, major_segments=72, minor_segments=16, location=(0, 0, z))
    ring = bpy.context.active_object
    ring.data.materials.append(mat)

# 3. Documentary data bar chart rising in 3D behind hero
heights = [1.1, 1.7, 1.35, 2.35, 2.95, 3.6]
for i, h in enumerate(heights):
    x = -2.2 + i * 0.88
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, 1.6, h / 2.0))
    bar = bpy.context.active_object
    bar.scale = (0.28, 0.28, h / 2.0)
    bar.data.materials.append(m_red if i == len(heights) - 1 else (m_cyan if i % 2 == 0 else m_gold))

# 4. Hero center obelisk / monument + beveled frame
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.1, 1.35))
ob = bpy.context.active_object
ob.scale = (0.65, 0.65, 1.35)
ob.rotation_euler = (0, 0, math.radians(28))
ob.data.materials.append(m_hero)

# 5. Orbiting marker spheres
for i in range(5):
    ang = math.radians(i * 72 + 18)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(math.cos(ang) * 2.7, math.sin(ang) * 2.7, 0.55 + 0.35 * (i % 3)))
    sp = bpy.context.active_object
    sp.data.materials.append(m_gold if i % 2 == 0 else m_cyan)

# 6. Bold 3D title text
bpy.ops.object.text_add(location=(-2.85, -1.5, 0.45), rotation=(math.radians(78), 0, math.radians(12)))
txt = bpy.context.active_object
txt.data.body = "MARIANA  10,984 M"
txt.data.size = 0.62
txt.data.extrude = 0.08
txt.data.bevel_depth = 0.015
txt.data.materials.append(m_cyan)

# Camera (dramatic low-angle crane shot + DOF)
cam_data = bpy.data.cameras.new("DocCam")
cam_data.lens = 38
cam_data.dof.use_dof = True
cam_data.dof.focus_object = ob
cam_data.dof.aperture_fstop = 2.8
cam = bpy.data.objects.new("DocCam", cam_data)
bpy.context.collection.objects.link(cam)
scene.camera = cam
cam.location = (5.4, -6.2, 2.75)
direction = ob.location - cam.location
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

# 1) Measure PURE Workbench render first
raw_path = "/tmp/wb_raw_frame.png"
scene.render.filepath = raw_path
t0 = time.time()
bpy.ops.render.render(write_still=True)
t_raw = time.time() - t0
print(f"BENCHMARK_RAW engine=BLENDER_WORKBENCH res=1920x1080 elapsed_sec={t_raw:.3f} bytes={os.path.getsize(raw_path)}")

# 2) Compositor post-processing (Blender 5.0 compositing_node_group + legacy fallback)
comp_ok = False
try:
    if hasattr(scene, "compositing_node_group"):
        tree = bpy.data.node_groups.new("DocComp", "CompositorNodeTree")
        scene.compositing_node_group = tree
        if hasattr(tree, "interface"):
            tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = tree.nodes.new("CompositorNodeRLayers")
        glare = tree.nodes.new("CompositorNodeGlare")
        for attr, val in [("glare_type", "FOG_GLOW"), ("quality", "MEDIUM"), ("threshold", 0.65), ("size", 7), ("mix", 0.25)]:
            if hasattr(glare, attr):
                setattr(glare, attr, val)
        if "Type" in glare.inputs:
            try:
                glare.inputs["Type"].default_value = "Fog Glow"
            except Exception:
                pass
        if "Threshold" in glare.inputs:
            try:
                glare.inputs["Threshold"].default_value = 0.65
            except Exception:
                pass
        out_node = tree.nodes.new("NodeGroupOutput")
        tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
        tree.links.new(glare.outputs["Image"], out_node.inputs[0])
        comp_ok = True
    elif hasattr(scene, "node_tree") and scene.node_tree is not None:
        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        rl = tree.nodes.new("CompositorNodeRLayers")
        glare = tree.nodes.new("CompositorNodeGlare")
        glare.glare_type = "FOG_GLOW"
        glare.threshold = 0.65
        comp = tree.nodes.new("CompositorNodeComposite")
        tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
        tree.links.new(glare.outputs["Image"], comp.inputs["Image"])
        comp_ok = True
except Exception as e:
    print(f"COMP_SETUP_WARN: {type(e).__name__}: {e}")

out_path = "/tmp/wb_bench_frame.png"
scene.render.filepath = out_path
t1 = time.time()
bpy.ops.render.render(write_still=True)
t_comp = time.time() - t1
print(f"BENCHMARK_COMP comp_ok={comp_ok} res=1920x1080 elapsed_sec={t_comp:.3f} bytes={os.path.getsize(out_path)}")
