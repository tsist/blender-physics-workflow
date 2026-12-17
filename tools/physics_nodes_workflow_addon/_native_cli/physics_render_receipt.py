# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate cold proof and the exact set of owned fracture cache files."""
import re
from pathlib import Path

from protocol import Failure


FRACTURE = "native_destruction"
MODES = {"native_physika": "PHYSIKA", "native_bullet_cache": "BULLET_CACHE",
         FRACTURE: "PHYSIKA_FRACTURE"}
_PC2 = {"Aggregate.pc2", "Splinters.pc2", "Glass.pc2"}
_FOLDER = re.compile(r"//physika_(dust|debris)_[a-zA-Z0-9_-]+")
_RELEASE = "dceedcff028a341cca8cfe84329fdb8681111e55fff98a5676361097ad85ed71"


def require(condition, message):
    if not condition:
        raise Failure("CONFLICT", "Rigid cache receipt: " + message)


def matches(receipt):
    return isinstance(receipt, dict) and receipt.get("command") == "physics.run"


def is_fracture(receipt):
    return (matches(receipt) and isinstance(receipt.get("data"), dict)
            and receipt["data"].get("preset_id") == FRACTURE)


def _fracture_proof(data, params):
    proof, cold = data.get("workflow"), data.get("independent_cold_reopen")
    require(isinstance(proof, dict) and isinstance(cold, dict)
            and proof.get("bridge_mode") == MODES[FRACTURE] and proof.get("operation") == "bake"
            and proof.get("engine_version") == "0.2.1" and proof.get("release_sha256") == _RELEASE
            and cold.get("native_point_cache") == proof
            and cold.get("blender_build") == data.get("blender_build") == "02f0899d78e3",
            "missing or inconsistent destruction cold proof")
    source = Path(params["file"])
    sha = data.get("output_sha256")
    require(source.is_absolute() and ".." not in source.parts and isinstance(data.get("output_blend"), str)
            and Path(data["output_blend"]) == source and isinstance(sha, str)
            and re.fullmatch("[0-9a-f]{64}", sha) and sha == cold.get("sha256") == params["expected_sha256"],
            "destruction source differs from the verified output")
    frames, recipe, groups = proof.get("frame_range"), proof.get("recipe"), proof.get("groups")
    require(isinstance(frames, list) and len(frames) == 2 and all(type(f) is int for f in frames)
            and 1 <= frames[0] < frames[1] <= 100000 and isinstance(recipe, dict)
            and recipe.get("mode") in ("precut", "impact")
            and all(type(recipe.get(key)) is bool for key in ("debris", "dust"))
            and isinstance(proof.get("target"), str) and proof["target"] == data.get("target_object")
            and isinstance(groups, dict) and {"pieces", "bonds", "effects", "drivers"} <= groups.keys(),
            "invalid destruction context")
    for group, names in groups.items():
        require(isinstance(names, list) and all(isinstance(s, str) and s for s in names)
                and len(set(names)) == len(names), f"invalid {group} membership")
    files = proof.get("files")
    require(isinstance(files, dict), "missing destruction cache inventory")
    resolved = {}
    for relative, entries in files.items():
        match = isinstance(relative, str) and _FOLDER.fullmatch(relative)
        require(match and isinstance(entries, dict) and entries and recipe[match[1]],
                "unexpected or unrequested cache folder")
        if match[1] == "dust":
            require(len(entries) == frames[1] - frames[0] + 1
                    and all(f"dust_{i:07d}.vdb" in entries for i in range(1, len(entries) + 1)),
                    "incomplete or noncanonical VDB sequence")
        else:
            require(entries.keys() <= _PC2, "unexpected debris cache member")
        require(all(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
                    for value in entries.values()), "invalid destruction resource hash")
        resolved[str(source.parent / relative[2:])] = entries
    require(len({path.casefold() for path in resolved}) == len(files)
            and cold.get("resolved_point_cache_files") == resolved, "cache locations differ from cold proof")
    return proof


def cache_documents(receipt, params, stack):
    """The caller pins every returned file. Pin containing directories before opening any member."""
    from filesystem import FileGuard
    validate(receipt, params)
    if not is_fracture(receipt):
        return []
    documents = []
    for directory, entries in receipt["data"]["independent_cold_reopen"]["resolved_point_cache_files"].items():
        folder = Path(directory)
        stack.enter_context(FileGuard(folder, directory=True))
        require(folder.resolve() == folder and {p.name for p in folder.iterdir()} == set(entries),
                "managed cache folder changed or redirected")
        documents.extend({"file": str(folder / name), "expected_sha256": digest}
                         for name, digest in entries.items())
    return documents


def validate(receipt, params):
    """The launcher has already locked and hashed both the receipt and source."""
    require(matches(receipt) and receipt.get("ok") is True and isinstance(receipt.get("data"), dict),
            "expected a successful physics.run job")
    data = receipt["data"]
    mode = data.get("preset_id")
    proof = data.get("workflow")
    cold = data.get("independent_cold_reopen")
    require(isinstance(mode, str) and mode in MODES and data.get("operation") == "bake"
            and data.get("bridge_mode") == MODES[mode] and data.get("input_unchanged") is True,
            "expected a whole-world rigid bake")
    if mode == FRACTURE:
        _fracture_proof(data, params)
    else:
        require(isinstance(proof, dict) and proof.get("bridge_mode") == MODES[mode] and isinstance(cold, dict)
                and cold.get("native_point_cache") == proof and cold.get("resolved_point_cache_files") == {}
                and "files" not in proof and cold.get("blender_build") == data.get("blender_build"),
                "a matching independent reopen with internal cache is required")
    require(data.get("output_sha256") == cold.get("sha256") == params["expected_sha256"],
            "the source differs from the cold-verified output")
    frames = proof.get("frame_range")
    require(isinstance(frames, list) and len(frames) == 2 and all(type(i) is int for i in frames)
            and frames[0] < frames[1] and proof.get("cached_frames") == frames[1] - frames[0] + 1,
            "incomplete frame range")
    samples = proof.get("observations")
    impact = mode == FRACTURE and proof["recipe"]["mode"] == "impact"
    require(isinstance(samples, list) and samples and samples[0] == samples[-1]
            and all(isinstance(s, dict) and type(s.get("frame")) is int and frames[0] <= s["frame"] <= frames[1]
                    and isinstance(s.get("pose_sha256"), str) and re.fullmatch("[0-9a-f]{64}", s["pose_sha256"])
                    for s in samples),
            "missing rigid pose samples")
    if impact:
        require(len(samples) == frames[1] - frames[0] + 2 and samples[0]["frame"] == frames[1]
                and all(s["frame"] == f for f, s in enumerate(samples[1:], frames[0])),
                "expected every impact frame and repeated end pose")
    else:
        require(4 <= len(samples) <= 28
                and [s["frame"] for s in samples[:3]] == [frames[1], frames[0], sum(frames)//2],
                "missing rigid pose samples")
    return proof
