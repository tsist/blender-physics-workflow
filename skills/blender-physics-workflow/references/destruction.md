# Rigid destruction and whole-world baking · 刚体破坏与整场烘焙

**1.0.0-rc.3** · Windows x64 · Blender 5.3.0 (`02f0899d78e3`) · PowerShell 7 · [Physika v0.2.1](https://github.com/voyager-so/physika/tree/v0.2.1)

## Prepare the source · 准备源工程

Save a local, writable working copy in Object Mode. Use one metre per Blender unit, a 1:1 time map and an enabled rigid world with an internal, unbaked cache at step 1. Author a ground, supports and any animated rigid colliders. Use at least two frames. For destruction, select a single intact, visible, closed mesh with outward normals. Apply scale and modifiers to the copy. Remove parenting, children, target animation, joints, shape keys and locked axes. A target without a rigid body can be prepared by the workbench. Avoid existing breakable bonds and effects in this source.

在物体模式另存可写源副本。每单位 1 米，时间映射 1:1，启用刚体世界，使用未烘焙的内部缓存，步长 1。先设置地面、支座和动画碰撞体，至少保留两帧。破坏模式一次选择一个可见、封闭、法线向外的完整实体。仅在副本上应用缩放和修改器，解除目标的父子关系、动画、关节、形态键和轴锁定。工作台可为目标添加刚体。源场景应清除其他可断连接和已生成效果。

| Preset | Use / 用法 | Operations |
|---|---|---|
| `native_destruction` | Save or reuse `native_setup.recipe` for the target / 为目标保存或复用配方 | `build`, `bake`, `inspect` |
| `native_physika` | Bake the authored world with Physika / 用 Physika 烘焙已有刚体世界 | `bake`, `inspect` |
| `native_bullet_cache` | Bake the same source with Bullet / 从同一源另存 Bullet 对照 | `bake`, `inspect` |

For either whole-world preset use `"native_setup":{"world":"SCENE"}`. Select an existing rigid member of the current view layer. Include at least one active body. The target selects the world and **all members** participate. These two presets store transforms in the embedded Blender cache. Use a new output for each comparison.

整场模式使用 `"native_setup":{"world":"SCENE"}`，在当前视图层选择刚体世界的已有成员，整个世界至少包含一个主动刚体。求解范围覆盖**全体成员**，变换保存在 Blender 内嵌缓存。对照时分别指定新的输出路径。

## Bake from PowerShell 7 · 从命令行烘焙

Run from the extracted **extension root** next to `blenderctl.ps1`. The launcher uses Python from the selected Blender distribution. Set `BLENDER_PATH` to the absolute executable path and `SHOT_SOURCE` to your saved source file. Replace `Target` with the actual object name. This example writes the request beside the source and creates a fresh directory per run.

在解压后的**插件根目录**运行，即 `blenderctl.ps1` 所在处。启动器使用所选 Blender 自带的 Python。请将环境变量 `BLENDER_PATH` 和 `SHOT_SOURCE` 分别设为程序和源工程的绝对路径，用真实对象名替换 `Target`。每次运行会在源文件旁新建独立目录。

```powershell
$blender = (Resolve-Path -LiteralPath $env:BLENDER_PATH).Path
$source = (Resolve-Path -LiteralPath $env:SHOT_SOURCE).Path
$work = Join-Path (Split-Path $source) ("take-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
$jobs = Join-Path $work 'jobs'
$request = Join-Path $work 'request.json'
$spec = @{
    operation = 'bake'
    preset_id = 'native_destruction'
    input_blend = $source
    expected_sha256 = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
    output_blend = (Join-Path $work 'play.blend')
    target_object = 'Target'
    resource_profile = 'standard'
    parameters = @{ frame_start = 1; frame_end = 96 }
    native_setup = @{ recipe = @{
        mode = 'precut'; material = 'concrete'; count = 36
        strength = 1.0; seed = 7; debris = $false; dust = $false
    } }
}
$spec | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $request -Encoding utf8
pwsh -File ./blenderctl.ps1 --blender $blender --jobs-dir $jobs physics run --request $request --timeout-seconds 450
if ($LASTEXITCODE) { throw "Check job receipts in $jobs" }
```

Use `build` to save an unbaked source with the recipe. Set `input_blend` to that source, refresh `expected_sha256` and use `recipe = @{}` to rebake saved settings. For `inspect`, supply the saved source or baked candidate, its current hash, original target and frame range. Omit `output_blend`. Always use a new request file. Look at `ok`, `data.independent_cold_reopen` for written projects, and `artifacts`. Keep `result.json` and `resources.json`.

用 `build` 另存带配方的未烘焙源。重烘时将 `input_blend` 指向该源，更新 `expected_sha256`，以 `recipe = @{}` 沿用保存的设置。只读 `inspect` 时输入已保存源或回放工程，提供当前散列、原目标和帧域，省略 `output_blend`。每次另存请求文件，核对 `ok`、写入工程的 `data.independent_cold_reopen` 和 `artifacts`，保留 `result.json`、`resources.json`。

## Recipe changes · 配方调整

- **Precut / 预切** — `count` controls fracture sites. `detail` and `relief` control cut geometry. `zones` multiplies connection strength in world-space intervals. For example `[{"axis":"X","min":-3,"max":-1.9,"factor":2}]` doubles strength over [−3, −1.9) m. Overlaps multiply. Use names from `groups.pieces` for editable `keys` copies. Reselect names when the cut changes. 按世界坐标设定强度区间，左闭右开，重叠倍率相乘。切割方案变化后重新选取转关键帧的碎块。
- **Impact / 撞击** — On a fresh source replace the entire recipe with `@{ mode='impact'; material='concrete'; seed=13; min_size=0.055; strength=12 }`. Use an animated striker and physical support around the target. `min_size` is in metres. Leave `zones` and `keys` empty. Inspect the surviving mass and surface around each hit. 使用运动投射物和真实挡边支承独立块体。每次撞击后检查残余质量、外围稳定性和新增缺损。上述参数来自特定镜头，换场景后需重新试算。
- **Materials / 材料** — `concrete`, `stone`, `wood`, `glass`. Use `mass_mode=DENSITY` with `density` in kg/m³ or `TOTAL_MASS` with `total_mass` in kg. `friction`, `roughness` and `strength` adjust contact, cut appearance and failure. Exterior materials and UVs are retained. 外表面沿用原材质与 UV。石材的次级碎屑和引擎扬尘使用混凝土参数。
- **Timing / 时机** — `trigger` names one animated kinematic body. Its action shifts by `trigger_frame - reference_frame` in the bake copy. Other drivers follow the authored animation. 只在烘焙副本上平移指定运动刚体的动作。首裂由受力决定，可能早于肉眼可见的裂口。
- **Effects / 效果** — Enable `debris` and `dust` independently. Adjust `debris_amount`, `dust_amount` and `voxel` (m). For impact, `impact_dust=EVENT` uses fracture events, settling, drag and diffusion. `ENGINE` uses engine dust. 事件扬尘没有流体反馈。确认 PC2 内有运动，OpenVDB 的 `density` 在预期帧有非零值。
- **Revision / 返修** — Open **P·物理 → 刚体破坏 · 返修** on the saved source. Read the settings, edit, preview and bake to a new copy. Invalidated groups describe affected work. A new bake recomputes the candidate. 在源副本上读取设置，依次使用**设置另存为源副本**、**短预览**、**全烘另存**。失效列表用于定位影响，实际重烘会完整计算该候选。

## Resource checks and delivery · 资源与交付

Physika bakes require at least `standard`. This profile checks for 8 GiB free RAM, 12 GiB available commit and 30 GiB free disk at launch. Check `resources.json` for the actual shortage. Choose a larger profile for larger jobs and retry to a new path. Use the entire matched package. Restore it if the lock or binary checks fail.

Physika 烘焙至少选 `standard` 档。启动前检查 8 GiB 可用物理内存、12 GiB 可用提交量和 30 GiB 磁盘余量。资源不足时查询 `resources.json`，必要时改用更高档位并另存新输出。引擎或编解码校验失败时恢复同版完整包。

Keep the baked project and any `physika_debris_*` (PC2) and `physika_dust_*` (OpenVDB) folders together. Preserve relative paths. Inspect the moved copy in a new Blender process, seek across impact frames in both directions and render a representative frame. Keep the editable unbaked source separately.

交付时保持回放工程与 PC2、OpenVDB 目录的相对位置。另起进程打开迁移副本，前后跳转撞击帧并渲染代表画面。可编辑的未烘焙源另行保留。
