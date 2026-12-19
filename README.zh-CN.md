# Blender 物理工作流 — 1.0.0-rc.3

[English](README.md) · [下载发布包](https://github.com/tsist/blender-physics-workflow/releases/tag/v1.0.0-rc.3) · [破坏操作指南](skills/blender-physics-workflow/references/destruction.md) · [验证范围](docs/VALIDATION.md)

在 Blender 中制作承重梁坍塌、连续撞击崩口，或烘焙已有刚体世界。本候选版在插件包中附带 **Physika 0.2.1** 和 **Windows 原生命令行**。新流程支持 **Windows x64、Blender 5.3.0 构建 `02f0899d78e3`、PowerShell 7（`pwsh`）**。工作台和 Blender 适配层使用 [GPL-3.0-or-later](LICENSE)，分发时请一并保留引擎许可证和声明。

## 安装和试做镜头

破坏面板从标准 MSI 安装路径 `%ProgramFiles%\PowerShell\7\pwsh.exe` 启动 PowerShell 7。单独使用命令行时，也可以直接指定可信的 PowerShell 7 可执行文件完整路径。

1. 下载 `physics_nodes_workflow_addon-1.0.0-rc.3.zip`，按 `SHA256SUMS` 核对 SHA-256。安装时选择插件 ZIP，源码包和技能包另有用途。
2. 在 Blender 中打开**编辑 → 偏好设置 → 获取扩展 → 菜单 → 从磁盘安装**，启用**物理模拟工作台**。插件会运行本地引擎并写入缓存，无需另装 Physika。
3. 在物体模式打开已保存的工作副本。选择刚体世界中的独立闭合目标网格，按 `N` 打开三维视图侧栏的 **P·物理 → 刚体破坏 · 返修**。读取源设置，选择模式和材料，先做**短预览**，再用**全烘另存**。面板自动调用同包启动器。
4. 保留未烘焙的源副本用于返修。移动回放工程时，将生成的 `physika_debris_*` 和 `physika_dust_*` 目录随 `.blend` 一起移动，保持相对路径。用新进程重新打开，检查碰撞接触、碎块显隐和特效时机。查看体积密度时使用渲染视图或 Cycles。

## 选择制作流程

| 需要的效果 | 入口 |
|---|---|
| 承重结构破坏、连续撞击局部崩口 | [`native_destruction`](skills/blender-physics-workflow/references/destruction.md) 的 `precut` 或 `impact` 模式。支持混凝土、石材、木材、玻璃，可分别开启 PC2 碎屑和 OpenVDB 扬尘。 |
| 烘焙已有刚体世界及动画碰撞体 | `native_physika` 或 `native_bullet_cache`，将 `native_setup.world` 设为 `SCENE`，输出内嵌的整场缓存。 |
| 配置原生布料、Bullet 刚体或导出可编辑动作 | [`native_cloth` 和 `native_rigid_body`](skills/blender-physics-workflow/references/native-point-cache.md)。 |
| 烘焙 Mantaflow 液体或烟气 | [原生流体](skills/blender-physics-workflow/references/native-fluid.md)支持可编辑液体定格、烟气导向和密度 OpenVDB 序列。 |
| 编辑模拟节点图 | [几何节点](docs/CONTRACT.md)提供球代理、布料、绳索、弹性壳、平面倾倒、粒子与表面重建。 |

已有 Bullet 和几何节点工程沿用原求解器。如需对照，在新副本中切换。升级旧节点图前先备份工程，尤其是 v0.1.0 的工程。显式 **Rebuild** 会保留旧包装节点组。安装本身不会重建旧图或使旧缓存生效。几何节点工作流在选择预设后执行 **构建或更新物理工作流 → 烘焙到磁盘 → 检查模拟**，再随缓存保存工程。

## 命令行

**Windows 原生作业**只接受 `native_destruction`、`native_physika` 和 `native_bullet_cache`。原生布料、逐对象 Bullet 和流体请从插件面板操作。在解压后包含 `blenderctl.ps1` 的插件根目录执行。把环境变量 `BLENDER_PATH` 设为已核验的 `blender.exe` 绝对路径。准备[请求 JSON](skills/blender-physics-workflow/references/destruction.md)，填写全新的输出路径。

```powershell
$blender = (Resolve-Path -LiteralPath $env:BLENDER_PATH).Path
$request = (Resolve-Path -LiteralPath ./request.json).Path
$jobs = Join-Path (Split-Path $request) ("jobs-" + [guid]::NewGuid().ToString("N"))
pwsh -File ./blenderctl.ps1 --blender $blender --jobs-dir $jobs physics run --request $request --timeout-seconds 450
```

**几何节点作业**在源码仓库或解压的 `blender-physics-workflow-1.0.0-rc.3-source.zip` 根目录执行，使用 Python 3.12 或 3.13，并设置 `BLENDER_PATH`。末行只在恢复时使用，`$manifest` 填已有 `resume_plan.json` 的绝对路径。

```powershell
python -B tools/physics_workflow_cli_v1/cli.py describe
python -B tools/physics_workflow_cli_v1/cli.py run --request ./request.json --jobs-dir ./jobs
python -B tools/physics_workflow_cli_v1/cli.py resume --manifest $manifest
```

源码 CLI 还支持参数扫描、批处理、状态查询、协作取消，以及静态网格、Alembic 和表面 OpenVDB 导出。取消由原执行进程确认终态。恢复先校验已完成候选，再从原始输入重算未完成候选。

## 配套技能与发布检查

将 `blender-physics-workflow-skill-1.0.0-rc.3.zip` 中的 `blender-physics-workflow` 文件夹连同许可证放到助手技能目录。详见[安装步骤](skills/README.md)和[技能正文](skills/blender-physics-workflow/SKILL.md)。技能包仅包含操作说明，需向助手提供插件及源码目录位置。

```powershell
python -B scripts/verify_release.py
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B scripts/build_release.py --output ./dist
```

以上命令在源码根目录执行。发布包提供三份带许可证的 ZIP 和 `SHA256SUMS`。源码和归档检查只验证相应文件。[验证记录](docs/VALIDATION.md)区分了 Blender 实测、单独引擎测试以及早期的[几何节点评估](docs/STAGE-VALIDATION.md)和[诊断验证](docs/DIAGNOSTICS-VALIDATION.md)。粒子表面不求解不可压缩流体，弹性壳仅表示表面，平面倾倒只覆盖水平地面上的 XZ 平移和 Y 旋转，不含箱体间碰撞。

Linux x86-64：[构建和安装离线原生扩展](docs/LINUX.md)。
