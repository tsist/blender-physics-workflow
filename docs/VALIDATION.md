# Validation

## Rigid worlds and destruction — 1.0.0-rc.3

Windows x64 Blender 5.3.0 (`02f0899d78e3`), Physika 0.2.1. These results describe specific authored scenes. Scene files are separate from the release. No structural safety or general performance claims follow from these tests.

| Check | Observed result |
|---|---|
| Precut concrete beam, 96 frames at 24 fps | Support withdrawal began at frame 25. The solver recorded the first break at frame 29. The first measured opening above 5 mm occurred at frame 44. Of 109 bonds joining 36 pieces, 100 broke. From right to left, four regions passed 20 cm mean drop at frames 35, 36, 39 and 66. |
| Two impacts on one concrete solid | Frames 23 and 52 produced 9 and 11 children. The second event replaced the surviving parent, leaving 19 visible pieces. Two 48 cm diameter disks were sampled with 441 rays each. At the second site the area deeper than 2 cm grew from zero to about 0.144 m². Neither site perforated the solid. At least 97% of the mass remained in the support region. |
| Debris and dust | The beam produced 1,472 chips and 71 frames with nonzero density. The impact case produced 72 chips and 61 nonempty density frames using event-driven dust. Engine dust alone had one nonempty frame in that configuration. Event-driven dust has no fluid feedback and can look grainy up close. |
| Revision and transfer | A 48-frame preview and 96-frame revision exercised the panel operators in background Blender. The revision preserved authored light keys and a wall color edit. Fresh offline processes without the extension checked 96 sequential and 96 out-of-order frames per relocated project, PC2 and VDB resources, and representative Cycles CPU renders. Interactive mouse use was outside this check. |
| Material scope | Concrete, stone, wood and glass were tested on precut beams for mass, reopening and rendered appearance. Continuous review of both modes used concrete. Material presets retain the authored exterior. These shots do not compare material strength. |

**Known limits.** Base-mesh vertices passed about 2.46 mm below the mesh floor on the beam and 0.77 mm below the box floor on the impact shot. This excludes render displacement. Some beam pieces were still moving at the end. An earlier impact configuration jumped. The reviewed setup used physical retaining lips, 24 substeps per frame, seed 13, `min_size=0.055` m and `strength=12`. Recheck contact and body motion after changing supports, shapes, time steps or seeds.

**Scale.** The new-shot choices reflect an authored 2,000-body irregular convex pile and 10,000 dominoes on a static mesh floor using Physika, and a 96-case animated shelf using Bullet. A separate **100,000-body test covered three engine ticks only**. It does not measure Blender object creation, embedding a cache, playback or sustained contacts at that scale.

### 中文摘要

混凝土梁从第 25 帧抽撑，第 29 帧记录首裂，第 44 帧首次测得超过 5 毫米的连接张口。双撞镜头在第 23、52 帧分别新生 9、11 块，第二次替换主块，最终可见 19 块。第二处深度超过 2 厘米的缺损约 0.144 平方米，两处都没有打穿。预切梁和撞击块的基础网格最低点分别低于地面约 2.46 和 0.77 毫米。梁体末段仍有碎块滚动。

双撞案例采用 24 子步、真实挡边和事件扬尘，局部扬尘没有流体反馈。四种材料均检查了预切、质量、独立重开和渲染，两种模式的连续观察使用混凝土。面板返修通过后台操作器验证。三套回放工程携带缓存迁移后，用未加载插件的全新进程核对顺序与乱序取帧。10 万件只做了引擎级三帧压力测试，不能据此推算 Blender 整场能力。

## Native fluid — 0.9.0-dev.2

Windows Blender 5.3.0 (02f0899d78e3) qualification covered a two-wing bottle splash with an editable frame, a fixed glass with an inflow shutoff and settling observation, and an editable gas guide with a 48-frame density VDB sequence. The checks covered retaining authored liquid mesh edits across a new cache generation and reading density frames out of order in a fresh Blender process. The included skill describes the domain setup and acceptance steps for these workflows; test scenes and caches are maintained separately. [Native fluid guide](../skills/blender-physics-workflow/references/native-fluid.md)

