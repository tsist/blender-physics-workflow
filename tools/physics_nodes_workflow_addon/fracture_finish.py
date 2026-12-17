"""Surface handoff for the locked Physika 0.2.1 cutter, in a single Blender worker."""

from array import array
from contextlib import contextmanager
import math
import sys

import bpy


# Linear fallback tint, noise frequency per metre, bump distance in metres.
_PROFILES = {
    "concrete": ((.39, .35, .30), 145., .0017),
    "stone": ((.25, .27, .29), 95., .0022),
    "wood": ((.50, .26, .10), 110., .0011),
    "glass": ((.76, .91, .94), 230., .00008),
}
_captured = None


@contextmanager
def capture_surfaces():
    """Scope to fracture/bake AND finish. Never infer cuts from the active material or a zero UV."""
    global _captured
    if _captured is not None:
        raise RuntimeError("Nested fracture capture is not supported")
    # _physika.__init__ shadows the fracture module with a public function.
    # impact.install also keeps its own imported reference to surface.
    fracture, impact = (sys.modules[f"{__package__}._physika.{name}"] for name in ("fracture", "impact"))
    original, installed = fracture.surface, impact.surface
    if installed is not original:
        raise RuntimeError("Unexpected upstream fracture surface hooks")
    records = {}

    def remember(src, mesh, center, faces, positions):
        result = original(src, mesh, center, faces, positions)
        records[mesh.as_pointer()] = (src.as_pointer(), array("i", (face[0] for face in faces)), center.copy())
        return result

    _captured = records
    try:
        fracture.surface = impact.surface = remember
        yield
    finally:
        fracture.surface, impact.surface = original, installed
        _captured = None
        records.clear()


