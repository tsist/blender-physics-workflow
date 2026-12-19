# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit a saved destruction recipe without writing to the open .blend.

The same module runs in Blender's isolated Python as a small CLI supervisor.
Only the public launcher owns copying, baking and cold-reopen validation.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def _write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, indent=2)


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _stamp(path):
    stat = path.stat()
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns]


def _pipeline(root, cli, blender, shell):
    """No bpy imports, handlers or modifications to Blender preferences."""
    spec = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    source = Path(spec["file"])
    if _stamp(source) != spec["stamp"]:
        raise ValueError("提交后源文件发生变化，请核对源副本")
    sha = _digest(source)
    if _stamp(source) != spec["stamp"]:
        raise ValueError("读取时源文件发生变化，请核对源副本")
    saved = root / "source.blend"
    steps = [("build", saved, spec["end"])]
    if spec["action"] != "SAVE":
        preview = spec["action"] == "PREVIEW"
        steps.append(("bake", root / ("preview.blend" if preview else "baked.blend"),
                      spec["preview_end"] if preview else spec["end"]))
    for operation, output, end in steps:
        request = root / (operation + ".json")
        _write(request, dict(operation=operation, preset_id="native_destruction",
                             target_object=spec["target"], input_blend=str(source),
                             output_blend=str(output), expected_sha256=sha,
                             parameters=dict(frame_start=spec["start"], frame_end=end),
                             resource_profile="light" if operation == "build" else spec.get("profile","large"),
                             native_setup={"recipe": spec["recipe"]}))
        argv = [shell, "-NoProfile", "-NonInteractive", "-File", cli,
                "--blender", blender, "--jobs-dir", str(root / "jobs"),
                "physics", "run", "--request", str(request), "--timeout-seconds", "7200"]
        with (root / (operation + ".stderr")).open("xb") as err:
            proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=err, cwd=Path(cli).parent,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        receipt = root / (operation + ".result.json")
        with receipt.open("xb") as stream:
            stream.write(proc.stdout)
        try:
            result = json.loads(proc.stdout)
        except ValueError as exc:
            raise RuntimeError(f"命令行未返回有效回执，请查看 {operation}.stderr") from exc
        if proc.returncode or result.get("ok") is not True:
            issue = result.get("error") or {}
            advice = {
                "RESOURCE_LIMIT": "等其他作业结束，检查内存与磁盘余量，必要时增大扬尘体素或缩短预览。",
                "CONFLICT": "检查源副本是否被改动或占用，重新打开并读取设置。",
                "TIMEOUT": "先缩短预览或减少碎块数量并增大扬尘体素。",
                "INVALID_REQUEST": "检查物体名、帧区间与配方范围。",
            }.get(issue.get("code"), "请在作业目录中查看 "+operation+".result.json。")
            title = "源副本未生成" if operation == "build" else "烘焙未完成，已保留可重烘源"
            raise RuntimeError(f"{title}。{advice} {issue.get('message') or ''}")
        data = result["data"]
        cold = data.get("independent_cold_reopen") or {}
        if (result.get("command") != "run"
                or data.get("contract_id") != "BLENDER_PHYSICS_WORKFLOW_CONTRACT_V1"
                or data.get("preset_id") != "native_destruction" or data.get("operation") != operation
                or data.get("target_object") != spec["target"] or Path(data["input_blend"]) != source
                or data.get("input_sha256") != sha
                or data.get("input_unchanged") is not True or Path(data["output_blend"]) != output
                or not output.is_file() or output.is_symlink()
                or not (cold.get("sha256") == data.get("output_sha256") == _digest(output))):
            raise RuntimeError("工程、源文件或独立重开回执不一致，未确认此次输出")
        source, sha = output, data["output_sha256"]
        if operation == "build":
            _write(root / "source-verified.json", {"sha256": sha})
    return {"ok": True, "output": str(source), "source": str(saved)}


