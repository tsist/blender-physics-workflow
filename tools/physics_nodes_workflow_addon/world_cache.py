"""Offline whole-world rigid baking. Keep native actions, settings and embedded point caches."""
from __future__ import annotations

import hashlib
import json
import math
import platform
from pathlib import Path
import re
import struct
import sys
import time

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from .contract import PHYSIKA_LOCK_SHA256, PHYSIKA_LINUX_LOCK_SHA256

STATE = "pnw_rigid_world_v1"


def load_engine():
    linux = sys.platform == "linux"
    if (sys.platform not in {"win32", "linux"} or platform.machine().lower() not in {"amd64", "x86_64"}
            or struct.calcsize("P") != 8 or bpy.app.version[:2] != (5, 3)):
        raise ValueError("Select the matching x64 Physika package and Blender 5.3")
    base = Path(__file__).resolve().parent
    lock = (base / ("physika-linux-lock.json" if linux else "physika-lock.json")).read_bytes()
    expected_lock = PHYSIKA_LINUX_LOCK_SHA256 if linux else PHYSIKA_LOCK_SHA256
    if hashlib.sha256(lock).hexdigest() != expected_lock:
        raise ValueError("Physika lock differs from the reviewed platform release")
    spec = json.loads(lock)
    vendor = base / "_physika"
    for name, expected in spec["files"].items():
        path = vendor / name
        if (not path.resolve().is_relative_to(base) or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected):
            raise ValueError(f"Damaged Physika resource {name}. Restore the packaged release; no automatic fallback.")
    from . import _physika as engine
    if Path(engine.__file__).resolve() != (vendor / "__init__.py").resolve():
        raise RuntimeError("Wrong Physika package loaded")
    return engine, spec


def check_cache(scene, cache, first, last):
    # Blender localizes the text but places the cached frame count before the byte size.
    match = re.search(r"[0-9]+(?:,[0-9]{3})*", cache.info)
    count = int(match[0].replace(",", "")) if match else None
    if (not cache.is_baked or cache.is_baking or cache.use_external or cache.use_disk_cache or cache.is_frame_skip
            or (cache.frame_start, cache.frame_end, cache.frame_step) != (first, last, 1)
            or (scene.frame_start, scene.frame_end) != (first, last) or count != last - first + 1):
        raise ValueError(f"Expected embedded rigid cache for frames {first}..{last}, got {cache.info}")
    return count


