# Blender 5.3 原生液体与烟气

Windows Blender `5.3.0` 构建 `02f0899d78e3` 的当前候选版共享一个插件源码。液体使用 `native_liquid`，烟气用 `native_gas`。可以用已保存的域，缓存设为 All 或 Modular、帧偏移 0。液体开启 Mesh，烟气采用 OpenVDB 数据。若要交固定变换的烟气导向序列，关闭 Adaptive Domain。较早的粒子和表面重建流程仍用各自的 `GN_NATIVE` 预设。

## 面板操作与内部字段

从 **P·物理** 的原生流体区域进入。选择已保存工作副本中的有效域，或选择发射网格创建新域。以下字段说明工作台内部操作，便于查阅源码与核验结果。随包刚体启动器不接收流体请求。

| 目的 | 操作与输出 |
| --- | --- |
| 查域、帧域、域身份和缓存代次 | `inspect`。从 `data.inspection` 读 `cache_state`、`cache_valid` 和 `generation` |
| 接管、调参、重烘、分离、接回烟导向 | `build`、`adopt`、`parameters`、`bake`、`invalidate_cache`、`guide_density`。各写一个新的绝对 `output_blend`。`parameters` 可给对应预设的 `native_settings` |
| 单帧出图 | `preview`，填 `preview.frame`、新的绝对 `preview.path`，可选 `width` 128–800 和 `samples` 1–32。按工作文件内的相机出图 |
| 取液体定格 | `export`，填 `export_format: "STATIC_MESH"`、`export_frame`、新的绝对 `.blend` `export_path` |
| 交烟气 | `guide_density` 创建或复用导向。`export_density` 填 `native_density.guide_name` 与新的绝对 `native_density.output_directory`。交 `FloatGrid` / `FOG_VOLUME` 的 `density`、帧号、网格变换和校验清单 |

先创建输出目录，为每次操作使用新路径。保存工作副本后另起 Blender 进程，核对缓存位置、域设置和代表帧。

## 从裸网格搭域

在带场景框架的源工作副本上给 `target_object` 一个尚未占用的名字，给 `modifier_name` 一个域修改器名，用 `build` 搭域或用 `bake` 搭域并烘焙。增加下面的请求字段，网格和风场名称按保存的场景填写。

```json
{
  "native_setup": {
    "inflows": ["Emitter"],
    "effectors": ["Character Collision"],
    "domain_margin": 0.4,
    "cache_type": "MODULAR"
  },
  "force_field_objects": ["Wind"],
  "native_settings": {"resolution_max": 32, "use_noise": true, "vorticity": 0.1},
  "archive_mode": "none"
}
```

域包围盒取作用范围内逐帧求值的网格并添加余量。碰撞代理按 Armature、细分或修形、Fluid 的顺序求值。已接入的静态 Wind、Turbulence、Vortex 与逐帧蒙皮代理的几何都进入缓存依赖指纹。液体调参可给 `viscosity` 、`surface_tension` 和 `mesh_scale`。烟气调参可给 `vorticity`、`use_noise`、`noise_scale`、`noise_strength` 和 `use_adaptive_domain`。

需要更改 Modular 的表面或噪波而保留已签收数据时，将 `input_blend` 指向已烘焙副本，去掉搭域字段，提交 `operation: "bake"`、`reuse_data: true` 和相关 `native_settings`。新代次复制验证过的 Data 与 Config，液体只烘 Mesh，烟气只烘 Noise。Modular 默认不复制归档，All 默认留副本，可用 `archive_mode: "none"` 或 `"copy"` 明确选择。

## 三种示例的复查方法

下列场景说明检查方法。请使用自己的工程、域名、修改器和帧域。

### 瓶身飞溅

先看正侧视与瓶壁接触，从真实烘焙选帧。以比例编辑或雕刻修薄液翼，保留独立的定格网格供接手。重新烘焙后核对旧手修的指纹，再把候选帧固化为另一份网格。

在新进程中确认手修网格保持不变，新的定格网格对应所选帧。短档 R48 适合重算轮廓，近景薄厚与离体水滴以正侧画面复核。

### 固定透明杯

保留原始 FLIP 时间轴，在固定侧视比较进液和停流。液面高度、范围、杯外边界与闭合网格体积用真模拟采样。缝隙与折射影响水线时，可按采样单独制作晚段光学展示，注明采用帧段和原模拟证据。

样例 F36 关流，F76 至 F100 采样高差约 58.8 → 19.8 mm。晚段展示用 F60–100 的真实采样驱动形态键，真模拟末帧网格为 8,334 顶点、16,664 面。

### 绕物烟团

在完整原生气体缓存上继续调控制体或导向强度。`Rasterize Points` 把修改后的真实密度样本写回同一体素变换。细丝在派生节点图上继续编辑。固定灯光和相机，原生与引导各出同一帧，并从斜角核对烟与道具的空间关系。

导向强度调整应保留图指纹、细丝密度参数和控制体位置。检查密度清单中的实际文件、网格变换与散列，再另开工程乱序播放。更换烟气烘焙代次后先刷新密度源，再导出至新目录。

## 面板、缓存与资源恢复

- 在原生流体区域接管保存的域并烘焙，检查缓存状态。更改原生域设置前先分离受管缓存，保留旧代次和归档。液体可取出可编辑网格，烟气可建立导向并导出密度序列。
- 先试算短区间，记录烘焙耗时、可用内存和缓存大小。资源不足时保留已提交结果，等余量恢复后换新输出路径。
- `External` 表示外部缓存。保留原工程，在未烘焙的独立工作副本建立受管代次。`stale` 或 `NATIVE_FLUID_CACHE_*` 先核身份、清单、帧与实际缓存位置。原生域属性变更可清理当前活动缓存，安全分离后再调。只在签名帧有效时预览或导出。
- 交接保存的 `.blend`、请求与回执、相关活动缓存及同代归档。导向工程可能依赖作业里的 `guide-source`。烟序列随 `density-sequence.json` 使用，其 Frame Start、Offset、Duration 和模式由清单提供。