if __name__ == "__main__" and sys.argv[1:2] == ["--supervise"]:
    job = Path(sys.argv[2])
    try:
        final = _pipeline(job, *sys.argv[3:])
    except Exception as exc:
        final = {"ok": False, "message": str(exc)}
    _write(job / "result.json", final)
    raise SystemExit(0 if final["ok"] else 1)


import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from ._ui_kit import get_theme, primary_button, prop_column, status_banner
from . import fracture_recipe


RECIPE = "pnw_fracture_recipe_v1"
STATE = "pnw_fracture_state_v1"
TARGET = "pnw_fracture_target"
_THEME = get_theme("physics")
_CLI = Path(__file__).resolve().with_name("blenderctl.ps1")
_TASK = None
_LAST = {}
_MODES = [("precut", "预切承重", "沿预切连接破坏"), ("impact", "撞击切割", "在实际撞击处切割")]
_MATERIALS = [("concrete", "混凝土", ""), ("stone", "石材", ""), ("wood", "木材", ""), ("glass", "玻璃", "")]
_FRICTION = bpy.types.RigidBodyObject.bl_rna.properties["friction"]


def _material_changed(self, context):
    self.density = fracture_recipe.DENSITY[self.material]


class PNW_FractureDraft(bpy.types.PropertyGroup):
    session: StringProperty()
    target: StringProperty(name="破坏目标")
    mode: EnumProperty(name="破坏方式", items=_MODES)
    material: EnumProperty(name="材料", items=_MATERIALS, update=_material_changed)
    count: IntProperty(name="预切块数", min=2, max=50000, default=36)
    seed: IntProperty(name="随机种子", min=0, default=7)
    strength: FloatProperty(name="强度倍率", min=0., max=1e9, default=1., precision=5)
    min_size: FloatProperty(name="最小尺寸 (m)", min=.00001, max=1e6, default=.12, precision=4)
    roughness: FloatProperty(name="粗糙度", min=0., max=1., default=.6)
    relief: FloatProperty(name="断面起伏", min=0., max=2., default=.5)
    detail: IntProperty(name="断面细分", min=0, max=6, default=1)
    mass_mode: EnumProperty(name="质量来源", items=[("DENSITY","密度",""),("TOTAL_MASS","总质量","")])
    density: FloatProperty(name="密度 (kg/m³)", min=.00001, max=1e9, default=2350.)
    total_mass: FloatProperty(name="总质量 (kg)", min=.00001, max=1e9, default=100.)
    friction: FloatProperty(name="摩擦系数", min=_FRICTION.hard_min, max=_FRICTION.hard_max,
                            soft_min=_FRICTION.soft_min, soft_max=_FRICTION.soft_max, default=.6)
    trigger: StringProperty(name="触发物", description="清空后保留原动作时间")
    trigger_frame: IntProperty(name="移至帧", min=-1048574, max=1048574, default=25)
    reference_frame: IntProperty(name="原动作锚帧", min=-1048574, max=1048574, default=25)
    debris: BoolProperty(name="碎屑", default=False)
    impact_dust: EnumProperty(name="撞击扬尘", items=[
        ("EVENT","断裂事件","按实际破裂位置和方向生成局部扬尘"),
        ("ENGINE","引擎原生","使用 Physika 的烟尘求解结果")])
    dust: BoolProperty(name="扬尘", default=False)
    debris_amount: FloatProperty(name="碎屑量", min=0., max=100., default=1.)
    dust_amount: FloatProperty(name="扬尘量", min=0., max=100., default=1.)
    voxel: FloatProperty(name="体素 (m)", min=.01, max=1., default=.1)
    preview_end: IntProperty(name="预览至帧")
    directory: StringProperty(name="副本目录", subtype="DIR_PATH")
    profile: EnumProperty(name="烘焙内存上限", default="standard", items=[
        ("standard","标准 · 1.5 GiB","适合小样，启动需要 8 GiB 可用内存"),
        ("large","大型 · 3 GiB","适合较多碎块或扬尘，启动需要 9.5 GiB 可用内存"),
        ("production","制作 · 6 GiB","较重场景，启动需要 12.5 GiB 可用内存"),
    ])


