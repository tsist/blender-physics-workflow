# Linux x86-64 / Blender 5.3

The Linux extension includes the official Physika 0.2.1 Linux solver, the native
VSIM codec, all Python adapters and license notices. The Windows package is
unchanged. Blender chooses the matching extension by its platform manifest.
Install the **Linux** ZIP from disk. Do not install the GitHub source ZIP or
substitute only the executable. No network is required to use the built ZIP.

## Reproduce the installer

From the repository root, with Python 3.12+:

```sh
curl --fail --location --output physika-0.2.1-linux-x64.zip \
  https://github.com/voyager-so/physika/releases/download/v0.2.1/physika-0.2.1-linux-x64.zip
python -B scripts/build_linux_release.py --physika-zip physika-0.2.1-linux-x64.zip --output dist
```

The builder validates the archive SHA-256, then every vendored member against
the Linux lock. The generated ZIP contains neither a Windows binary nor an
additional API wheel. File order, timestamps and executable permissions are fixed.
The runtime verifies the pinned Linux lock and its resources before loading
the engine. A wrong-platform package is an error, not a solver fallback.

The bundled PowerShell standalone transaction launcher and its fracture
publication UI require the Windows Job Object backend. Do not use them on
Linux. The installable add-on, native solver and verified project workflows are
separate from this supervisor. Linux shows a read-only result panel rather than
offering a PowerShell action it cannot execute. Native destruction publication
needs an enforced process-tree cap before the scene opens, the original storage
and memory reserves, and protected cache and scene publication.

## Verification

In a new Linux profile, install the inner extension ZIP from the
`physics-linux-x64` Actions artifact. Run these from the repository root using a
Blender 5.3.0 executable (replace the filename with the built ZIP if needed):

```sh
export BLENDER_USER_RESOURCES="$(mktemp -d)"
export BLENDER_PATH=/absolute/path/to/blender
proof="$(mktemp -d)"
"$BLENDER_PATH" -b --command extension install-file dist/physics_nodes_workflow_addon-1.0.0-rc.3-linux-x64.zip --repo user_default --enable
for phase in bake inspect; do
  "$BLENDER_PATH" -b -t 2 --offline-mode --disable-autoexec --python-exit-code 1 \
    -P tests/blender/linux_physika_roundtrip.py -- "$phase" "$proof" || exit 1
done
```

The native falling-body case checks six frames and an independently reopened
embedded cache. Separately, the public Geometry Nodes CLI's `rigid_drop_pack`
was built on a clean mesh, baked with `bake: true` for six frames, and passed
`verify_cold_reopen: true`. Use separate meshes for the two solvers.