## Geometry Nodes — 0.8.1-dev.2 baseline

## Blender 5.3.0 compatibility

On Windows x64 Blender 5.3.0 (`02f0899d78e3`), the installable extension was enabled in an isolated profile and checked after a separate launch. The public CLI created and baked an 80-frame rigid fixture, verified its saved output in an independent process, inspected contact and sleep data, and resumed the completed job. A 12-frame particle fixture produced an SDF surface and reopened from disk cache with equal geometry and particle counts on nonsequential frames. The prior 5.2.1 build (`9e2066aef7ef`) retains the established solver baselines below. The authored graph version is preserved for this compatibility update. Build-bound caches should be baked and verified in their target Blender version.

The 5.3 verification covers these fixtures on Windows. Large scenes, export formats, viewport interaction and other solver combinations retain the version boundaries of their original validation.

## Blender 5.2.1 evidence

| Area | Evidence and observed behavior |
|---|---|
| Output attributes | 14 RNA types; bytes with invalid UTF-8; non-finite rejection; unchanged geometry with changed velocity rejected by an independent Blender verifier |
| Instance assignment | Prototype attribute shadowing avoided; exchanging positions or different prototypes among co-located instances changes physics/state digests while the geometry multiset can stay unchanged |
| Evidence contract | Missing/legacy v1 evidence and forged coverage rejected; cold verifier must itself declare current v2 before successful candidates can be skipped |
| Managed state replay | Rigid, cloth and reconstructed particle surface: 24-frame bake/save/cold, replay order 24/1/12/24; rigid/cloth output pnw attributes match; reconstructed surface declares no pnw attributes |
| UI inspection | Actual bpy inspection operator reports attribute availability and speed source; CLI-to-panel float32 display round trip no longer invalidates unchanged parameters; a real gravity edit still produces invalid diagnostics |
| Animated colliders | Ordinary keyframed mesh transforms through single/collection inputs; animated plane raises sampled sphere to z=3.2 versus static z=1.2 at frame 24; independent cold replay matches |
| Animation identity | Bound Action slot and curve/handle/interpolation, parent and static-channel changes invalidate; signing preserves frame/subframe/selection; NaN static/animated transforms fail closed |
| Cancellation | Real worker and cold-verifier cancellation; batch second candidate cancellation, cancellation during resume, then completion; successful first candidate preserved; sweep cancellation/replay also qualified |
| Ownership and status | Only the owning Job Object signals its tree; foreign PID fields are ignored; request is distinguished from confirmed cancellation; old requests cannot cancel a new generation; old terminal publisher cannot overwrite a new owner |
| Host regression | 33 relevant contract, control, resume, original-writer lock and bounded atomic-replace tests passed on Windows |

The retained 0.3 evidence covers source-copy protection, authored graph preservation, all-domain collection collisions, prototype normalization, bending/tearing, real surface VDB readback, realized Alembic reimport (including empty endpoints), and export/cache integrity during replay. Version 0.5 rechecked the changed export paths; unrelated 0.4 evidence remains applicable.

Reproducers are under tests. `blender_physics_state_roundtrip_v04.py` accepts explicit add-on and CLI paths for package qualification; `physics_job_control_live_v04.py` accepts an immutable small input fixture and candidate paths. Exact archive validation and actual candidate execution are separate checks.

## Limits

Historical 0.7 status: the 27-sphere residual and representative load/UI gates were incomplete. Version 0.8 resolves the retained overlap regression and qualifies the selected 200/2000-body, 10000-vertex cloth and 52520-particle scenes, planar box tipping, elastic surface shells and visible interaction. See STAGE-VALIDATION.md for final measurements and limits; arbitrary dense piles, pressure liquid and volumetric solid soft bodies are not claimed.

