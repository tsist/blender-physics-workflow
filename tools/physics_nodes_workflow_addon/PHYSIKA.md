# 物理模拟工作台 · 刚体整场缓存

此候选版在 Windows x64 Blender 5.3 上提供两种显式整场烘焙。已有 Bullet 和几何节点任务沿用原设置。工作台只在请求 Physika 烘焙时加载内置引擎。无需联网，无需单独启用 Physika 扩展。性能和镜头适用性需在同一台机器、同一源工程上验证。

## 来源与许可

使用 Voyager 的 [Physika v0.2.1](https://github.com/voyager-so/physika/tree/v0.2.1)。本目录的 `physika-lock.json` 记录原始 Windows x64 发行包地址、SHA-256 和内置各文件的散列。保留上游原文件，省略对外 API wheel。上游嵌套清单用于定位原生库，不另行注册面板或安装 wheel。工作台的适配位于 `world_cache.py`。

- 工作台和 Blender 适配层适用 GPL-3.0-or-later，完整条款见 `LICENSE` 和 `_physika/LICENSE`。
- 引擎、原生编解码库及其依赖的许可和归属见 `_physika/bin/LICENSE-MIT`、`LICENSE-APACHE`、`Manifold-LICENSE.txt` 及 `NOTICE`，分发时保留全部文件。
- 仅使用完整版本。不要单换可执行文件或编解码库。回退时一并恢复之前保留的工作台与对应命令行版本，用原始工作副本重新生成候选。旧版不能执行新增预设。源工程应独立于交付缓存保留。

## 用法

先保存可重烘副本。场景应有已启用的刚体世界、至少一个主动刚体、每单位一米、逐帧的内部未烘焙点缓存。时间重映射应保持一比一。目标物必须是当前视图层中该世界的一个成员。烘焙覆盖整个世界。动态切割、碎屑与烟尘另行处理。本入口只处理刚体变换。

以下是请求格式示例。按实际路径和物体名称填写，建议补上源文件的 `expected_sha256`。在扩展根目录运行下面的命令。请把尖括号内的占位符连同尖括号替换为实际路径。

```powershell
pwsh -NoProfile -File ./blenderctl.ps1 --blender "<Blender 可执行文件绝对路径>" --jobs-dir "<作业目录绝对路径>" physics run --request "<请求文件绝对路径>" --timeout-seconds 450
```

```json
{
  "operation": "bake",
  "preset_id": "native_physika",
  "input_blend": "C:/shots/source.blend",
  "output_blend": "C:/shots/candidate.blend",
  "target_object": "Striker",
  "parameters": {"frame_start": 1, "frame_end": 100},
  "native_setup": {"world": "SCENE"},
  "resource_profile": "standard"
}
```

- 同源对照改用 `native_bullet_cache` 并指定另一新路径。只读复查使用原预设和同一帧范围，将 `operation` 改为 `inspect`，输入改成候选，去除输出路径并更新输入散列。
- 交付工程内嵌缓存，原生 Blender 可独立播放。项目版渲染回执工具不包含在独立扩展中。可直接通过 Blender 渲染已烘焙副本。
- Physika 烘焙至少使用 standard 档。命令行会检查可用内存、提交余量和磁盘，并隔离工作进程。standard 档启动门槛为 8192 MiB 可用内存。大场景可能需要更高档位。失败时检查作业的 `resources.json` 和错误回执，修复原因后仅重跑失败候选。离线包校验失败时恢复完整包，程序不会自动切换引擎。
- 随包的独立命令行支持 `native_physika`、`native_bullet_cache` 和 `native_destruction` 三个预设。完整示例与资源限制见 [刚体命令行说明](_native_cli/README.md)。