_FIELDS = tuple(k for k in PNW_FractureDraft.__annotations__ if k in fracture_recipe.DEFAULT)


def _record(scene, key):
    raw = scene.get(key)
    if raw is None:
        return {}
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("场景配方或回执格式错误")
    return value


def _locked(scene):
    world = scene.rigidbody_world
    return bool(world and (world.point_cache.is_baked or world.point_cache.is_baking)
                or _record(scene, STATE).get("operation") == "bake")


def _session(scene):
    return str(scene.session_uid) + "|" + bpy.data.filepath


def _read_draft(scene, draft, active):
    recipe = _record(scene, RECIPE)
    draft.session = ""
    draft.target = scene.get(TARGET) or (active.name if active and active.type == 'MESH' else "")
    for name in _FIELDS:
        draft.property_unset(name)
        if name in recipe:
            setattr(draft, name, recipe[name])
    # Reapply after the material callback, including custom densities saved by the artist.
    draft.density = recipe.get("density",fracture_recipe.DENSITY[draft.material])
    if "trigger" not in recipe and scene.objects.get("Trigger"):
        draft.trigger = "Trigger"
    frame = draft.trigger_frame + 18 if draft.trigger else scene.frame_start+47
    draft.preview_end = max(scene.frame_start+1, min(frame,scene.frame_end-1))
    draft.session = _session(scene)


def _recipe(scene, draft):
    data = {**fracture_recipe.DEFAULT, **_record(scene, RECIPE)}
    for key in _FIELDS:
        value = getattr(draft, key)
        # Avoid changing untouched doubles through Blender's single-precision UI.
        if isinstance(value,float) and isinstance(data.get(key),(int,float)) and math.isclose(
                value,data[key],rel_tol=1e-7):
            continue
        data[key] = float(f"{value:.8g}") if isinstance(value, float) else value
    return data


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _poll():
    global _TASK, _LAST
    if _TASK is None:
        return None
    process, root = _TASK
    if process.poll() is None:
        _redraw()
        return .7
    _TASK = None
    try:
        result = json.loads((root / "result.json").read_text(encoding="utf-8"))
        if process.returncode or result.get("ok") is not True:
            raise ValueError(result.get("message") or "后台作业未完成")
        _LAST = dict(result, directory=str(root))
    except (OSError,ValueError,TypeError) as exc:
        _LAST = dict(ok=False,message=str(exc),directory=str(root))
        if (root / "source-verified.json").is_file():
            _LAST["source"] = str(root / "source.blend")
    _redraw()
    return None


