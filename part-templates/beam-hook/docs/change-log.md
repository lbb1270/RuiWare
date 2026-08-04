# Change Log

## 0.1.1 - 2026-06-30

### 0.1.1-d RuiWare Design 平台接入
- 将柱抓模板接入 RuiWare Design 零部件库模板生成器清单，平台编号为 `tpl-004`，显示名称为“柱抓”，模板目录为 `part-templates/beam-hook`。
- 后端 `RuiWare/server.py` 新增 `BEAM_HOOK_TEMPLATE_DIR`、`tpl-004` 注册项、平钢板材料映射、柱抓实例参数映射、保存前材料/长度/B 面开孔校验。
- `run_template_generator()` 支持调用 `beam-hook/generator.py`，平台保存零部件时生成 `model.glb`、`material.json`、`instance.json`、`interfaces.json`、`validation-report.json`。
- `generator.py` 新增 `tpl-004 -> beam-hook` 编号别名，允许平台实例编号与模板内部目录编号兼容。
- 前端 `RuiWare/static/app.js` 新增柱抓模板 UI：仅筛选 `平钢板` 原料，显示长度、板厚、端部圆角、B 面开孔模式/孔数、展开宽等参数，并提供 L 形折弯板预览。
- 验证：`python -m py_compile RuiWare/server.py RuiWare/part-templates/beam-hook/generator.py`、`node --check RuiWare/static/app.js`、默认 STEP/GLB 重新生成通过；使用 `tpl-004` 平台生成路径验证可输出 GLB、接口 JSON、验证报告，B 面开孔开启后返回真实布尔切孔孔摘要。

### 0.1.1-e 平台几何参数面板修正
- 柱抓几何面板移除原料读取信息：原料长度、板厚、材质牌号、原料类型、表面处理不再作为几何参数显示；板厚始终由所选平钢板原料读取，不能在零部件几何中修改。
- A 面净宽、B 面宽度、端部外轮廓圆角改为可编辑几何参数；成形尺寸和展开宽随参数变化实时更新。
- 新增挂钩孔可编辑参数：孔数量、孔宽、孔长、首个孔中心位置、孔中心距、孔边距。
- 新增 A 面圆孔可编辑参数：数量、直径、中心位置。
- 新增 B 面孔位可编辑参数：首孔中心位置、孔中心距、尾端预留，并补充 B 面圆孔直径、长圆孔长/宽。
- 后端 `build_instance_payload()` 透传上述参数；`generator.py` 接受 `hookHoleFirstOffset / firstHoleOffset / holePitch / endOffset` 等运行时孔位参数，挂钩孔数量按 `hookHoleCount` 实际生成。
- 验证：自定义 `tpl-004` 实例生成通过，挂钩孔中心按 40/110mm 输出，B 面孔中心按 45/100mm 输出，STEP 与 GLB 均生成成功。

### 0.1.1-c 端部/外轮廓圆角规则
- 在 `template.json` 中新增 `endOuterCornerRadius` 参数，默认 3mm，用于控制 L 形零件两端的 A 面自由外角与 B 面自由外角圆角。
- 在 `generator.py` 中新增 `_fillet_end_outer_corners()`，对两端外轮廓 4 条自由角边执行真实 OpenCascade fillet。
- 生成顺序调整为：L 截面拉伸 -> 折弯内圆角 -> 端部/外轮廓圆角 -> 孔布尔切除 -> STEP/GLB 导出。
- 已重新生成 `examples/output-default.step` 与 `examples/output-default.glb`；外包尺寸保持 120 x 30 x 55mm，孔数量仍为 3，GLB 与 STEP 尺寸一致。
- 新增视觉快照 `examples/output-default-top-rounded-snapshot_20260630T065051Z.png`，确认 A 面端部外轮廓由直角变为圆角。

### 0.1.1-b GLB preview export
- 在 `generator.py` 中新增 `export_glb()`，使用 OpenCascade `RWGltf_CafWriter` 从同一布尔切孔后的实体导出三维平台预览用 GLB。
- STEP 仍为主模型输出；`generate()` 先写 `examples/output-default.step`，再派生写出 `examples/output-default.glb`，不改变 STEP 几何生成流程。
- 新增 `DEFAULT_GLB` 与命令行参数 `--glb-output`，默认输出 `examples/output-default.glb`。
- 新增 `glb_bounding_box_mm()`，从 GLB accessor 边界盒回读尺寸并换算为 mm，用于校验 GLB 与 STEP 外包尺寸一致。
- 默认实例已重新生成 STEP 与 GLB：STEP 外包尺寸 120 x 30 x 55mm，GLB 回读外包尺寸 120 x 30 x 55mm，最大尺寸差约 0.0000003mm。

### 0.1.1-a generator.py 孔规则实现
- 重写 `generator.py` 为可执行的 UTF-8/ASCII 代码，保留 L 形折弯板截面、内圆角和 STEP 导出逻辑。
- 新增基于 `template.json` `holeSystems` 的孔位解析：
  - A 面挂钩孔按矩形通孔生成，默认中心 X=35/85，孔距 50mm，孔型尺寸 20mm x 15mm。
  - A 面圆孔按圆形通孔生成，默认中心 X=60，直径 11mm。
  - B 面预留 `round_only` 与 `round_plus_oblong` 模式，圆孔沿 Y 向切穿，长圆孔保持轴向 X 方向。
