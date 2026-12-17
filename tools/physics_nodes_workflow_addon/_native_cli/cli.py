# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone, machine-readable entry point for rigid physics jobs."""
import json
import os
from pathlib import Path
import platform
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from physics_native import Parser, clean_path, execute_run, require
from protocol import CODES, Failure, envelope, read_json


def main(argv):
    parser = Parser(prog="blenderctl.ps1", allow_abbrev=False)
    parser.add_argument("--blender", required=True)
    parser.add_argument("--jobs-dir", required=True)
    parser.add_argument("domain", choices=["physics"])
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--request", required=True)
    parser.add_argument("--timeout-seconds", type=float, default=300)
    try:
        args = parser.parse_args(argv)
        require(os.name == "nt" and sys.maxsize > 2**32 and platform.machine().lower() in {"amd64", "x86_64"},
                "Requires Windows x64", "UNSUPPORTED")
        blender = clean_path(args.blender, "blender", ".exe")
        require(blender.name.lower() == "blender.exe" and blender.is_file(), "Select blender.exe", "NOT_FOUND")
        jobs = clean_path(args.jobs_dir, "jobs directory")
        payload = read_json(clean_path(args.request, "request", ".json"))
        result, code = execute_run(blender, payload, jobs, args.timeout_seconds)
    except (Failure, OSError, ValueError, RuntimeError) as exc:
        key = exc.code if isinstance(exc, Failure) else ("IO_ERROR" if isinstance(exc, OSError) else "INVALID_REQUEST")
        result = envelope(error={"code": key, "message": str(exc)})
        code = CODES.get(key, CODES["WORKER_FAILED"])
    # The UI uses the subcommand. The on-disk receipt retains the qualified command.
    print(json.dumps({**result, "command": "run"}, ensure_ascii=True, allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
