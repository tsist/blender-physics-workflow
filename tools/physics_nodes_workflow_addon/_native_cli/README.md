# Rigid physics command line

Use the extension's own `blenderctl.ps1` from PowerShell 7 on Windows x64. It uses
the Python interpreter shipped next to Blender 5.3.0 build `02f0899d78e3`. Keep the
extension together, including its engine, release lock, and this directory. No
separate Python install is needed. Use trusted local files and installations.

## Bake a rigid world

Set `$blender` to the absolute path of your Blender executable and `$scene` to
the absolute path of a saved, unbaked .blend. Use an enabled rigid world with
at least one active body, internal point cache, frame step 1, metre units and
no time remapping. Replace `Crate` with a member of that world. Run from the
extension directory. Each invocation makes a fresh folder beside the source.

```powershell
$dir = (New-Item -ItemType Directory -Path (Join-Path (Split-Path $scene) ([guid]::NewGuid().ToString('N')))).FullName
$request = Join-Path $dir 'request.json'
$spec = @{
    preset_id = 'native_physika'
    operation = 'bake'
    target_object = 'Crate'
    input_blend = $scene
    expected_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $scene).Hash
    output_blend = Join-Path $dir 'baked.blend'
    parameters = @{ frame_start = 1; frame_end = 96 }
    native_setup = @{ world = 'SCENE' }
    resource_profile = 'large'
}
$spec | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $request -Encoding utf8NoBOM
& .\blenderctl.ps1 --blender $blender --jobs-dir (Join-Path $dir 'jobs') physics run --request $request --timeout-seconds 7200
```

Use `native_bullet_cache` in place of `native_physika` for Blender Bullet.
The two presets bake the entire authored world and store the rigid cache in the
new .blend. There is no automatic solver fallback.

## Build and bake destruction

Use the same example with a closed mesh target in a prepared rigid scene with
ground and supports. Replace the two fields before serializing the request.

```powershell
$spec.preset_id = 'native_destruction'
$spec.native_setup = @{ recipe = @{ mode = 'precut'; count = 36; material = 'concrete'; seed = 7 } }
```

Use `operation = 'build'` first to save an editable, unbaked source. To bake,
make a new request with that copy as `input_blend`, recalculate its SHA-256,
choose a new output name, and set `operation = 'bake'`. An empty recipe
`@{ recipe = @{} }` reuses the saved settings. For impact cuts use
`@{ recipe = @{ mode = 'impact'; min_size = 0.12 } }` with a collision in
the selected range. Review the returned break events and warnings. A valid
cache can contain no break. Keep generated `physika_debris_*` and
`physika_dust_*` folders beside the baked .blend when moving it.

For any preset, use `operation = 'inspect'` with the saved result as input,
its hash, the same target and frame range, and **omit** `output_blend`.
Inspection does not save a file.

## Verification and recovery

Use absolute paths without links or parent traversal. Output directories
must exist and output files must be new. The optional `expected_sha256` pins
the input. Both writing operations reopen the candidate in another Blender
process, compare saved state, and verify the file identity and SHA-256 before
a non-replacing rename. This is a local synchronous command.

The exit code is zero on success. Standard output is one JSON object with
`command="run"` and `ok`. The job's `result.json` uses `command="physics.run"`.
When a job exists, see `artifacts.job_directory`, `resources.json` and the
per-phase logs. A reported `unpublished_candidate` is unverified. Retry from
the last known good unbaked source into a fresh folder.

Only one supervised job can use the workstation slot at a time. At admission
allow 30 GiB free disk on each relevant volume, 12 GiB free commit and free
RAM of 6 GiB plus the profile limit and 512 MiB. Physika and destruction
bakes require at least `standard` (1536 MiB), with `large` (3072 MiB) and
`production` (6144 MiB) available. Their respective job disk limits are
512 MiB, 2 GiB and 8 GiB. External PC2/VDB files are charged at publication.
If admission fails, check the reported shortages before retrying. For
resource stops shorten the frame range or reduce fracture and dust detail.