def _submit(context, action):
    global _TASK, _LAST
    if sys.platform != "win32":
        raise ValueError("独立破碎发布需要 Windows 事务监管器；当前平台可读取已保存的破碎配方与结果。")
    scene = context.scene
    draft = context.window_manager.pnw_fracture_draft
    if _TASK or _locked(scene) or draft.session != _session(scene):
        raise ValueError("请在未烘焙的工作副本中读取设置后提交")
    if not bpy.data.filepath or bpy.data.is_dirty or context.mode != "OBJECT":
        raise ValueError("请先在物体模式将手调工作另存为独立源副本")
    target = context.view_layer.objects.get(draft.target)
    if not target or target.type != "MESH" or target.library or target.override_library:
        raise ValueError("请指定当前视图层中的本地网格")
    if draft.trigger and (draft.trigger == draft.target or not context.view_layer.objects.get(draft.trigger)):
        raise ValueError("触发物应在当前视图层，且不能与目标相同")
    if action == "PREVIEW" and not scene.frame_start < draft.preview_end < scene.frame_end:
        raise ValueError("预览末帧必须在起、止帧之间")
    source = Path(bpy.data.filepath)
    folder = Path(bpy.path.abspath(draft.directory)) if draft.directory else source.parent
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("请指定已有的本地目录")
    blender = Path(bpy.app.binary_path)
    python = blender.parent / "5.3" / "python" / "bin" / "python.exe"
    shell = Path(os.environ["ProgramFiles"]) / "PowerShell" / "7" / "pwsh.exe"
    for path in (_CLI,python,shell):
        if not path.is_file():
            raise ValueError(f"找不到本地入口 {path}")
    recipe = _recipe(scene,draft)
    if recipe["mode"] == "impact" and recipe["zones"]:
        raise ValueError("当前配方含预切强度分区，请切回预切承重或使用不含分区的独立源副本")
    recipe = fracture_recipe.normalize(recipe)
    plan = dict(file=str(source), stamp=_stamp(source), action=action, target=draft.target, profile=draft.profile,
                start=scene.frame_start,end=scene.frame_end,preview_end=draft.preview_end,
                recipe=recipe)
    root = Path(tempfile.mkdtemp(dir=folder,prefix="PNW_FX_"))
    _write(root / "plan.json",plan)
    with (root / "supervisor.log").open("xb") as log:
        process = subprocess.Popen([str(python),"-I","-B","-X","utf8",str(Path(__file__).resolve()),
                                    "--supervise",str(root),str(_CLI),str(blender),str(shell)],
                                   cwd=_CLI.parent,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    _TASK = process, root
    _LAST = {}
    bpy.app.timers.register(_poll, first_interval=.3, persistent=True)


class PNW_OT_fracture_cli(bpy.types.Operator):
    bl_idname = "pnw.fracture_cli"
    bl_label = "选择可信的本地 blenderctl.ps1"
    bl_description = "只对本次会话有效。所选 PowerShell 脚本将在提交时执行"
    filepath: StringProperty(subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="blenderctl.ps1", options={"HIDDEN"})

    def invoke(self,context,event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self,context):
        global _CLI
        path = Path(self.filepath)
        if not path.is_absolute() or len(path.drive)!=2 or path.name.lower()!="blenderctl.ps1" or not path.is_file():
            self.report({"ERROR"},"请选择可信的本地 blenderctl.ps1 文件")
            return {'CANCELLED'}
        _CLI = path.resolve()
        return {'FINISHED'}


class PNW_OT_fracture_workcopy(bpy.types.Operator):
    bl_idname = "pnw.fracture_workcopy"
    bl_label = "刚体破坏工作副本"
    bl_description = "重新读取源配方，或通过工作台命令行在新目录生成独立副本。当前文件保持不变"
    action: EnumProperty(items=[("READ","读取设置",""),("SAVE","保存设置",""),
                                ("PREVIEW","短预览",""),("BAKE","全程烘焙","")])

    def execute(self, context):
        try:
            if self.action == "READ":
                if _locked(context.scene) or _TASK:
                    raise ValueError("请打开未烘焙的源工程，等待已有作业结束")
                _read_draft(context.scene, context.window_manager.pnw_fracture_draft, context.active_object)
            else:
                _submit(context,self.action)
                self.report({"INFO"},"已提交，当前工程保持不变")
            return {'FINISHED'}
        except (OSError,ValueError,TypeError,KeyError,RuntimeError) as exc:
            self.report({"ERROR"},str(exc))
            return {'CANCELLED'}


class PNW_OT_fracture_copy(bpy.types.Operator):
    bl_idname = "pnw.fracture_copy"
    bl_label = "复制路径或组内对象名"
    bl_description = "复制到剪贴板。可通过文件菜单打开相应副本，不会切换当前工程"
    value: StringProperty(options={'SKIP_SAVE'})

    def execute(self,context):
        context.window_manager.clipboard = self.value
        self.report({"INFO"},"已复制到剪贴板")
        return {'FINISHED'}


def _path(layout, title, value):
    if value:
        line = layout.row(align=True)
        line.label(text=title+" · "+Path(value).name,icon='FILE_FOLDER')
        line.operator("pnw.fracture_copy",text="复制路径",icon='COPYDOWN').value=str(value)


def _source_path(state):
    value = state.get("source_path")
    if not value:
        return ""
    if value.startswith("//"):
        return os.path.normpath(bpy.path.abspath(value))
    return value


def _summary(layout,context,state):
    if not state:
        status_banner(layout,context,"当前工程含刚体缓存，未找到破坏回执。请打开未烘焙的源副本。",kind="WARN")
        return
    recipe = state.get("recipe") or _record(context.scene,RECIPE)
    frame = state.get("first_break_frame")
    layout.label(text="目标 · "+str(state.get("target",context.scene.get(TARGET,"未记录"))), icon="OBJECT_DATA")
    mode = dict((k,label) for k,label,_ in _MODES).get(recipe.get("mode"),"")
    material = dict((k,label) for k,label,_ in _MATERIALS).get(recipe.get("material"),"")
    layout.label(text=" · ".join(filter(None,["Physika "+str(state.get("engine_version") or "版本未记录"),mode,material])))
    frames = state.get("frame_range")
    if frames and len(frames)==2:
        layout.label(text=f"烘焙范围  {frames[0]} – {frames[1]} 帧")
    layout.label(text=("未检测到断裂" if frame is None else f"首裂第 {frame} 帧")
                 +f"  ·  {state.get('breaks',0)} 次")
    layout.label(text="  ·  ".join(label+(f" × {recipe.get(key+'_amount',1):.4g}" if recipe.get(key) else " 关")
                                 for label,key in (("碎屑","debris"),("扬尘","dust"))))
    groups = state.get("groups") or {}
    titles = {"drivers":"驱动物","target":"原目标","pieces":"碎块","bonds":"连接",
              "keys":"关键帧副本","effects":"效果对象"}
    def title(key):
        return titles.get(key,key.replace("zone_","强度分区 "))
    active = context.active_object
    if active:
        belongs = [title(group) for group,members in groups.items() if active.name in members]
        if belongs:
            status_banner(layout,context,f"所选 {active.name} → "+ "、".join(belongs))
    for group,members in groups.items():
        row = layout.row(align=True)
        row.label(text=f"{title(group)} · {len(members)} 件", icon='OUTLINER_COLLECTION')
        if members:
            row.operator("pnw.fracture_copy",text="复制清单").value="\n".join(members)
            layout.label(text=members[0]+(" 等" if len(members)>1 else ""),icon="MESH_DATA")
    for message in state.get("warnings") or []:
        status_banner(layout,context,str(message),kind="WARN")
    if not state.get("warnings"):
        layout.label(text="回执未报告警告",icon='CHECKMARK')
    if state.get("source_path"):
        _path(layout,"可重烘源",_source_path(state))
        status_banner(layout,context,"复制源路径，在「文件 → 打开」中粘贴。先保护当前手调工作。")
    else:
        status_banner(layout,context,"未记录源路径，请另开未烘焙的源副本。",kind="WARN")


def _edit(layout,context):
    scene = context.scene
    draft = context.window_manager.pnw_fracture_draft
    ready = draft.session == _session(scene)
    layout.operator("pnw.fracture_workcopy",text="重新读取源设置" if ready else "读取源设置或选中网格",
                    icon='FILE_REFRESH').action="READ"
    if not ready:
        return
    col = prop_column(layout)
    col.prop_search(draft,"target",scene,"objects")
    col.prop(draft,"mode")
    col.prop(draft,"material")
    col.prop(draft,"mass_mode")
    col.prop(draft,"density" if draft.mass_mode=="DENSITY" else "total_mass")
    for name in ("friction","strength","seed","roughness"):
        col.prop(draft,name)
    if draft.mode == "precut":
        for name in ("count","detail","relief"):
            col.prop(draft,name)
    else:
        col.prop(draft,"min_size")
        status_banner(layout,context,"撞击目标须为独立动态实体，不能锁轴或连接关节。")
    col = prop_column(layout)
    col.prop_search(draft,"trigger",scene,"objects")
    if draft.trigger:
        col.prop(draft,"reference_frame")
        col.prop(draft,"trigger_frame")
        layout.label(text="只平移动作，断裂由碰撞和受力决定",icon="INFO")
    for key in ("debris","dust"):
        row=layout.row(align=True)
        row.prop(draft,key)
        if getattr(draft,key):
            row.prop(draft,key+"_amount",text="倍率")
    if draft.dust:
        if draft.mode == "impact":
            prop_column(layout).prop(draft,"impact_dust")
        prop_column(layout).prop(draft,"voxel")
    data = _record(scene,RECIPE)
    if data.get("zones") or data.get("keys"):
        layout.label(text=f"沿用 {len(data.get('zones',[]))} 个区域、{len(data.get('keys',[]))} 个转关键帧对象")
    layout.separator()
    col = prop_column(layout)
    col.prop(draft,"directory")
    col.prop(draft,"preview_end")
    col.prop(draft,"profile")
    layout.label(text=f"全程 {scene.frame_start} – {scene.frame_end}  ·  目录留空则保存到源文件旁")
    if not bpy.data.filepath or bpy.data.is_dirty or context.mode != "OBJECT":
        status_banner(layout,context,"请先在物体模式将手调工作另存为独立源副本，再提交。",kind="WARN")
        return
    layout.operator("pnw.fracture_workcopy", text="设置另存为源副本",icon='FILE_TICK').action="SAVE"
    layout.label(text="预览和全烘均先另存可重烘源副本",icon='INFO')
    row=layout.row(align=True)
    primary_button(row,"pnw.fracture_workcopy","短预览",icon='PLAY').action="PREVIEW"
    primary_button(row,"pnw.fracture_workcopy","全烘另存",icon='PHYSICS').action="BAKE"
    layout.operator("pnw.fracture_cli",text="选择可信的本地命令行入口",icon="PREFERENCES")
    layout.label(text=str(_CLI))


class PNW_PT_fracture_repair(bpy.types.Panel):
    bl_idname = "VIEW_3D_PT_pnw_fracture_repair"
    bl_label = "刚体破坏 · 返修"
    bl_space_type = _THEME.editor_space
    bl_region_type = "UI"
    bl_parent_id = "VIEW_3D_PT_physics_nodes_workbench"
    bl_category = _THEME.tab_label
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self,context):
        layout=self.layout
        if _TASK:
            root = _TASK[1]
            layout.label(text="后台烘焙与重开验证中" if (root/"bake.json").exists() else "正在生成独立源副本",icon='TIME')
            _path(layout,"作业目录",root)
        elif _LAST:
            status_banner(layout,context,"新副本已通过独立重开" if _LAST["ok"] else _LAST["message"],
                          kind="OK" if _LAST["ok"] else "ERROR")
            _path(layout,"可重烘源",_LAST.get("source"))
            if _LAST.get("output") != _LAST.get("source"):
                _path(layout,"结果",_LAST.get("output"))
            _path(layout,"作业目录",_LAST["directory"])
        try:
            if _locked(context.scene):
                _summary(layout,context,_record(context.scene,STATE))
            elif sys.platform != "win32":
                status_banner(layout, context, "此平台可查看已保存的破碎结果。独立破碎发布需要 Windows 事务监管器。", kind="WARN")
            elif not _TASK:
                _edit(layout,context)
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            status_banner(layout,context,"无法读取当前配方或回执。"+str(exc),kind="ERROR")


_CLASSES = (PNW_FractureDraft,PNW_OT_fracture_cli,PNW_OT_fracture_workcopy,
            PNW_OT_fracture_copy,PNW_PT_fracture_repair)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.pnw_fracture_draft = PointerProperty(type=PNW_FractureDraft,options={'SKIP_SAVE'})
    if _TASK and not bpy.app.timers.is_registered(_poll):
        bpy.app.timers.register(_poll, first_interval=.3, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_poll):
        bpy.app.timers.unregister(_poll)
    del bpy.types.WindowManager.pnw_fracture_draft
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
