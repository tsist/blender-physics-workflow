# Blender 5.3 原生布料与刚体

在 **P·物理** 的布料或刚体区域操作，先另存工作副本。以下字段说明插件内部请求，便于核对参数。随包 `blenderctl.ps1` 支持的整场缓存和撞击破坏见[刚体操作指南](destruction.md)。

## 原生角色布料

`preset_id` 填 `native_cloth`，`target_object` 填主要服装。示例请求字段如下。

```json
{
  "native_setup": {
    "colliders": ["Character Collision"],
    "layers": [
      {"object": "Skirt Lining", "pin_group": "Waist Pin", "use_self_collision": true},
      {"object": "Skirt Outer", "pin_group": "Waist Pin", "use_sewing_springs": true}
    ]
  }
}
```

从里向外排层。接触代理先做 Armature、细分或修形，再交给 Collision。解算外层时读已烘焙内层。缝纫需要网格里的缝纫边。封闭的充气网格可设置 `use_pressure` 和 `uniform_pressure_force`。可按层指定 `quality`、`mass`、`distance_min`、`self_distance_min` 或 `modifier_name`。交付 Blend 时保留作业中的 BPHYS 文件和冷开回执。

## 原生 Bullet 与破碎

`preset_id` 填 `native_rigid_body`。以下示例从块体生成碎片，接收已关键帧化的撞击物。

```json
{
  "native_setup": {
    "bodies": [
      {"object": "Floor", "type": "PASSIVE", "collision_shape": "MESH"},
      {"object": "Striker", "kinematic": true, "collision_shape": "CONVEX_HULL"}
    ],
    "fracture": {"object": "Fracture Block", "source_limit": 8, "seed": 0},
    "alembic": true
  }
}
```

可在 `native_setup.constraints` 指定场景里的 Empty（`object`）和两端刚体名（`object1`、`object2`），支持 `FIXED`、`HINGE`、`use_breaking` 和 `breaking_threshold`。场景已有分块时，直接在 `bodies` 列出来。插件内含 Cell Fracture，工作台在需要时注册。用无现有变换动画、无约束、无父级的动态模拟网格接收烘焙结果。设置 `alembic` 时同时为动态对象写同帧段 Alembic。

新分块可选 `mass_mode=TOTAL_MASS` 和 `total_mass`（kg），或 `mass_mode=DENSITY` 和 `density`（kg/m³）。这两种模式都要求碎片封闭、绕向一致，不能同时传旧的每片 `mass`。选择 `native_setup.keyframe_write=BULK` 可批量写入线性插值的逐帧关键帧，子帧运动需单独检查。

## 交接

保留独立源工程和同次烘焙的缓存。重开输出，跳转到接触前后、峰值形变和末帧，复查驱动动画、布料固定区、接触、穿插以及导出时间范围。
