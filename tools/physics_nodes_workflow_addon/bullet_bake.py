"""Opt-in world-volume mass distribution and editable Bullet transform baking."""

from array import array
import math


def validate_mass(raw):
    """Leave the legacy per-piece mass path untouched unless a new field is present."""
    if not raw.keys() & {"mass_mode", "total_mass", "density"}:
        return
    mode = raw.get("mass_mode")
    if mode not in ("TOTAL_MASS", "DENSITY"):
        raise ValueError("fracture.mass_mode must be TOTAL_MASS or DENSITY")
    field = "total_mass" if mode == "TOTAL_MASS" else "density"
    if raw.keys() & {"mass", "total_mass", "density"} != {field}:
        raise ValueError(f"{mode} requires only fracture.{field} as its mass input")
    value = raw[field]
    if type(value) not in (int, float) or not (0 < value < math.inf):
        raise ValueError(f"fracture.{field} must be a positive finite number")
    try:
        float(value)
    except OverflowError as exc:
        raise ValueError(f"fracture.{field} exceeds floating-point range") from exc


def validate_write(setup, operation):
    if "keyframe_write" in setup and (operation != "bake" or setup["keyframe_write"] != "BULK"):
        raise ValueError("keyframe_write supports only BULK for a Bullet bake")


def _volume_m3(shard, metres):
    import bmesh

    # Cell Fracture has applied the cuts. Check topology on a disposable mesh.
    mesh = bmesh.new()
    try:
        mesh.from_mesh(shard.data)
        # Cell Fracture splits shading seams around the cut faces. Rejoin only
        # exact duplicates on this scratch mesh; never close actual gaps.
        positions, duplicates = {}, {}
        for vertex in mesh.verts:
            existing = positions.setdefault(tuple(vertex.co), vertex)
            if existing != vertex:
                duplicates[vertex] = existing
        if duplicates:
            bmesh.ops.weld_verts(mesh, targetmap=duplicates)
        if (not mesh.faces or any(not edge.is_contiguous for edge in mesh.edges)
                or any(not vertex.is_manifold for vertex in mesh.verts)):
            raise ValueError(f"Mass distribution requires a closed, consistently wound shard: {shard.name}")
    finally:
        mesh.free()
    # BMesh can choose different diagonals on slightly non-planar cut faces.
    # Integrate z over signed XY area on the actual Blender render triangles.
    # Keeping coordinates local avoids cancellation far from the world origin.
    coords = [tuple(vertex.co) for vertex in shard.data.vertices]
    shard.data.calc_loop_triangles()

    def signed_prism(triangle):
        a, b, c = (coords[i] for i in triangle.vertices)
        twice_area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        return twice_area * (a[2] + b[2] + c[2]) / 6

    local = abs(math.fsum(signed_prism(tri) for tri in shard.data.loop_triangles))
    volume = local * abs(shard.matrix_world.to_3x3().determinant()) * metres ** 3
    if not math.isfinite(volume) or volume <= 0:
        raise ValueError(f"Invalid shard volume: {shard.name}")
    return volume


def fracture_records(shards, raw):
    validate_mass(raw)
    if "mass_mode" not in raw:
        masses = [raw.get("mass", 1.0)] * len(shards)
    else:
        import bpy

        bpy.context.view_layer.update()
        metres = bpy.context.scene.unit_settings.scale_length
        volumes = [_volume_m3(shard, metres) for shard in shards]
        if raw["mass_mode"] == "TOTAL_MASS":
            total = math.fsum(volumes)
            masses = [float(raw["total_mass"]) * (volume / total) for volume in volumes]
        else:
            masses = [float(raw["density"]) * volume for volume in volumes]
        bounds = bpy.types.RigidBodyObject.bl_rna.properties["mass"]
        for shard, mass in zip(shards, masses):
            if not (math.isfinite(mass) and mass > 0 and bounds.hard_min <= mass <= bounds.hard_max):
                raise ValueError(f"Shard mass outside Bullet's supported range for {shard.name}: {mass} kg")
    return [{"object": shard.name, "mass": mass, "collision_shape": "CONVEX_HULL"}
            for shard, mass in zip(shards, masses)]


def write_bulk(bodies, sampled, start):
    """Consume the same frame-major matrices as the original sequential writer."""
    import bpy

    for index, body in enumerate(bodies):
        previous = body.rotation_quaternion.copy()
        channels = {(path, axis): array("f") for path, size in (
            ("location", 3), ("rotation_quaternion", 4), ("scale", 3)) for axis in range(size)}
        for frame, row in enumerate(sampled, start):
            location, rotation, scale = row[index].decompose()
            rotation.make_compatible(previous)
            previous = rotation
            for values, value in zip(channels.values(), (*location, *rotation, *scale)):
                if not math.isfinite(value):
                    raise ValueError(f"Invalid Bullet transform for {body.name} at frame {frame}")
                values.append(frame)
                values.append(value)

        action = bpy.data.actions.new(f"{body.name} · Bullet")
        slot = action.slots.new(id_type="OBJECT", name=body.name)
        strip = action.layers.new("Bullet").strips.new(type="KEYFRAME")
        bag = strip.channelbag(slot, ensure=True)
        for (path, axis), values in channels.items():
            curve = bag.fcurves.new(path, index=axis)
            curve.keyframe_points.add(len(sampled))
            curve.keyframe_points.foreach_set("co", values)
            for key in curve.keyframe_points:
                key.interpolation = "LINEAR"
            curve.update()
        body.location, body.rotation_quaternion, body.scale = location, rotation, scale
        animation = body.animation_data_create()
        animation.action = action
        animation.action_slot = slot
        action.update_tag()
        body.update_tag()
