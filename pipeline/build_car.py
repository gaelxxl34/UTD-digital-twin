import math
from pathlib import Path

import bpy


ROOT = Path(__file__).resolve().parent.parent
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)


def material(name, color, metallic=0.0, roughness=0.5):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, 1)
    result.use_nodes = True
    shader = result.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    return result


paint = material("Paint", (0.8, 0.8, 0.8), 0.4, 0.27)
glass = material("Glass", (0.025, 0.045, 0.065), 0.15, 0.22)
rubber = material("Rubber", (0.025, 0.025, 0.025), 0, 0.9)
metal = material("Wheel metal", (0.4, 0.42, 0.44), 0.65, 0.3)
headlight = material("Headlights", (0.95, 0.95, 0.85), 0.1, 0.3)
taillight = material("Tail lights", (0.65, 0.015, 0.01), 0.1, 0.3)


def box(name, location, size, surface, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(surface)
    if bevel:
        mod = obj.modifiers.new("Rounded edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return obj


box("Body", (0, 0, 0.70), (4.4, 1.84, 0.64), paint, 0.18)
box("Lower trim", (0, 0, 0.39), (4.1, 1.83, 0.15), rubber, 0.05)

vertices = [(-1.35, -0.78, 0.99), (1.15, -0.78, 0.99), (1.15, 0.78, 0.99), (-1.35, 0.78, 0.99),
            (-0.85, -0.68, 1.58), (0.52, -0.68, 1.58), (0.52, 0.68, 1.58), (-0.85, 0.68, 1.58)]
faces = [(0, 1, 2, 3), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0), (4, 7, 6, 5)]
mesh = bpy.data.meshes.new("Cabin")
mesh.from_pydata(vertices, [], [tuple(reversed(face)) for face in faces])
mesh.update()
obj = bpy.data.objects.new("Cabin glazing", mesh)
bpy.context.collection.objects.link(obj)
obj.data.materials.append(glass)
box("Roof", (-0.17, 0, 1.59), (1.52, 1.42, 0.09), paint, 0.04)

for x in (-1.4, 1.4):
    for y in (-0.92, 0.92):
        for radius, depth, surface, name in ((0.34, 0.24, rubber, "Tire"), (0.19, 0.25, metal, "Hub")):
            bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=radius, depth=depth, location=(x, y, 0.34), rotation=(math.pi / 2, 0, 0))
            bpy.context.object.name = name
            bpy.context.object.data.materials.append(surface)

for y in (-0.63, 0.63):
    box("Headlight", (2.18, y, 0.79), (0.06, 0.38, 0.14), headlight, 0.02)
    box("Tail light", (-2.18, y, 0.80), (0.06, 0.38, 0.14), taillight, 0.02)

bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "pipeline" / "car.blend"))
bpy.ops.export_scene.gltf(filepath=str(ROOT / "site" / "car.glb"), export_format="GLB")