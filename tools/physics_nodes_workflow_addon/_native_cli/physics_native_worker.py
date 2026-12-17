# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender-side native physics operations and independent delivery verification."""

import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
import traceback

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from physics_native import BUILD, require
from physics_native_resource import check_worker_gate
from protocol import Failure, atomic_json, digest, read_json


def open_scene(bpy, path):
    require(bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {"FINISHED"}
            and Path(bpy.data.filepath).samefile(path), f"Failed to open {path}", "VALIDATION_FAILED")
    bpy.context.preferences.filepaths.save_version = 0


def save_scene(bpy, path):
    from physics_nodes_workflow_addon.bridge import STATE, point_cache_path, resolved_point_cache

    # Blender remaps RNA paths when saving to a new location. Custom point-cache
    # certificates need the same remap because Blender treats them as plain JSON.
    if Path(bpy.data.filepath).parent != path.parent:
        for obj in bpy.context.scene.objects:
            state_json = obj.get(STATE)
            if not state_json:
                continue
            state = json.loads(state_json)
            if state.get("bridge_mode") == "CLOTH" and state.get("files"):
                state["files"] = {point_cache_path(resolved_point_cache(name), blend=path): files
                                  for name, files in state["files"].items()}
                obj[STATE] = json.dumps(state, sort_keys=True)
    require(bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=True) == {"FINISHED"} and path.is_file(),
            "Blender did not save the working copy", "IO_ERROR")


def execute(addon, core):
    result = addon.execute_request(core)
    if not result.get("ok"):
        error = result.get("error") or {}
        raise Failure(error.get("code", "WORKER_FAILED"), error.get("message", "Native physics add-on rejected the request"))
    return result


def mesh_hash(mesh):
    hash_bytes = hashlib.sha256()
    for vertex in mesh.vertices:
        hash_bytes.update(struct.pack("<3f", *vertex.co))
    for face in mesh.polygons:
        verts = tuple(face.vertices)
        hash_bytes.update(struct.pack(f"<{len(verts) + 1}I", len(verts), *verts))
    return hash_bytes.hexdigest()


def preserve(bpy, names):
    files = {}
    for name in names:
        obj = bpy.context.scene.objects.get(name)
        require(obj is not None and obj.type == "MESH", f"Preserved mesh not found: {name}", "NOT_FOUND")
        files[name] = {"sha256": mesh_hash(obj.data), "vertices": len(obj.data.vertices),
                       "mesh": obj.data.name, "matrix": [list(row) for row in obj.matrix_world]}
    return files


def run(bpy, addon, request, *, threads):
    from physics_nodes_workflow_addon import native_fluid

    core = request["core"]
    source = Path(request["input"])
    stage = Path(request["staging"]) if request["staging"] else None
    job = Path(request["job"])
    open_scene(bpy, source)
    preserved = preserve(bpy, request["preserve_objects"])
    if stage:
        native_fluid.assert_isolated_output(Path(request["output"]))
        native_fluid.assert_isolated_output(stage)
        require(not stage.exists(), "Private staging already exists", "CONFLICT")

    if stage:
        save_scene(bpy, stage)
    core = {**core, "bake_directory": str(job / "cache")}
    if stage and core["preset_id"] == "native_destruction":
        bpy.context.scene["pnw_fracture_input"] = bpy.path.relpath(str(source)) if source.drive == stage.drive else source.name
    result = execute(addon, core)
    result.pop("ok", None)
    require(preserve(bpy, request["preserve_objects"]) == preserved, "A preserved mesh changed", "VALIDATION_FAILED")
    result["preserved_objects"] = preserved
    if stage:
        save_scene(bpy, stage)
    return result



def verify(bpy, addon, request, *, threads):
    core = request["core"]
    stage = Path(request["staging"])
    previous = read_json(Path(request["job"]) / "run-result.json")["data"]
    open_scene(bpy, stage)
    inspection = execute(addon, {**core, "operation": "inspect"})["inspection"]
    require(inspection == previous["workflow"], "Saved native point-cache setup differs", "VALIDATION_FAILED")
    require(preserve(bpy, request["preserve_objects"]) == previous["preserved_objects"],
            "A saved hand edit changed after cold open", "VALIDATION_FAILED")
    from physics_nodes_workflow_addon.bridge import resolved_point_cache

    return {"sha256": digest(stage), "native_point_cache": inspection,
            "resolved_point_cache_files": {str(resolved_point_cache(name)): files
                                           for name, files in inspection.get("files", {}).items()}}


def main():
    request_file, phase, gate, limit, cpu_threads = sys.argv[sys.argv.index("--") + 1:]
    response_file = Path(request_file).parent / f"{phase}-result.json"
    try:
        threads = int(cpu_threads)
        observed = check_worker_gate(gate, int(limit), threads)
        import bpy

        request = read_json(request_file)
        version = tuple(bpy.app.version)
        build = bpy.app.build_hash.decode()
        require(version == (5, 3, 0) and build == BUILD and version == tuple(request["blender_version"])
                and build == request["blender_build"],
                "The running Blender differs from the selected host identity", "CONFLICT")
        directory = Path(request["module"])
        for name, sha in request["inventory"].items():
            require(digest(directory / name) == sha, f"Loaded add-on content differs: {name}", "CONFLICT")
        sys.pycache_prefix = str(Path(request["job"]) / "unused-bytecode")
        spec = importlib.util.spec_from_file_location("physics_nodes_workflow_addon", directory / "__init__.py",
                                                      submodule_search_locations=[str(directory)])
        addon = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = addon
        spec.loader.exec_module(addon)
        require(Path(addon.__file__).resolve().parent == directory.resolve(), "Wrong add-on loaded", "CONFLICT")
        addon.register()
        actions = {"run": run, "verify": verify}
        data = actions[phase](bpy, addon, request, threads=threads)
        data.update(blender_version=list(version), blender_build=build, worker_resource_guard=observed)
        atomic_json(response_file, {"ok": True, "data": data})
    except Exception as exc:
        traceback.print_exc()
        atomic_json(response_file, {"ok": False, "error": {
            "code": getattr(exc, "code", "WORKER_FAILED"),
            "message": getattr(exc, "message", str(exc)),
        }})
        raise SystemExit(1)


if __name__ == "__main__":
    main()
