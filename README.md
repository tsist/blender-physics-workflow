# Blender Physics Workflow — 1.0.0-rc.3

[简体中文](README.zh-CN.md) · [Release files](https://github.com/tsist/blender-physics-workflow/releases/tag/v1.0.0-rc.3) · [Destruction guide](skills/blender-physics-workflow/references/destruction.md) · [Validation](docs/VALIDATION.md)

Build a breakable beam, chip a solid on impact, or bake an existing rigid world in Blender. This release candidate bundles **Physika 0.2.1** and a **Windows native CLI** with the extension. The supported host for these workflows is **Windows x64, Blender 5.3.0 build `02f0899d78e3`, PowerShell 7 (`pwsh`)**. The workbench and Blender integration are licensed under [GPL-3.0-or-later](LICENSE). Keep the included engine licenses and notices with the package.

## Install and try a shot

The destruction panel looks for PowerShell 7 at `%ProgramFiles%\PowerShell\7\pwsh.exe` (standard MSI installation). For command-line use, you can invoke a trusted PowerShell 7 executable by its full path.

1. Download `physics_nodes_workflow_addon-1.0.0-rc.3.zip` and compare its SHA-256 with `SHA256SUMS`. Use the extension ZIP for installation. The source and skill ZIPs have separate purposes.
2. In Blender, choose **Edit → Preferences → Get Extensions → menu → Install from Disk** and enable **物理模拟工作台**. The package runs a local executable and writes bake caches. No separate Physika installation is needed.
3. Open a saved working copy in Object Mode. In the 3D View, press `N` and open **P·物理 → 刚体破坏 · 返修** (rigid destruction and revision). Select a closed, standalone target mesh in an authored rigid world. Load the source settings, choose the mode and material, then use **短预览** (short preview) before **全烘另存** (save a full bake separately). The panel calls the launcher in the same package.
4. Keep the unbaked source for changes. For playback, move the baked `.blend` together with any `physika_debris_*` and `physika_dust_*` directories, preserving relative paths. Reopen in a fresh Blender process and check contacts, fragment visibility and effect timing. Use a rendered view or Cycles to see volume density.

## Choose a workflow

| Goal | Entry point |
|---|---|
| Break a structure under load or chip a solid on successive impacts | [`native_destruction`](skills/blender-physics-workflow/references/destruction.md) with `precut` or `impact`. Concrete, stone, wood and glass presets. Optional PC2 debris and OpenVDB dust. |
| Bake an existing rigid world, including its animated colliders | `native_physika` or `native_bullet_cache` with `native_setup.world` set to `SCENE`. Each writes an embedded whole-world cache. |
| Set up native cloth or Bullet bodies and export editable motion | [`native_cloth` and `native_rigid_body`](skills/blender-physics-workflow/references/native-point-cache.md). |
| Bake Mantaflow liquid or smoke | [Native Fluid](skills/blender-physics-workflow/references/native-fluid.md) supports editable liquid frames, guided gas and density OpenVDB sequences. |
| Edit a simulation node graph | [Geometry Nodes](docs/CONTRACT.md) covers sphere proxies, cloth, rope, elastic shells, planar tipping, particles and surface reconstruction. |

Keep existing Bullet and Geometry Nodes projects on their current solver unless you choose to compare new copies. A graph upgrade may require **Rebuild**. Back up old projects first, especially v0.1.0 projects. Rebuild retains the old wrapper. Installation alone leaves existing graphs and cache validity unchanged. For Geometry Nodes, select a preset, use **构建或更新物理工作流** (Build / Update), **烘焙到磁盘** (Bake to Disk) and **检查模拟** (Inspect Simulation), then save the project with its cache.

## Command lines

**Windows native jobs.** This launcher accepts only `native_destruction`, `native_physika` and `native_bullet_cache`. Use the add-on panels for native cloth, per-object Bullet and fluids. From the extracted extension root containing `blenderctl.ps1`, set `BLENDER_PATH` to the absolute path of the verified `blender.exe`. Prepare your [request JSON](skills/blender-physics-workflow/references/destruction.md) and use a new output path.

```powershell
$blender = (Resolve-Path -LiteralPath $env:BLENDER_PATH).Path
$request = (Resolve-Path -LiteralPath ./request.json).Path
$jobs = Join-Path (Split-Path $request) ("jobs-" + [guid]::NewGuid().ToString("N"))
pwsh -File ./blenderctl.ps1 --blender $blender --jobs-dir $jobs physics run --request $request --timeout-seconds 450
```

**Geometry Nodes jobs.** From the source checkout or `blender-physics-workflow-1.0.0-rc.3-source.zip`, use Python 3.12 or 3.13 with `BLENDER_PATH` set. The last command is for recovery, with `$manifest` set to an existing absolute `resume_plan.json` path.

```powershell
python -B tools/physics_workflow_cli_v1/cli.py describe
python -B tools/physics_workflow_cli_v1/cli.py run --request ./request.json --jobs-dir ./jobs
python -B tools/physics_workflow_cli_v1/cli.py resume --manifest $manifest
```

The source CLI also supports sweeps, batches, status, cooperative cancellation, static mesh, Alembic and surface OpenVDB exports. Resume checks completed candidates and replays incomplete candidates from their original inputs. The owning process confirms cancellation.

## Companion skill and release checks

Extract `blender-physics-workflow-skill-1.0.0-rc.3.zip` into the assistant's skills directory, keeping the `blender-physics-workflow` folder and license together. See [installation](skills/README.md) and [SKILL.md](skills/blender-physics-workflow/SKILL.md). The skill provides instructions only. Tell the assistant where the extension and source trees are located.

```powershell
python -B scripts/verify_release.py
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B scripts/build_release.py --output ./dist
```

These commands run from the source root. The release includes three licensed archives and `SHA256SUMS`. Source checks and archive verification do not establish physical accuracy. [Validation](docs/VALIDATION.md) separates Blender results from engine-only tests and earlier [Geometry Nodes](docs/STAGE-VALIDATION.md) and [diagnostics](docs/DIAGNOSTICS-VALIDATION.md) checks. Particle surfaces lack an incompressibility solve, elastic shells represent surfaces, and planar tipping only supports XZ motion and Y rotation on horizontal ground without box-to-box contact.

Linux x86-64: [build and install the native offline extension](docs/LINUX.md).
