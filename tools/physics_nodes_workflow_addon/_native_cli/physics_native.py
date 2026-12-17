# SPDX-License-Identifier: GPL-3.0-or-later
"""Public, non-overwriting transactions for the qualified native physics add-on."""

import argparse
from contextlib import ExitStack
import importlib.util
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import uuid

from filesystem import FileGuard, PathLocks
from physics_native_resource import PROFILES, PROFILE_DISK
from protocol import CODES, Failure, atomic_json, envelope, read_json, timeout_value

MODULE = Path(__file__).resolve().parent.parent
VERSION = "1.0.0-rc.3"
BUILD = "02f0899d78e3"
PRESETS = {"native_destruction", "native_physika", "native_bullet_cache"}
FIELDS = {"schema_version", "operation", "preset_id", "bridge_mode", "input_blend", "expected_sha256",
          "target_object", "modifier_name", "parameters", "resource_profile", "preserve_objects", "native_setup"}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure("INVALID_REQUEST", message)


def require(condition, message, code="INVALID_REQUEST"):
    if not condition:
        raise Failure(code, message)


def clean_path(value, field, suffix=None):
    require(isinstance(value, (str, Path)) and '\0' not in str(value), f"{field} must be a path")
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, f"{field} must be an absolute path without parent traversal")
    require(not suffix or path.suffix.lower() == suffix, f"{field} must end with {suffix}")
    for part in (path, *path.parents):
        try:
            entry = part.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(entry.st_mode) and not getattr(entry, "st_file_attributes", 0) & 0x400,
                f"{field} contains a link or reparse point: {part}", "CONFLICT")
    return path


