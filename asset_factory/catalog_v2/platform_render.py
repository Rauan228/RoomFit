"""Catalog v2 -> platform: orthographic top views per material variant + coordinate pass.

    GPU=1 asset_factory/catalog_v2/run_blender.sh -b -P asset_factory/catalog_v2/platform_render.py -- <jobs.json>

jobs.json: [{"glb": plain copy (no meshopt), "dest": version folder, "variants": [{id, color, roughness}]}]
Writes, per job, the files asset_factory/validation.py reads:
  2d/<variant>/top_view_1024.png   transparent, image top = back of the model
  validation/coordinates.png       world X/Z encoded in R/G (mirror/axis check)
  render-info.json                 orthographic frame size per variant
Same camera framing and coordinate encoding as asset_factory/blender_photo_import.py.
"""
import json
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

DEVICE = os.environ.get("ROOMFIT_CYCLES_DEVICE", "OPTIX")


def linear(hex_color):
    def channel(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(channel(int(hex_color[i:i + 2], 16) / 255) for i in (1, 3, 5))


def setup():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = DEVICE
        prefs.get_devices()
        for device in prefs.devices:
            device.use = device.type == DEVICE
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    world = bpy.data.worlds.new("platform")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.4
    scene.world = world
    return scene


def clear():
    for collection in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.lights, bpy.data.cameras):
        for block in list(collection):
            collection.remove(block)


def primary_materials():
    return [m for m in bpy.data.materials if m.get("slot") == "primary" or m.name == "primary"]


def colour_socket(material):
    """The socket that carries baseColorFactor: the multiply input feeding Base Color, or Base Color itself."""
    tree = material.node_tree
    bsdf = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return None, None
    base = bsdf.inputs["Base Color"]
    if not base.is_linked:
        return base, bsdf
    source = base.links[0].from_node
    if source.type == "MIX" and getattr(source, "data_type", "") == "RGBA" and source.blend_type == "MULTIPLY":
        free = [s for s in source.inputs if s.type == "RGBA" and not s.is_linked]
        if free:
            return free[0], bsdf
    if source.type == "MIX_RGB" and source.blend_type == "MULTIPLY":
        free = [s for s in source.inputs[1:] if not s.is_linked]
        if free:
            return free[0], bsdf
    # texture straight into Base Color (factor 1): add the multiply the importer omitted
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1
    tree.links.new(source.outputs[base.links[0].from_socket.name], mix.inputs[6])
    tree.links.new(mix.outputs[2], base)
    return mix.inputs[7], bsdf


def apply_variant(variant):
    for material in primary_materials():
        socket, bsdf = colour_socket(material)
        if socket is None:
            continue
        socket.default_value = (*linear(variant["color"]), 1)
        roughness = bsdf.inputs["Roughness"]
        if not roughness.is_linked:
            roughness.default_value = variant["roughness"]


def coordinate_material(size):
    material = bpy.data.materials.new("coordinates")
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    geometry = nodes.new("ShaderNodeNewGeometry")
    separate = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geometry.outputs["Position"], separate.inputs["Vector"])
    combine = nodes.new("ShaderNodeCombineXYZ")
    for axis, factor in (("X", 1 / size.x), ("Y", -1 / size.y)):
        multiply = nodes.new("ShaderNodeMath")
        multiply.operation = "MULTIPLY_ADD"
        multiply.inputs[1].default_value = factor
        multiply.inputs[2].default_value = 0.5
        links.new(separate.outputs[axis], multiply.inputs[0])
        links.new(multiply.outputs[0], combine.inputs[axis])
    emission = nodes.new("ShaderNodeEmission")
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(combine.outputs["Vector"], emission.inputs["Color"])
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return material


def render(job, scene):
    clear()
    bpy.ops.import_scene.gltf(filepath=job["glb"])
    meshes = [o for o in scene.objects if o.type == "MESH"]
    points = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    low = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    size = high - low
    span = max(size)
    for location, energy in [((span, -span, span * 2), 90), ((-span, span, span * 1.5), 55)]:
        bpy.ops.object.light_add(type="AREA", location=location)
        light = bpy.context.object
        light.data.energy = energy * span * span
        light.data.shape = "DISK"
        light.data.size = span * 1.5
        light.rotation_euler = (Vector((0, 0, size.z * 0.4)) - light.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add(location=(0, 0, high.z + span * 2))
    camera = bpy.context.object
    camera.data.type = "ORTHO"
    camera.rotation_euler = (0, 0, 0)
    camera.data.ortho_scale = max(size.x, size.y) * 1.008
    camera.data.clip_end = span * 6 + 10
    scene.camera = camera
    scene.render.resolution_x = max(1, round(1024 * size.x / max(size.x, size.y)))
    scene.render.resolution_y = max(1, round(1024 * size.y / max(size.x, size.y)))
    frame = camera.data.view_frame(scene=scene)
    frame_mm = dict(
        frame_width_mm=(max(v.x for v in frame) - min(v.x for v in frame)) * 1000,
        frame_depth_mm=(max(v.y for v in frame) - min(v.y for v in frame)) * 1000,
    )
    dest = Path(job["dest"])
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.filter_size = 1.5
    scene.render.dither_intensity = 1
    for variant in job["variants"]:
        apply_variant(variant)
        scene.render.filepath = str(dest / "2d" / variant["id"] / "top_view_1024.png")
        bpy.ops.render.render(write_still=True)
    scene.view_layers[0].material_override = coordinate_material(size)
    scene.view_settings.view_transform = "Standard"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.filter_size = 0.01
    scene.render.dither_intensity = 0
    scene.render.filepath = str(dest / "validation/coordinates.png")
    bpy.ops.render.render(write_still=True)
    scene.view_layers[0].material_override = None
    (dest / "render-info.json").write_text(json.dumps({v["id"]: frame_mm for v in job["variants"]}), encoding="utf-8")
    print("rendered", dest, flush=True)


def main():
    jobs = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
    scene = setup()
    for job in jobs:
        render(job, scene)


if __name__ == "__main__":
    main()