- 所有孔均使用 OpenCascade `BRepAlgoAPI_Cut` 执行真实布尔差切孔，不再停留在孔位元数据或标记层。
- 挂钩孔数量由 `length`、`hookHolePitch`、首孔中心和端部中心预留自动计算；默认模板仍得到 2 个挂钩孔，长度变化时自动增减。
- 新增孔位合法性校验：外包长度、A/B 面翼宽范围、孔型方向、切穿方向均在建模前检查。
- `generate()` 返回 `holeSummary`、`baseVolumeBeforeHoles`、`removedVolume`，用于校验孔数量与真实切除体积。
- 已重新生成 `examples/output-default.step`；默认输出外包尺寸 120 x 30 x 55mm，孔总数 3，布尔切除体积约 2085.10mm^3。

## 0.1.0 - 2026-06-25

### 0.1.0-a 骨架建立
- 创建 `beam-hook` 模板目录骨架。
- 建立 `docs/`、`examples/` 目录结构，与 `c-shaped-brace` / `rectangular-tube-beam` 保持一致。
- 本轮仅创建空白基础文件，未定义参数、几何规则、接口或 CAD 生成逻辑。

### 0.1.0-b 源图参数化分析
- 识别 `PNG/beam-hook/` 下 6 张源图（正视图/俯视图/侧视图/三维图/AB面图/实际照片）。
- 完成 `docs/source-analysis.md` 8 节分析：零部件类型、L 形截面与成形逻辑、可参数化尺寸、原料参数、孔型与孔位规则、固定接口、规则接口、不确定项与默认假设。
- 经用户反馈校准：板厚 3mm、长度 120mm、A 面净翼宽 27mm（含板厚 30mm）、B 面翼宽 55mm、挂钩孔 15×20、中心距 50、末孔上沿距底 45、A 面圆孔 φ11 位于两挂钩孔间空隙 [45,75] 居中（y=60）。

### 0.1.0-c template.json 生成
- 基于 `source-analysis.md` 生成完整 `template.json`。
- 33 个参数，来源分布：user 5 / material 8 / template 17 / computed 3，每个参数均含 `visibleInInstance / editableInInstance / visibleInTemplate / editableInTemplate` 可见性与编辑性声明。
- `materialBinding`：绑定平钢板（`flat-steel-plate`），板厚由原料库读取，含测试绑定记录。
- `validationRules`：12 条校验规则，含长度/板厚正值、长度不超原料、A/B 面翼宽容孔、挂钩孔排布不超长、A 面圆孔落入两挂钩孔间空隙、折弯角 90°、原料类别、B 面模式、长圆孔模式约束、行业默认间隙。
- `geometryRules`：L 形截面折弯件，坐标系原点为折弯内角点，+X 为长度轴，含 8 步生成顺序。
- `holeSystems`：A 面（挂钩矩形孔 + 两孔间圆孔）与 B 面（none/round_only/round_plus_oblong 三模式）孔位规则。
- `interfaceRules`：6 个固定接口（原点、A 面内侧、B 面内侧、B 面外侧、折弯线、长度轴）+ 4 个规则接口（挂钩孔中心、A/B 面圆孔中心、B 面长圆孔中心）。
- `generator`：绑定 `generator.py`（本轮未修改，仍为 NotImplementedError 桩），实例导出 STEP/GLB/DXF。
- 约束：未修改 `generator.py`；未生成任何 CAD 模型。
- JSON 合法性已校验通过（`json.load` 成功，无悬空参数引用）。

### 0.1.0-d 默认测试数据生成
- 基于 `template.json` 程序化生成 `examples/material-default.json` 与 `examples/instance-default.json`。

**material-default.json**（模拟原料库平钢板记录，20 个字段）：
- `materialId = MAT-FSP-Q235-3.0-GI-1200`，Q235、厚 3.0mm、镀锌、定尺 1200mm。
- 含 `materialBinding.readFields` 全部 8 个字段（thickness/materialGrade/materialCategory/stockLength/surfaceTreatment/neutralBendRadius/yieldStrength/density）。
- 补充力学与工艺字段（tensileStrength/elongation/minInnerBendRadius/coatingThickness 等）。

**instance-default.json**（引用 templateId 与 materialId，6 大段）：
- `parameters`：30 个非 computed 参数（user/template/material），板厚/材质/表面处理等均来自原料记录快照。
- `computedParameters`：3 个派生值 + `_meta` 求值痕迹——
  · `faceA_totalWidth = 27+3 = 30`
  · `bendInnerRadius = 1.5×3 = 4.5`
  · `developedBlankWidth = 27+55+(π/2)×4.5 ≈ 89.07`（90° 折弯余量）
- `parameterStates`：33 个参数状态，含 source / editableInInstance / locked / origin / overridden。
- `interfaces`：坐标系约定 + 6 个固定接口（含具体 pointOnPlane/extent）+ 4 个规则接口的解析结果（挂钩孔中心 X=35/85、A 面圆孔 X=60，B 面两接口因 mode=none 为空）。
- `validation`：12 条规则逐条求值，默认参数下 **allPassed = true**。
- `assets`：STEP/GLB/DXF 均为 `null`，`generated = false`——本轮不生成 CAD。

校验：JSON 合法性、template/material 引用一致性、computed 参数集合、material 字段一致性全部通过。