Evidence covers available top-level output pnw attributes, not internal solver state or nested prototype physics attributes. Raw PointCloud/Curves geometry is not newly certified by the existing geometry digest. VDB multi-shell orientation/self-intersection, third-party Alembic reader fidelity, NLA/driver/constraint/deforming-collider animation, POSIX cancellation, network-filesystem locks, simultaneous cancel stress and actual power loss remain unqualified. Current RNA collection-read exception branches are defensive but were not reproduced with real RNA.

## 0.5 delivery evidence

34 related host tests passed. Independent Blender cold-read compared target OBJECT material overrides, per-face assignments, two UV maps with different active/render selection, negative scale, shader links and external image pixels. Independent Alembic import compared frames 1/2/3 per-corner world positions, both UV maps and per-face material names. Active/render UV selection was lost on ABC import and is explicitly excluded. Rigid/cloth dynamic geometry and empty endpoint sequences passed independent reimport. Packed images passed cold-read.

Public CLI tests verified skip, same-size image tampering, missing dependency failure, restored dependency replay into a new path and preservation of the old delivery. Twelve additional boundaries cover malformed manifests, schemas, formats, primary paths, invalid sizes, duplicated/self references, nonfinite/deep JSON, in-scene exemption misuse and dependency mutation immediately before final signing.

Shared-Mesh prototypes with different OBJECT overrides lose them during realization in both normalization paths. Exports now reject this known loss; explicitly prepared separate DATA-material meshes preserve Blue/Green in both paths. Custom graphs that already realized hidden prototypes, conflicting implicit UV consumers, full-scene dependency closure and other Alembic readers remain unqualified.


## 0.6 prototype evidence

Blender 5.2.1 LTS: public prepare and UI operator, two normalization modes, separate static save/reopen, prepare-before-build persistence, CLI prepare followed by build/bake/cold verification/Alembic, and independent ABC frames 3/1/2 per-face positions/UV/materials passed. Source/shared mesh, empty slots, two UVs, vertex groups, negative scale and delta transforms were preserved. Mixed natural/case/Unicode/long names retained native prototype assignment. Parent/modifier/constraint/animation/shape-key/nested/nonfinite inputs were rejected; injected creation failure rolled back new IDs, and authored graphs/context remained unchanged. Actual snapshot geometry and DATA/OBJECT slot edits invalidated cache, source edits and shared shader tuning did not. Ten identity checks and four-object cold-open evidence passed separately. Hidden/excluded source combinations, library relocation, other Blender versions and visible mouse UI are unqualified. Full solver/scale gaps from earlier versions remain.


## 0.7 activation evidence

Blender 5.2.1: immediate, delayed, before-start, at-start and beyond-end activation passed at frame_start=5 with fps=30/fps_base=1.25. Delayed motion exactly matched immediate motion shifted by four frames; waiting preserved position/rotation/zero velocity. Deliberately overlapping ground and stretched tether fixtures stayed unchanged until activation, then contact/constraint response occurred. Independent cold replay at 20/5/9/10/11/20 matched full observed state. Actual modifier activation edits invalidated cache. UI Bake applied changed activation; an authored disconnected input remained disconnected and controlled the actual bake. A real 0.6 graph rejected regular Build and retained author edits during explicit replacement. Public CLI sweep releases 8/12 produced different observed active states, and resume skipped both completed candidates. Six activation and five existing contract tests passed after integration. Full load/contact quality, per-point/collision wake, cross-modifier coupling and fractional-frame activation are not qualified.


0.8 adds verified cloth pinning, particle population evidence, elastic surface shells, planar box tipping and revised sphere contacts. See docs/STAGE-VALIDATION.md for measured qualification and remaining limits.


0.8.1 separates mesh-to-ground measurements from instance origins, reports unavailable motion as null, and exposes actual solver sleep. See docs/DIAGNOSTICS-VALIDATION.md.