def _cut_shader(style, roughness, template):
    tint, frequency, distance = _PROFILES[style]
    # A spare second slot can supply a swatch. Never edit its data or group trees.
    if template:
        tint = tuple(template.diffuse_color[:3])
        if template.node_tree:
            bsdf = next((n for n in template.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if bsdf and not bsdf.inputs["Base Color"].is_linked:
                tint = tuple(bsdf.inputs["Base Color"].default_value[:3])

    mat = bpy.data.materials.new(f"PNW · {style} · Cut")
    mat.diffuse_color = (*tint, 1.)
    mat.roughness = roughness
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()

    def node(kind, x, y):
        item = tree.nodes.new(kind)
        item.location = x, y
        return item

    link = tree.links.new
    shader = node("ShaderNodeBsdfPrincipled", 180, 140)
    shader.inputs["Roughness"].default_value = roughness
    if style == "glass":
        shader.inputs["Transmission Weight"].default_value = 1.
        shader.inputs["IOR"].default_value = 1.5
    output = node("ShaderNodeOutputMaterial", 520, 140)
    link(shader.outputs["BSDF"], output.inputs["Surface"])
    # Object space remains attached to moving impact pieces, even on UV-less meshes.
    coords = node("ShaderNodeTexCoord", -1050, 40).outputs["Object"]
    if style == "wood":
        grain = node("ShaderNodeVectorMath", -830, 40)
        grain.operation = 'MULTIPLY'
        grain.inputs[1].default_value = (1., 1., .055)
        link(coords, grain.inputs[0])
        coords = grain.outputs["Vector"]
    noise = node("ShaderNodeTexNoise", -600, 40)
    noise.inputs["Scale"].default_value = frequency
    noise.inputs["Detail"].default_value = 4.
    noise.inputs["Roughness"].default_value = .63
    link(coords, noise.inputs["Vector"])
    tone = node("ShaderNodeValToRGB", -315, 250)
    contrast = .04 if style == "glass" else .33
    for stop, scale in zip(tone.color_ramp.elements, (1. - contrast, 1. + contrast)):
        stop.color = (*(min(1., c * scale) for c in tint), 1.)
    link(noise.outputs["Fac"], tone.inputs["Fac"])
    link(tone.outputs["Color"], shader.inputs["Base Color"])
    bump = node("ShaderNodeBump", -220, -80)
    bump.inputs["Strength"].default_value = roughness
    bump.inputs["Distance"].default_value = distance
    link(noise.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def _faces(source, piece, mode):
    mesh = piece.data
    info = (_captured or {}).get(mesh.as_pointer())
    if info is not None:
        owner, indices, center = info
        if owner != source.as_pointer() or len(indices) != len(mesh.polygons):
            raise ValueError(f"Stale or unrelated surface record for {piece.name}")
        return indices, center, "source_ids"
    # Detail-enabled precuts retain the exact skin mask and common rest positions.
    if mode == "precut" and piece.get("physika_origin") == source:
        def attribute(key):
            while key in source.data.uv_layers:
                key += "_"
            return mesh.attributes.get(key)

        skin, rest = attribute("physika_skin"), attribute("physika_rest")
        if skin and skin.domain == 'FACE' and rest and rest.domain == 'POINT' and mesh.vertices:
            center = rest.data[0].vector - mesh.vertices[0].co
            return [0 if cell.value > .5 else -1 for cell in skin.data], center, "skin_mask"
    raise ValueError(f"Missing exact face provenance for {piece.name}. Use capture_surfaces around generation and finish.")


def finish(source, pieces, material, roughness, mode):
    """Preserve the upstream exterior. Only cut-face material indices and cut UV corners change."""
    if mode not in ("precut", "impact") or material not in _PROFILES:
        raise ValueError("Unknown fracture mode or material")
    if type(roughness) not in (float, int) or not 0 <= roughness <= 1:
        raise ValueError("Expected roughness in 0..1")
    pieces = list(pieces)
    if source.type != 'MESH' or source in pieces or len(set(pieces)) != len(pieces):
        raise ValueError("Expected a mesh source and distinct new shards")
    uv_names = list(source.data.uv_layers.keys())
    stats = dict(mode=mode, material=material, roughness=roughness, pieces=len(pieces),
                 exterior_faces=0, interior_faces=0, uv_layers=uv_names, uv_pieces=0,
                 uv_interior_loops=0, mesh_copies=0, glass_children=0, source_ids=0, skin_mask=0,
                 cut_material=None, cut_slot=None, anomalies=[])
    if not pieces:
        return stats
    # The upstream glass path uses a rigid parent and a separate, sharing render
    # child. Keep that pair together when isolating from unrelated mesh users.
    children = {}
    if material == "glass" and mode == "precut":
        parents = set(pieces)
        for obj in bpy.data.objects:
            if (obj.parent in parents and obj.data == obj.parent.data and obj.hide_select and obj.hide_viewport
                    and any(m.type == 'NODES' and m.name.startswith("Fracture surface") for m in obj.modifiers)):
                children.setdefault(obj.parent, []).append(obj)
    source_slots = [s.material for s in source.material_slots]
    plans = []
    for piece in pieces:
        if piece.type != 'MESH' or not piece.is_editable or piece.data == source.data:
            raise ValueError(f"Expected an editable new shard: {piece.name}")
        mesh = piece.data
        ids, center, method = _faces(source, piece, mode)
        if list(mesh.materials) != source_slots or list(mesh.uv_layers.keys()) != uv_names:
            raise ValueError(f"Upstream material slots or UV layers differ on {piece.name}")
        if any(slot.link != 'DATA' for slot in piece.material_slots):
            raise ValueError(f"Unexpected object material override on {piece.name}")
        cut = [i for i, original in enumerate(ids) if original < 0]
        stats[method] += 1
        stats["interior_faces"] += len(cut)
        stats["exterior_faces"] += len(ids) - len(cut)
        stats["uv_pieces"] += int(bool(uv_names))
        plans.append((piece, center, cut))
    if not stats["interior_faces"]:
        stats["anomalies"].append("No cut faces were generated")
        return stats
    spare = len(source_slots) == 2 and not any(face.material_index == 1 for face in source.data.polygons)
    slot = 1 if spare else max(1, len(source_slots))
    cut_mat = _cut_shader(material, roughness, source_slots[1] if spare else None)
    stats.update(cut_material=cut_mat.name, cut_slot=slot)
    for piece, center, cut in plans:
        if not cut:
            continue
        linked = children.get(piece, [])
        stats["glass_children"] += len(linked)
        mesh = piece.data
        if not mesh.is_editable or mesh.users > 1 + len(linked):
            mesh = mesh.copy()
            piece.data = mesh
            for child in linked:
                child.data = mesh
            stats["mesh_copies"] += 1
        if not source_slots:
            mesh.materials.append(None)  # keep implicit slot zero for bare exteriors
        if spare:
            mesh.materials[slot] = cut_mat
        else:
            mesh.materials.append(cut_mat)
        for i in cut:
            face = mesh.polygons[i]
            face.material_index = slot
            if not uv_names:
                continue
            # Project only cut corners in the common source frame (one repeat/m).
            # Opposite faces use the same projection; source seams stay untouched.
            normal = face.normal
            axis = max(range(3), key=lambda k: abs(normal[k]))
            u, v = (axis + 1) % 3, (axis + 2) % 3
            for loop, vertex in zip(face.loop_indices, face.vertices):
                co = mesh.vertices[vertex].co + center
                if not math.isfinite(co[u]) or not math.isfinite(co[v]):
                    raise ValueError(f"Invalid cut coordinates on {piece.name}")
                for layer in mesh.uv_layers:
                    layer.uv[loop].vector = (co[u], co[v])
                stats["uv_interior_loops"] += 1
        mesh.update()
    return stats
