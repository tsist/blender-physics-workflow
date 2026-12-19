# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce a Linux-only, offline physics workbench from a pinned upstream archive.

The build input is an explicit file; install and bake never download anything.
"""
import argparse
import io
import json
from pathlib import Path
import sys
import zipfile

sys.dont_write_bytecode = True
from verify_release import ADDON_DIR, ROOT, load_publication, safe_file, sha, verify


def build_linux(vendor_zip, output):
    verify()
    pub = load_publication()
    lock_file = "physika-linux-lock.json"
    lock = json.loads(safe_file(ROOT, ADDON_DIR + lock_file).read_bytes())
    raw = Path(vendor_zip).read_bytes()
    if sha(raw) != lock["sha256"]:
        raise ValueError("Wrong upstream archive SHA-256")
    entries = {}
    for row in pub["files"]:
        name = row["file"]
        if not name.startswith(ADDON_DIR):
            continue
        member = name[len(ADDON_DIR):]
        if member.startswith("_physika/") or member == "physika-lock.json":
            continue
        entries[member] = safe_file(ROOT, name).read_bytes()
    entries["LICENSE"] = safe_file(ROOT, "LICENSE").read_bytes()
    manifest = entries["blender_manifest.toml"]
    windows = b'platforms = ["windows-x64"]'
    if manifest.count(windows) != 1:
        raise ValueError("Review the changed extension manifest before packaging Linux")
    entries["blender_manifest.toml"] = manifest.replace(windows, b'platforms = ["linux-x64"]')
    with zipfile.ZipFile(io.BytesIO(raw)) as upstream:
        for name, expected in lock["files"].items():
            data = upstream.read(name)
            if sha(data) != expected:
                raise ValueError("Wrong Physika resource: " + name)
            entries["_physika/" + name] = data
    engine = "_physika/bin/linux-x64/physika_engine"
    if engine not in entries:
        raise ValueError("The Linux engine is absent")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as release:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name == engine else 0o100644) << 16
            release.writestr(info, entries[name])
    data = buf.getvalue()
    output.mkdir(exist_ok=True, parents=True)
    path = output / f"physics_nodes_workflow_addon-{pub['addon']}-linux-x64.zip"
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)
    if path.read_bytes() != data:
        raise ValueError("Refusing to replace a different Linux artifact")
    return {"artifact": path.name, "sha256": sha(data), "bytes": len(data), "entries": len(entries)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--physika-zip", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    opts = cli.parse_args()
    print(json.dumps(build_linux(opts.physika_zip, opts.output)))
