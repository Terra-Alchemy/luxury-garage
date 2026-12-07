"""Records where objects were moved by hand in the open study, so the next build keeps them.

Run inside the open Blender (or through the MCP bridge) with the names to keep in NAMES, or with the objects
selected; their world matrices are merged into blender/placements.json, which aframe_study.py applies last.
"""
import json
import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ""
PATH = globals().get("PLACEMENTS_PATH") or os.path.join(HERE, "placements.json")
names = list(globals().get("NAMES") or [o.name for o in bpy.context.selected_objects])

data = {}
if os.path.exists(PATH):
    with open(PATH) as f:
        data = json.load(f)
for n in names:
    o = bpy.data.objects.get(n)
    if not o:
        print("no object", n)
        continue
    data[n] = [round(v, 6) for row in o.matrix_world for v in row]
    print("kept", n, [round(v, 3) for v in o.matrix_world.translation])
with open(PATH, "w") as f:
    json.dump(data, f, indent=1, sort_keys=True)
print("wrote", PATH, len(data), "placements")
