# 接口与证据索引

操作流程见 [SKILL.md](../SKILL.md)。以下路径相对于源码包根目录。

- 随包原生 CLI 位于 `tools/physics_nodes_workflow_addon/blenderctl.ps1`，安装包内为根目录的 `blenderctl.ps1`。它仅接受 `physics run` 和[三个原生刚体预设](destruction.md)。接口限定见同目录的 `_native_cli/physics_native.py` 和 `fracture_recipe.py`。
- [Physika 0.2.1](https://github.com/voyager-so/physika/tree/v0.2.1) 的版本与文件散列见插件内 `physika-lock.json`，许可见 `_physika/LICENSE` 和 `_physika/bin/`。保留同版引擎、编解码库及声明文件。
- 几何节点 CLI 为 `tools/physics_workflow_cli_v1/cli.py`。运行 `python -B tools/physics_workflow_cli_v1/cli.py describe`。接口 `BLENDER_PHYSICS_WORKFLOW_CONTRACT_V1`，请求 `schema_version` 为 `1.0`。
- 几何与属性证据为 `physics-geometry-evidence-v2`，交付清单为 `pnw.export.delivery/1`，候选恢复清单为 `pnw.workflow.resume_plan` 版本 1。原生流体密度清单为 `pnw.native-density-sequence/1`。
- 公开文档见 `docs/CONTRACT.md`、`docs/VALIDATION.md`、`docs/STAGE-VALIDATION.md`、`docs/DIAGNOSTICS-VALIDATION.md`。其中的版本和测试条件分别对应当时的宿主与场景。

## 既有几何节点评估

- **已验证代表规模**：200 球容器/坡道/帧 12 触发 250 帧静置与冷重开、2000 球稀疏输入 250 帧、10000 顶点旗布 120 帧（8 子步 × 64 约束迭代）、42 顶点弹性壳 120 帧局部形变恢复、52520 粒子 250 帧与第 4 帧闭合网格表面 OpenVDB 读回、箱体倾倒临界角对照 120 帧及可见面板修改重烘冷重开。
- **旧几何节点路线的边界**：布料剪切与自碰撞、完整实心柔体体积与内部压力、任意复杂接触岛普遍静置、中间帧断点续算及跨主机锁尚无通用验收。真实容器填充与固定气体域 `density` VDB 已按 [5.3 原生流体路线](native-fluid.md) 实跑。容器闭合表面体积是几何量测，已交付的烟气序列为 `density`。
