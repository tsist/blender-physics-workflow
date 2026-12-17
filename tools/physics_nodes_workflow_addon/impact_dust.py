"""Local impact dust from solver contacts. A visual particle model, without fluid feedback."""
from pathlib import Path
import tempfile

import bpy
import numpy as np


def _emit(row, rng):
    point, normal, velocity = (np.asarray(row[k], dtype=float) for k in ("point", "normal", "velocity"))
    length = np.linalg.norm(normal)
    if not np.isfinite([point, normal, velocity]).all() or length < 1e-6:
        raise ValueError(f"Invalid impact field at frame {row['frame']}")
    normal /= length
    noise = rng.normal(size=(42, 3))
    tangent = noise - np.outer(noise @ normal, normal)
    speed = min(3., max(.45, np.linalg.norm(velocity)))
    initial = point + normal * .018 + .038 * tangent
    launch = speed * (.56*tangent + rng.uniform(.25, 1., (len(noise),1))*normal)
    return (initial, launch, rng.uniform(.037, .084, len(noise)), rng.uniform(.7, 1.4, len(noise)))


def _cloud(grid, particles, age, voxel, amplitude, gravity):
    # Tracers under linear drag, with settling and diffusion. Smoothly dissipate by 1.3 s.
    initial, launch, radius, gain = particles
    dt = (1.-np.exp(-4.*age)) / 4.
    pos = initial + launch * dt + gravity * (.029*(age-dt))
    for center, size, weight in zip(pos, radius, gain):
        width = max(voxel*.68, size*(1.+1.5*age))
        f = center/voxel
        h = min(64, int(np.ceil(width*2.5/voxel)))
        origin = np.floor(f).astype(int)-h
        squared = [(np.arange(2*h+1)+a-b)**2 for a,b in zip(origin, f)]
        dist = squared[0][:,None,None] + squared[1][None,:,None] + squared[2][None,None,:]
        strength = amplitude * weight * (size/width)**2 * (1.-age/1.3)**2
        values = (np.maximum(0., np.exp(-.5*dist*(voxel/width)**2)-.045)*strength).astype(np.float32)
        offset = tuple(int(v) for v in origin)
        previous = np.empty_like(values)
        grid.copyToArray(previous, ijk=offset)
        grid.copyFromArray(previous+values, ijk=offset, tolerance=1e-5)


def install(engine, scene, rows, settings, material):
    import openvdb as vdb
    if not rows:
        return
    first, last = scene.frame_start, scene.frame_end
    fps = scene.render.fps / scene.render.fps_base
    voxel = settings["voxel"]
    rng = np.random.default_rng(settings["seed"])
    amplitude = settings["dust_amount"] * {"concrete": 3.6, "wood": 1.9, "glass": .65}[material]
    folder = Path(tempfile.mkdtemp(prefix="physika_dust_", dir=Path(bpy.data.filepath).parent))
    gravity = np.array(scene.gravity) if scene.use_gravity else np.zeros(3)
    pending = iter(rows)
    hit = next(pending, None)
    live = []
    for frame in range(first, last+1):
        while hit and hit["frame"] == frame:
            live.append((frame, _emit(hit, rng)))
            hit = next(pending, None)
        live = [(birth, cloud) for birth, cloud in live if (frame-birth)/fps < 1.3]
        grid = vdb.FloatGrid()
        grid.name = "density"
        grid.gridClass = vdb.GridClass.FOG_VOLUME
        grid.transform = vdb.createLinearTransform(voxelSize=voxel)
        for birth, cloud in live:
            _cloud(grid, cloud, (frame-birth)/fps, voxel, amplitude, gravity)
        engine.dust.write_frame(vdb, folder / f"dust_{frame-first+1:07}.vdb", grid)
    data = bpy.data.volumes.new("PNW · Impact Dust")
    data.filepath = bpy.path.relpath(str(folder / "dust_0000001.vdb"))
    data.is_sequence = True
    data.frame_start, data.frame_duration = first, last-first+1
    data.sequence_mode = 'CLIP'
    shader = bpy.data.materials.new("PNW · Impact Dust")
    data.materials.append(shader)
    engine.dust.shader(shader, material.upper())
    obj = bpy.data.objects.new("PNW · Impact Dust", data)
    obj["physika_dust_cache"] = True
    obj["physika_record"] = "PNW impact events"
    scene.collection.objects.link(obj)