def cue_frames(objects, first, last):
    # Sample around animation keys and switches as well as endpoints. Bound dense actions.
    keys = set()
    for obj in objects:
        ad = obj.animation_data
        if not ad or not ad.action or not ad.action_slot:
            continue
        bag = action_get_channelbag_for_slot(ad.action, ad.action_slot)
        for curve in bag.fcurves if bag else ():
            for point in curve.keyframe_points:
                frame = round(point.co.x)
                if first <= frame <= last:
                    keys.update((frame - 1, frame, frame + 1))
    ordered = sorted(keys - {first, last, first - 1, last + 1, (first + last) // 2})
    return ordered if len(ordered) <= 24 else [ordered[i * (len(ordered)-1) // 23] for i in range(24)]


def observations(scene, objects, start, end):
    # Stream stable per-frame digests. A million Python hashes per object would dominate large shots.
    results = []
    pack = struct.Struct("<16f").pack
    for frame in (end, start, (start + end) // 2, *cue_frames(objects, start, end), end):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        digest = hashlib.sha256()
        lo, hi = math.inf, -math.inf
        for obj in objects:
            m = obj.evaluated_get(graph).matrix_world
            data = (*m[0], *m[1], *m[2], *m[3])
            if not all(map(math.isfinite, data)):
                raise ValueError(f"Non-finite rigid transform on {obj.name} at frame {frame}")
            digest.update(pack(*data))
            lo, hi = min(lo, data[11]), max(hi, data[11])
        results.append(dict(frame=frame, pose_sha256=digest.hexdigest(), min_z=lo, max_z=hi))
    if results[0] != results[-1]:
        raise RuntimeError("Changing rigid poses on repeated seek to end frame")
    scene.frame_set(start)
    return results


def execute(target, request):
    scene = bpy.context.scene
    world = scene.rigidbody_world
    if not world or not world.enabled or not world.collection:
        raise ValueError("An enabled, authored rigid body world is required")
    if abs(scene.unit_settings.scale_length - 1) > 1e-6:
        raise ValueError("World bake expects one metre per Blender unit")
    if scene.render.frame_map_old != scene.render.frame_map_new:
        raise ValueError("Rigid caches require a one-to-one time map. Use a working copy with retiming disabled.")
    members = sorted((o for o in world.collection.all_objects if o.rigid_body), key=lambda o: o.name)
    if target not in members or not any(o.rigid_body.type == 'ACTIVE' for o in members):
        raise ValueError("Select a member of the rigid world with at least one active body")
    first = request["parameters"]["frame_start"]
    last = request["parameters"]["frame_end"]
    cache = world.point_cache
    mode = request["bridge_mode"]
    scene.frame_set(first)
    slots = [o.name for o in world.collection.all_objects if not
             (o.parent and o.parent.rigid_body and o.parent.rigid_body.collision_shape == "COMPOUND")]
    inventory = hashlib.sha256(json.dumps([(o.name, o.rigid_body.type, o.rigid_body.collision_shape,
                                           o.rigid_body.mass, o.rigid_body.friction, o.rigid_body.restitution,
                                           o.rigid_body.kinematic, o.rigid_body.enabled)
                                          for o in members], ensure_ascii=False).encode()).hexdigest()
    identity = dict(bridge_mode=mode, target=target.name, frame_range=[first, last],
                    fps=[scene.render.fps, scene.render.fps_base], body_count=len(members),
                    active_count=sum(o.rigid_body.type == "ACTIVE" for o in members), body_sha256=inventory,
                    slot_sha256=hashlib.sha256(json.dumps(slots).encode()).hexdigest(),
                    gravity=list(scene.gravity), use_gravity=scene.use_gravity, time_scale=world.time_scale,
                    substeps_per_frame=world.substeps_per_frame, solver_iterations=world.solver_iterations)
    if request["operation"] == "inspect":
        state = json.loads(scene.get(STATE, "null"))
        identity["cached_frames"] = check_cache(scene, cache, first, last)
        if not state or any(state.get(k) != v for k, v in identity.items()):
            raise ValueError("Baked world, settings or point cache differ from the saved proof")
        if observations(scene, members, first, last) != state["observations"]:
            raise ValueError("Rigid poses changed on independent reopen")
        # In 5.3 a freshly opened bake may stay flagged until the first sequential step.
        if cache.is_outdated:
            scene.frame_set(first + 1)
            scene.frame_set(first)
        if cache.is_outdated:
            raise ValueError("Rigid cache is still outdated after evaluating the saved samples")
        return {"inspection": state}
    if request["operation"] != "bake" or request["native_setup"] != {"world": "SCENE"}:
        raise ValueError("Only explicit whole-world bake and inspect are supported")
    if cache.is_baked or cache.is_baking or cache.use_disk_cache or cache.use_external:
        raise ValueError("Use a fresh unbaked source copy with an internal rigid point cache")
    if last <= first or cache.frame_step != 1:
        raise ValueError("Select at least two frames and set the rigid cache step to one")
    if any("physika_impact" in o for o in members):
        raise ValueError("Impact cuts require a separate dynamic-geometry delivery")
    cache.frame_start, cache.frame_end = first, last
    scene.frame_start, scene.frame_end = first, last
    scene.frame_set(first)
    started = time.perf_counter()
    if mode == "PHYSIKA":
        engine, spec = load_engine()
        if engine.intent():
            raise ValueError("External effects require a separate cache delivery")
        report = engine.bake()
        if not report.get("ok"):
            raise RuntimeError(str(report))
        identity.update(engine_version=spec["version"], release_sha256=spec["sha256"],
                        recorded_bodies=report["bodies"], recorded_frames=report["frames"],
                        timings=report.get("timings"), warnings=report.get("warnings", []),
                        engine_peak_bytes=report.get("peak_bytes"), breaks=report.get("breaks", 0))
    elif mode == "BULLET_CACHE":
        with bpy.context.temp_override(point_cache=cache):
            if bpy.ops.ptcache.bake(bake=True) != {'FINISHED'}:
                raise RuntimeError("Bullet world bake failed")
    else:
        raise ValueError("Unknown rigid solver")
    identity["bake_seconds"] = time.perf_counter() - started
    identity["cached_frames"] = check_cache(scene, cache, first, last)
    identity["observations"] = observations(scene, members, first, last)
    scene[STATE] = json.dumps(identity, sort_keys=True, allow_nan=False)
    return {"workflow": json.loads(scene[STATE])}