def load_contract():
    key = "_pnw_rigid_contract"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, MODULE / "__init__.py",
                                                        submodule_search_locations=[str(MODULE)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[key] = module
        previous_prefix, previous_write = sys.pycache_prefix, sys.dont_write_bytecode
        try:
            sys.pycache_prefix = str(MODULE.parent / (".unused-bytecode-" + uuid.uuid4().hex))
            sys.dont_write_bytecode = True
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(key, None)
            raise
        finally:
            sys.pycache_prefix, sys.dont_write_bytecode = previous_prefix, previous_write
    return sys.modules[key].pnw_contract


def package(guards, *, with_physika=False):
    import tomllib

    manifest_path = clean_path(MODULE / "blender_manifest.toml", "add-on manifest")
    manifest = guards.enter_context(FileGuard(manifest_path))
    require(tomllib.loads(manifest_path.read_text(encoding="utf-8")).get("version") == VERSION,
            "The workspace add-on version differs from the CLI version", "CONFLICT")
    files = {path.name for path in MODULE.iterdir() if path.suffix == ".py" or path.name in {"LICENSE", "blender_manifest.toml"}}
    fracture = {"cell_fracture/" + name for name in ("__init__.py", "blender_manifest.toml",
                                                   "fracture_cell_calc.py", "fracture_cell_setup.py")}
    files.update(fracture)
    files.update("_native_cli/" + p.name for p in (MODULE / "_native_cli").glob("*.py"))
    files.update("_ui_kit/" + p.name for p in (MODULE / "_ui_kit").glob("*.py"))
    require({"__init__.py", "bridge.py", "native_fluid.py", "native_density.py"} <= files,
            "The workspace add-on source is incomplete", "NOT_FOUND")
    inventory = {manifest_path.name: manifest.sha256()}
    if with_physika:
        lock_file = clean_path(MODULE / "physika-lock.json", "Physika release lock")
        lock = guards.enter_context(FileGuard(lock_file))
        inventory[lock_file.name] = lock.sha256()
        require(inventory[lock_file.name] == load_contract().PHYSIKA_LOCK_SHA256,
                "Physika release lock changed. Restore the matching workbench package.", "CONFLICT")
        for name, expected in read_json(lock_file)["files"].items():
            relative = "_physika/" + name
            bound = guards.enter_context(FileGuard(clean_path(MODULE / relative, "Physika resource")))
            inventory[relative] = bound.sha256()
            require(inventory[relative] == expected,
                    f"Damaged Physika resource {relative}. Restore the matching workbench package.", "CONFLICT")
    for name in sorted(files - inventory.keys()):
        bound = guards.enter_context(FileGuard(clean_path(MODULE / name, "package file")))
        inventory[name] = bound.sha256()
    return inventory


def probe_host(blender):
    try:
        observed = subprocess.run(
            [str(blender), "--version"], capture_output=True, encoding="utf-8",
            timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise Failure("TIMEOUT", "Could not read the selected Blender build") from exc
    version = re.search(r"^Blender (\d+)\.(\d+)\.(\d+)", observed.stdout, re.MULTILINE)
    build = re.search(r"^\s*build hash:\s*([0-9a-f]+)\s*$", observed.stdout, re.MULTILINE)
    require(observed.returncode == 0 and version and build, "Could not verify the selected Blender", "UNSUPPORTED")
    parts = tuple(map(int, version.groups()))
    require(parts == (5, 3, 0) and build.group(1) == BUILD,
            f"Requires Blender 5.3.0 Windows x64 build {BUILD}", "UNSUPPORTED")
    return {"blender_version": list(parts), "blender_build": build.group(1)}


def validate(payload):
    require(isinstance(payload, dict), "Expected a JSON object")
    operation = payload.get("operation")
    preset = payload.get("preset_id")
    require(isinstance(preset, str) and preset in PRESETS, "Unknown rigid physics preset")
    require(operation in ("build", "bake", "inspect") and (operation != "build" or preset == "native_destruction"),
            "Use bake or inspect. Only native_destruction also supports build.")
    allowed = FIELDS if operation == "inspect" else FIELDS | {"output_blend"}
    require(set(payload) <= allowed, f"Inapplicable native physics fields: {', '.join(sorted(set(payload)-allowed))}")
    require(payload.get("schema_version", "1.0") == "1.0", "Expected native physics schema version 1.0")
    source = clean_path(payload.get("input_blend"), "input_blend", ".blend")
    require(source.is_file(), f"Input blend not found: {source}", "NOT_FOUND")
    expected = payload.get("expected_sha256")
    require(expected is None or isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{64}", expected),
            "expected_sha256 must contain 64 hexadecimal characters")
    physika_bake = preset in {"native_physika", "native_destruction"} and operation == "bake"
    profile = payload.get("resource_profile", "standard" if physika_bake else "light")
    require(isinstance(profile, str) and profile in PROFILES,
            f"resource_profile must be one of {', '.join(PROFILES)}")
    # v0.2.1 allocates 1 GiB for Jolt scratch alone, before world and host storage.
    if physika_bake:
        require(PROFILES[profile] >= 1536,
                "Physika 0.2.1 requires at least resource_profile=standard (1 GiB engine scratch plus Blender).",
                "RESOURCE_LIMIT")
    preserved = payload.get("preserve_objects", [])
    require(isinstance(preserved, list) and all(isinstance(name, str) and name and '\0' not in name for name in preserved)
            and len(set(preserved)) == len(preserved), "preserve_objects must contain distinct editable Mesh object names")
    core = {key: payload[key] for key in ("schema_version", "operation", "preset_id", "bridge_mode", "target_object",
                                          "modifier_name", "parameters", "native_setup") if key in payload}
    output = None if operation == "inspect" else clean_path(payload.get("output_blend"), "output_blend", ".blend")
    if output:
        require(output.parent.is_dir(), f"Output parent directory not found: {output.parent}", "NOT_FOUND")
        require(not os.path.lexists(output), f"Output already exists: {output}", "CONFLICT")
    contract = load_contract()
    try:
        contract.normalize_request(core)
    except contract.PhysicsContractError as exc:
        raise Failure("INVALID_REQUEST", str(exc)) from exc
    return source, output, core, profile, preserved


def worker_result(job, phase, status):
    receipt = job / f"{phase}-result.json"
    if receipt.is_file():
        packet = read_json(receipt)
        if isinstance(packet, dict) and not packet.get("ok"):
            error = packet.get("error") or {}
            code = error.get("code", "WORKER_FAILED")
            raise Failure(code, error.get("message", f"{phase} failed"))
    else:
        packet = None
    stopped = status.get("stop_reason")
    if stopped:
        code = {"timeout": "TIMEOUT", "cancelled": "CANCELLED"}.get(stopped, "RESOURCE_LIMIT")
        if stopped == "desktop_admission":
            reasons = ", ".join(status.get("shortages", ())) or "see resources.json"
            raise Failure(code, f"Native physics {phase} was not launched (desktop_admission): {reasons}. "
                          "Free the indicated resources and retry only the failed candidate.")
        raise Failure(code, f"Native physics {phase} was stopped: {stopped}")
    require(status.get("returncode") == 0 and isinstance(packet, dict) and packet.get("ok"),
            f"Native physics {phase} failed; see {job} logs", "WORKER_FAILED")
    return packet["data"]


def _guard_fracture_publication(guards, job, output, signature, result, existing, deadline, cancel_check):
    """Pin the cold-verified generation through both the blend rename and receipt commit."""
    from physics_render_receipt import cache_documents, is_fracture

    def checkpoint():
        require(not cancel_check or not cancel_check(), "Native job cancelled before publication", "CANCELLED")
        require(time.monotonic() < deadline, "Fracture publication deadline expired", "TIMEOUT")

    # Apply exactly the renderer's relative-path, cold inventory and directory
    # checks to the prospective receipt. Nothing is published at this point.
    pending = envelope("physics.run", job.name, {**result, "output_blend": str(output), "output_sha256": signature})
    require(is_fracture(pending), "Wrong destruction candidate", "CONFLICT")
    docs = cache_documents(pending, {"file": str(output), "expected_sha256": signature}, guards)
    locked = []
    external = 0
    for doc in docs:
        checkpoint()
        path = Path(doc["file"])
        require(path.parent.name.casefold() not in existing, "Fracture cache folder already existed", "CONFLICT")
        guard = guards.enter_context(FileGuard(path))
        require(guard.size > 0, f"Empty fracture cache: {path.name}", "CONFLICT")
        locked.append((guard, doc["expected_sha256"]))
        # run_worker already includes everything beneath its own job directory.
        if not path.is_relative_to(job):
            external += guard.size
    if external:
        resources = result["resource_evidence"]
        exceeded = False
        for phase in ("run", "verify"):
            stats = resources[phase]
            stats["job_bytes"] += external
            if stats["job_bytes"] > PROFILE_DISK[stats["resource_profile"]]:
                stats["stop_reason"] = "job_size"
                exceeded = True
        atomic_json(job / "resources.json", resources)
        require(not exceeded, "Fracture PC2/VDB files exceed the job disk limit", "RESOURCE_LIMIT")
    for guard, expected in locked:
        require(guard.sha256(checkpoint) == expected, f"Fracture cache changed: {guard.path.name}", "CONFLICT")
    checkpoint()


def execute_run(blender, payload, jobs_dir, timeout_seconds, *, job=None, cancel_check=None):
    from physics_native_resource import run_worker, workstation_slot

    timeout = timeout_value(timeout_seconds)
    staging = None
    command = "physics.run"
    resources = {}
    try:
        with ExitStack() as guards:
            source, output, core, profile, preserved = validate(payload)
            operation = payload["operation"]
            inventory = package(guards, with_physika=core["preset_id"] in {"native_physika", "native_destruction"} and operation == "bake")
            if job is None:
                folder = clean_path(Path(jobs_dir).absolute(), "jobs directory")
                folder.mkdir(parents=True, exist_ok=True)
                job = folder / ("native-" + uuid.uuid4().hex)
                job.mkdir()
            else:
                job = clean_path(job, "owned job directory")
            job_id = job.name
            guards.enter_context(FileGuard(blender))
            host = probe_host(blender)
            paths = [source, output] if output else [source]
            guards.enter_context(PathLocks(paths))
            source_guard = guards.enter_context(FileGuard(source))
            before = source_guard.sha256()
            expected = payload.get("expected_sha256")
            require(not expected or expected.lower() == before, "The input .blend fingerprint changed", "CONFLICT")
            if output:
                guards.enter_context(FileGuard(output.parent, directory=True))
                require(not os.path.lexists(output), f"Output already exists: {output}", "CONFLICT")
                staging = output.with_name(".pnw-" + uuid.uuid4().hex[:12] + output.suffix)
            atomic_json(job / "request.json", {"operation": operation, "core": core,
                        "input": str(source), "source_sha256": before, "preserve_objects": preserved,
                        "staging": str(staging) if staging else None, "output": str(output) if output else None,
                        "module": str(MODULE), "inventory": inventory, **host,
                        "job": str(job), "package_version": VERSION})
            deadline = time.monotonic() + timeout
            worker = Path(__file__).with_name("physics_native_worker.py")
            watched = (staging,) if staging else ()
            with workstation_slot():
                def execute(phase):
                    require(not cancel_check or not cancel_check(), "Native job cancelled before launch", "CANCELLED")
                    remaining = deadline - time.monotonic()
                    require(remaining > 0, "Native physics deadline expired", "TIMEOUT")
                    # Reopening an embedded cache never runs Jolt. Bound verification more tightly
                    # on the qualified workloads so a 1 GiB solver arena is not reserved twice.
                    verifying_world = (phase == "verify" and profile == "large"
                                       and core["preset_id"] in {"native_physika", "native_bullet_cache"}
                                       and result["workflow"]["body_count"] <= 10010
                                       and staging.stat().st_size <= 128 * 1024**2)
                    phase_profile = "standard" if verifying_world else profile
                    wait_until = min(deadline, time.monotonic() + 45)
                    while True:
                        stats = run_worker(blender, worker, job, phase, remaining, phase_profile,
                                           watch_paths=watched, cancel_check=cancel_check)
                        if (phase != "verify" or core["preset_id"] not in {"native_physika", "native_bullet_cache"}
                                or stats.get("stop_reason") != "desktop_admission"
                                or time.monotonic() + 3 >= wait_until):
                            break
                        time.sleep(2)
                        require(not cancel_check or not cancel_check(), "Native job cancelled before retry", "CANCELLED")
                        remaining = deadline - time.monotonic()
                    resources[phase] = stats
                    atomic_json(job / "resources.json", resources)
                    return worker_result(job, phase, stats)

                fracture_bake = core["preset_id"] == "native_destruction" and operation == "bake"
                if fracture_bake:
                    # Record names only. Never traverse or charge a neighbouring job's cache.
                    existing = {p.name.casefold() for p in output.parent.iterdir()
                                if p.name.casefold().startswith(("physika_dust_", "physika_debris_"))}
                result = execute("run")
                checked_identity = None
                verification = None
                if staging:
                    # A DELETE-capable handle prevents Blender from opening the file on Windows.
                    with FileGuard(staging) as reading:
                        checked_identity = reading.identity()
                        verification = execute("verify")
                require(source_guard.sha256() == before, "The source .blend changed during the job", "CONFLICT")
                require(not cancel_check or not cancel_check(), "Native job cancelled before publication", "CANCELLED")
                artifacts = {"job_directory": str(job), "receipt": str(job / "result.json"),
                             "resources": str(job / "resources.json")}
                result.update(input_blend=str(source), input_sha256=before, input_unchanged=True,
                              implementation_version=VERSION, resource_profile=profile, resource_evidence=resources)
                if verification:
                    result["independent_cold_reopen"] = verification
                if staging:
                    with FileGuard(staging, renameable=True) as publication:
                        signature = publication.sha256()
                        require(publication.identity() == checked_identity and verification["sha256"] == signature,
                                "The cold-verified candidate changed", "CONFLICT")
                        if fracture_bake:
                            _guard_fracture_publication(guards, job, output, signature, result, existing,
                                                        deadline, cancel_check)
                        publication.rename_new(output)
                    result.update(output_blend=str(output), output_sha256=signature)
                    artifacts["blend"] = str(output)
                response = envelope(command, job_id, result, artifacts=artifacts)
                atomic_json(job / "result.json", response)
    except (Failure, OSError, ValueError, RuntimeError) as exc:
        code = exc.code if isinstance(exc, Failure) else ("IO_ERROR" if isinstance(exc, OSError) else "WORKER_FAILED")
        details = {"job_directory": str(job), "receipt": str(job / "result.json")} if job else {}
        if resources and job:
            details["resources"] = str(job / "resources.json")
        if staging and staging.exists():
            details["unpublished_candidate"] = str(staging)
        response = envelope(command, job.name if job else None, error={"code": code, "message": str(exc)}, artifacts=details)
        if job:
            atomic_json(job / "result.json", response)
        return response, CODES.get(code, CODES["WORKER_FAILED"])
    return response, 0
