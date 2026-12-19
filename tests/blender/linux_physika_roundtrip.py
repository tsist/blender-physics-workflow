"""Integration fixture for an installed, isolated Linux Blender extension."""
from pathlib import Path
import sys
import bpy
import importlib
import json

phase, directory = sys.argv[sys.argv.index("--") + 1:]
root = Path(directory).resolve()
addon = importlib.import_module("bl_ext.user_default.physics_nodes_workflow_addon")
assert bpy.app.version == (5, 3, 0) and sys.platform == "linux"
path = root / "tiny-world.blend"
if phase == "bake":
    assert not path.exists()
    cube = bpy.data.objects["Cube"]
    bpy.context.view_layer.objects.active = cube
    cube.location.z = 4
    bpy.ops.rigidbody.object_add()
    cube.rigid_body.collision_shape = "BOX"
    bpy.context.scene.rigidbody_world.point_cache.frame_step = 1
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {"FINISHED"}
elif phase == "inspect":
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {"FINISHED"}
else:
    raise ValueError(phase)

request = {"operation": phase, "target_object": "Cube", "preset_id": "native_physika",
           "parameters": {"frame_start": 1, "frame_end": 6}, "native_setup": {"world": "SCENE"}}
packet = addon.execute_request(request)
assert packet.get("ok"), packet
data = packet["workflow" if phase == "bake" else "inspection"]
assert data["recorded_bodies"] == 1 and data["cached_frames"] == data["recorded_frames"] == 6, data
assert data["observations"][0]["pose_sha256"] != data["observations"][1]["pose_sha256"], data
assert data["release_sha256"] == "c2f4bcfe7facbdb48817fb6c97edef5ef86c103b83b3c3da1b5d7cd25bec2425"
if phase == "bake":
    bpy.context.preferences.filepaths.save_version = 0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {"FINISHED"}
    (root / "reference.json").write_text(json.dumps(data))
else:
    assert data == json.loads((root / "reference.json").read_text())
print("LINUX_PHYSIKA_OK", phase, data["recorded_frames"], data["recorded_bodies"])
