"""Saved work-copy recipe and offline fracture bake, pinned to Physika 0.2.1."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from . import bullet_bake, fracture_finish
from .fracture_recipe import normalize
from .world_cache import check_cache, load_engine, observations

STATE = "pnw_fracture_state_v1"
RECIPE = "pnw_fracture_recipe_v1"
TARGET = "pnw_fracture_target"


def _sha(path):
    if not path.is_file() or path.is_symlink() or not path.stat().st_size:
        raise ValueError(f"Missing cache {path}. Restore this candidate's cache or rebake its source copy.")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _files(effects, first, last):
    root = Path(bpy.data.filepath).resolve().parent
    files = {}
    for obj in effects:
        if obj.get("physika_dust_cache"):
            data = obj.data
            if not data.is_sequence or (data.frame_start, data.frame_duration, data.frame_offset) != (first, last-first+1, 0):
                raise ValueError(f"{obj.name}: invalid dust sequence range")
            paths = [f"dust_{i:07}.vdb" for i in range(1, last-first+2)]
            prefix = "physika_dust_"
        else:
            data, = [m for m in obj.modifiers if m.type == "MESH_CACHE" and m.cache_format == "PC2"]
            paths = [Path(data.filepath[2:]).name]
            prefix = "physika_debris_"
        path = Path(bpy.path.abspath(data.filepath)).resolve()
        if (not data.filepath.startswith("//") or path.parent.parent != root or path.name != paths[0]
                or not path.parent.name.startswith(prefix)):
            raise ValueError(f"{obj.name}: invalid relative cache path {data.filepath!r}")
        files.setdefault("//" + path.parent.name, {}).update({p: _sha(path.parent / p) for p in paths})
    return files


def _shift(scene, target, r):
    if not r["trigger"]:
        return
    obj = scene.objects.get(r["trigger"])
    ad = obj.animation_data if obj else None
    if (not obj or obj == target or not ad or not ad.action or not ad.action_slot
            or ad.nla_tracks or ad.drivers or not obj.rigid_body or not obj.rigid_body.kinematic):
        raise ValueError(f"{r['trigger']}: specify a separate animated kinematic rigid body with a direct action")
    delta = r["trigger_frame"] - r["reference_frame"]
    if not delta:
        return
    index = list(ad.action.slots).index(ad.action_slot)
    ad.action = ad.action.copy()
    ad.action_slot = ad.action.slots[index]
    bag = action_get_channelbag_for_slot(ad.action, ad.action_slot)
    if not bag or not bag.fcurves:
        raise ValueError(f"{obj.name}: no curves to shift")
    for curve in bag.fcurves:
        if curve.modifiers or curve.sampled_points:
            raise ValueError(f"{obj.name}: bake modifiers or sampled animation to keys before shifting")
        for key in curve.keyframe_points:
            key.co.x += delta
            key.handle_left.x += delta
            key.handle_right.x += delta
        curve.update()
    ad.action.update_tag()
    obj.update_tag()


def _solve(engine, first, last, mode):
    # Read the final solver table while the pinned engine still owns its temporary take.
    from ._physika.physika_vsim import Reader
    engine._check_scene(bpy.context.scene)
    job = engine._Bake()
    try:
        job.start_engine(bpy.context)
        while job.consume():
            pass
        report = job.finish()
        reader = Reader(job.output)
        impacts = []
        if mode == "precut":
            raw = reader.column(last - first, "links", "broken")
            ticks = Counter(t for t, in struct.iter_unpack("<q", raw) if t >= 0)
        else:
            ticks = Counter()
            for t in reader.ticks():
                if reader.index(t)["tables"]["events"]["count"]:
                    kinds = struct.iter_unpack("<I", reader.column(t, "events", "kind"))
                    vectors = [struct.iter_unpack("<3f", reader.column(t, "events", k)) for k in ("P", "N", "v")]
                    for (kind,), point, normal, velocity in zip(kinds, *vectors, strict=True):
                        if kind == 0:
                            ticks[t] += 1
                            impacts.append(dict(frame=first+t, point=point, normal=normal, velocity=velocity))
            ticks = +ticks
        if sum(ticks.values()) != report["breaks"] or any(t > last-first for t in ticks):
            raise ValueError("Solver break records disagree with the event count")
        return report, [{"frame": first+t, "count": ticks[t]} for t in sorted(ticks)], impacts
    except engine.Error as exc:
        raise RuntimeError(f"{exc}. {exc.report.get('fix','')}") from exc
    finally:
        job.cleanup()


def _inputs(rna):
    """Scalar / ID dependencies only. Never serialize runtime RNA addresses."""
    out = {}
    for p in rna.bl_rna.properties:
        key = p.identifier
        if p.is_readonly or p.type == "COLLECTION":
            continue
        value = getattr(rna, key)
        if p.type == "POINTER":
            out[key] = getattr(value, "name_full", None)
        elif getattr(p, "is_array", False):
            out[key] = list(value)
        elif isinstance(value, set):
            out[key] = sorted(value)
        else:
            out[key] = value
    return out


def _sources(scene, target):
    # Ignore lighting and camera edits. Observe evaluated collision transforms and direct key edits.
    w = scene.rigidbody_world
    data = [scene.render.fps, scene.render.fps_base, scene.use_gravity, list(scene.gravity),
            w.substeps_per_frame, w.solver_iterations, w.time_scale, _inputs(w.effector_weights)]
    members = {o for o in w.collection.all_objects if o.rigid_body} | {target}
    if w.constraints:
        members.update(o for o in w.constraints.all_objects if o.rigid_body_constraint)
    members.update(o for o in scene.objects if o.field and o.field.type != 'NONE')
    for o in list(members):
        while o.parent:
            o = o.parent
            members.add(o)
    for obj in sorted(members, key=lambda o: o.name):
        rb = obj.rigid_body
        item = [obj.name, list(obj.matrix_world.copy()[i][:] for i in range(4))]
        if rb:
            item.append(_inputs(rb))
        if obj.rigid_body_constraint:
            item.append(_inputs(obj.rigid_body_constraint))
        if obj.field and obj.field.type != 'NONE':
            item.append(_inputs(obj.field))
        item.extend([_inputs(c) for c in obj.constraints])
        item.extend([_inputs(m) for m in obj.modifiers])
        if obj.type == "MESH":
            h = hashlib.sha256()
            for v in obj.data.vertices:
                h.update(struct.pack("<3f", *v.co))
            for face in obj.data.polygons:
                h.update(struct.pack(f"<{len(face.vertices)+1}I", len(face.vertices), *face.vertices))
            item.append(h.hexdigest())
        ad = obj.animation_data
        if ad and ad.action and ad.action_slot:
            bag = action_get_channelbag_for_slot(ad.action, ad.action_slot)
            for c in bag.fcurves if bag else ():
                item.append([c.data_path, c.array_index, c.mute, c.extrapolation,
                             [_inputs(mod) for mod in c.modifiers],
                             [[*p.co, *p.handle_left, *p.handle_right, p.interpolation, p.easing]
                              for p in c.keyframe_points]])
        data.append(item)
    return hashlib.sha256(json.dumps(data, allow_nan=False).encode()).hexdigest()


def _changed(old, r, fingerprint, frames):
    if not old:
        return [], []
    changed = sorted(k for k in r if old["recipe"].get(k) != r[k]
                     and not (k == "impact_dust" and r["mode"] == "precut"))
    if fingerprint != old["source_sha256"]:
        changed.append("collision_scene")
    if frames != old["frame_range"]:
        changed.append("frame_range")
    effects = {"debris": "debris", "debris_amount": "debris", "dust": "dust", "dust_amount": "dust",
               "voxel": "dust", "impact_dust": "dust", "roughness": "surface", "detail": "surface", "relief": "surface", "keys": "keys"}
    if set(changed) - effects.keys():
        return changed, ["rigid", "surface", "debris", "dust", "keys"]
    return changed, sorted({effects[k] for k in changed})


def _key_copies(scene, names, pieces, first, last):
    available = {p.name: p for p in pieces}
    result = {}
    for name in names:
        src = available.get(name)
        if not src:
            raise ValueError(f"{name}: no such shard. Read groups.pieces from a matching candidate before requesting keys")
        if "physika_birth" in src:
            if not src.animation_data or not src.animation_data.action:
                raise ValueError(f"{name}: retired within one frame. Select a visible shard")
            result[name] = name
            continue
        # A separate, hidden keyed mesh leaves the embedded rigid cache and bond slot order intact.
        obj = bpy.data.objects.new(name + " · Keys", src.data.copy())
        obj.rotation_mode = 'QUATERNION'
        scene.collection.objects.link(obj)
        obj.hide_render = obj.hide_viewport = True
        sampled = []
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            sampled.append([src.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.copy()])
        bullet_bake.write_bulk([obj], sampled, first)
        result[name] = obj.name
    scene.frame_set(first)
    return result


def _bake(scene, target, state):
    engine, spec = load_engine()
    first, last = state["frame_range"]
    r = state["recipe"]
    mode, material = r["mode"], r["material"]
    if engine.intent() or any("physika_impact" in o or o.get("physika_origin") or
            (o.rigid_body_constraint and o.rigid_body_constraint.use_breaking) for o in scene.objects):
        raise ValueError("Use one intact target per source copy. Existing breakable bonds or effects would mix events")
    _shift(scene, target, r)
    scene.frame_set(first)
    if not target.rigid_body:
        with bpy.context.temp_override(active_object=target, object=target):
            bpy.ops.rigidbody.object_add()
    rb = target.rigid_body
    rb.mass, rb.friction = state["mass_kg"], r["friction"]
    if (not math.isclose(rb.mass, state["mass_kg"], rel_tol=1e-6)
            or not math.isclose(rb.friction, r["friction"], rel_tol=1e-6)):
        raise ValueError(f"{target.name}: mass or friction outside Blender's supported range")
    kwargs = (dict(count=r["count"], detail=r["detail"], relief=r["relief"])
              if mode == "precut" else dict(min_size=r["min_size"]))
    with fracture_finish.capture_surfaces():
        cut = engine.fracture(target, mode=mode, material=material, seed=r["seed"], strength=r["strength"], **kwargs)
        bpy.context.view_layer.update()
        bonds = [o for o in scene.objects if o.rigid_body_constraint and o.rigid_body_constraint.use_breaking]
        if len(bonds) != cut["bonds"]:
            raise ValueError("Ambiguous bond ownership")
        hits = []
        for z in r["zones"]:
            group = []
            for o in bonds:
                if z["min"] <= o.location["XYZ".index(z["axis"])] < z["max"]:
                    joint = o.rigid_body_constraint
                    joint.breaking_threshold *= z["factor"]
                    group.append(o.name)
            hits.append(group)
        secondary = "concrete" if material == "stone" else material
        if r["debris"] and r["debris_amount"]:
            engine.debris(target, material=secondary, amount=r["debris_amount"])
        event_dust = mode == "impact" and r["impact_dust"] == "EVENT"
        if r["dust"] and r["dust_amount"] and not event_dust:
            engine.smoke(target, material=secondary+"_dust", amount=r["dust_amount"], voxel=r["voxel"])
        bpy.context.view_layer.update()
        report, events, impacts = _solve(engine, first, last, mode)
        state["impact_events"] = impacts
        if event_dust and r["dust"] and r["dust_amount"]:
            from . import impact_dust
            impact_dust.install(engine, scene, impacts, r, secondary)
            report["modules"]["impact_dust"] = {"model": "event", "contacts": len(impacts)}
        pieces = sorted((o for o in scene.objects if o.get("physika_origin") == target or "physika_birth" in o),
                        key=lambda o: o.name)
        surface = fracture_finish.finish(target, pieces, material, r["roughness"], mode)
    first_break = events[0]["frame"] if events else None
    if mode == "precut":
        mass = math.fsum(o.rigid_body.mass for o in pieces)
    else:
        parents = {o["physika_parent"] for o in pieces}
        if min((o["physika_birth"] for o in pieces), default=None) != first_break:
            raise ValueError("Dynamic fragment birth disagrees with the recorded first split")
        mass = math.fsum(o["physika_mass"] for o in pieces if o not in parents) if pieces else rb.mass
    if not math.isclose(mass, state["mass_kg"], rel_tol=1e-4):
        raise ValueError(f"{target.name}: expected {state['mass_kg']} kg, found {mass} kg in surviving shards")
    keyed = _key_copies(scene, r["keys"], pieces, first, last)
    effects = [*engine.chips.generated(scene), *engine.dust.generated(scene)]
    state["groups"].update(pieces=[o.name for o in pieces], bonds=sorted(o.name for o in bonds),
                           effects=sorted(o.name for o in effects), keys=list(keyed.values()))
    for i, names in enumerate(hits):
        state["groups"][f"zone_{i+1}"] = sorted(names)
        if not names:
            state["warnings"].append(f"No bonds in strength zone {i+1}")
    state["warnings"].extend(report["warnings"])
    if not events:
        state["warnings"].append("No fracture recorded in this range. Check strength, contacts and trigger timing.")
    state.update(engine_version=spec["version"], release_sha256=spec["sha256"], break_events=events,
                 first_break_frame=first_break, breaks=report["breaks"], fragments_kg=mass, keys=keyed,
                 timings=report["timings"], modules=report["modules"], engine_peak_bytes=report["peak_bytes"],
                 surface=surface, files=_files(effects, first, last),
                 cached_frames=check_cache(scene, scene.rigidbody_world.point_cache, first, last))
    state["observations"] = _playback(scene, target, pieces, first, last, mode)


def _playback(scene, target, pieces, first, last, mode):
    if mode == "precut":
        return observations(scene, pieces, first, last)
    # Hidden, retired objects are excluded from the evaluated depsgraph. Their transforms
    # can legitimately retain the last visited frame. Check every visible generation instead.
    objects = [target, *pieces]
    retire = {p["physika_parent"]: p["physika_birth"] for p in pieces}
    samples = []
    for frame in (last, *range(first, last + 1)):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        digest = hashlib.sha256()
        for obj in objects:
            visible = obj.get("physika_birth", first) <= frame < retire.get(obj, last+1)
            evaluated = obj.evaluated_get(graph)
            if visible == evaluated.hide_render or visible == evaluated.hide_viewport:
                raise ValueError(f"{obj.name}: visibility disagrees with fracture generation at frame {frame}")
            if visible:
                m = evaluated.matrix_world
                values = (*m[0], *m[1], *m[2], *m[3])
                if not all(map(math.isfinite, values)):
                    raise ValueError(f"{obj.name}: invalid transform at frame {frame}")
                digest.update(obj.name.encode() + b"\\0" + struct.pack("<16f", *values))
        samples.append(dict(frame=frame, pose_sha256=digest.hexdigest()))
    if samples[0] != samples[-1]:
        raise ValueError("Visible impact poses changed on repeat seek")
    scene.frame_set(first)
    return samples


def _inspect(scene, target, old, r, frames, cache):
    if not old or old.get("target") != target.name or scene.get(TARGET) != target.name:
        raise ValueError("Open a saved destruction work copy or baked candidate for this target")
    if old["operation"] == "build":
        if cache.is_baked:
            raise ValueError("Work copy contains an unexpected bake. Use an unbaked source")
        changed, invalid = _changed(old, r, _sources(scene, target), frames)
        if changed:
            volume = bullet_bake._volume_m3(target, 1.)
            return {**old, "recipe": r, "changed": changed, "invalidated": invalid, "frame_range": frames,
                    "volume_m3": volume, "mass_kg": volume*r["density"] if r["mass_mode"] == "DENSITY" else r["total_mass"],
                    "warnings": ["Source changed after build. Save a new build before delivery."]}
        return old
    first, last = frames
    # Older precut bakes have no impact-only dust setting.
    stored = dict(old["recipe"])
    if stored["mode"] == "precut":
        stored.setdefault("impact_dust", "EVENT")
    if stored != r or old["frame_range"] != frames:
        raise ValueError("Bake settings changed. Rebuild from the saved source copy")
    scene.frame_set(first+1)
    scene.frame_set(first)
    check_cache(scene, cache, first, last)
    if cache.is_outdated:
        raise ValueError("Rigid cache marked stale. Rebuild from the saved source copy")
    groups = old["groups"]
    for names in groups.values():
        for name in names:
            if not scene.objects.get(name):
                raise ValueError(f"Missing {name}. Restore the baked candidate or rebake its source")
    observed = _files([scene.objects[n] for n in groups["effects"]], first, last)
    for folder, entries in old["files"].items():
        for name, digest in entries.items():
            if observed.get(folder, {}).get(name) != digest:
                raise ValueError(f"Changed {folder}/{name}. Restore this file or rebake this candidate")
    if observed != old["files"]:
        raise ValueError("Unexpected PC2/VDB resources. Open the original candidate")
    pieces = [scene.objects[n] for n in groups["pieces"]]
    if _playback(scene, target, pieces, first, last, r["mode"]) != old["observations"]:
        raise ValueError(f"{target.name}: playback changed after reopen. Rebuild this candidate")
    return old


def execute(target, request):
    scene = bpy.context.scene
    w = scene.rigidbody_world
    if not w or not w.enabled or not w.collection or target.type != "MESH":
        raise ValueError("Use a mesh in an enabled rigid world. Author the ground and supports first")
    if abs(scene.unit_settings.scale_length-1) > 1e-6 or scene.render.frame_map_old != scene.render.frame_map_new:
        raise ValueError("Use one metre per Blender unit and a one-to-one time map")
    first, last = (request["parameters"][k] for k in ("frame_start", "frame_end"))
    scene.frame_set(first)
    frames = [first, last]
    op = request["operation"]
    old = json.loads(scene.get(STATE, "null"))
    saved = json.loads(scene.get(RECIPE, "null"))
    r = normalize({} if op == "inspect" else request["native_setup"].get("recipe", {}), saved)
    cache = w.point_cache
    if op == "inspect":
        return {"inspection": _inspect(scene, target, old, r, frames, cache)}
    if (cache.is_baked or cache.is_baking or cache.use_external or cache.use_disk_cache or cache.frame_step != 1
            or old and (old.get("operation") == "bake" or old.get("target") != target.name)):
        raise ValueError("Use an unbaked source copy for this target with internal point cache and frame step 1")
    cache.frame_start, cache.frame_end = first, last
    scene.frame_start, scene.frame_end = first, last
    scene.frame_set(first)
    volume = bullet_bake._volume_m3(target, 1.)
    fingerprint = _sources(scene, target)
    changed, invalid = _changed(old, r, fingerprint, frames)
    state = dict(operation=op, target=target.name, recipe=r, frame_range=frames, bridge_mode=request["bridge_mode"],
                 source_path=scene.pop("pnw_fracture_input", ""), engine_version="0.2.1", first_break_frame=None,
                 breaks=0, files={}, warnings=[], source_sha256=fingerprint, changed=changed, invalidated=invalid,
                 volume_m3=volume, mass_kg=volume*r["density"] if r["mass_mode"] == "DENSITY" else r["total_mass"],
                 groups=dict(drivers=sorted(o.name for o in w.collection.all_objects
                                            if o.rigid_body and o.rigid_body.kinematic), target=[target.name]))
    if op == "bake":
        _bake(scene, target, state)
    scene[RECIPE] = json.dumps(r, allow_nan=False)
    scene[TARGET] = target.name
    scene[STATE] = json.dumps(state, sort_keys=True, allow_nan=False)
    return {"workflow": json.loads(scene[STATE])}
