# Change Log

## 0.6.0 - 2026-06-24

- **重大几何更新：真实冷弯 C 型截面（带卷边+圆角）**
  - 新增用户参数 `lipHeight`（卷边高度，默认 5mm，范围 0~20mm，0 表示无卷边）。
  - 新增派生参数：`neutralBendRadius`（中性层弯曲半径 = outerRadius - wallThickness/2）、`lipClearHeight`（卷边有效高度 = max(lipHeight-wallThickness, 0)）。
  - **截面构建方法完全重写**：废弃 v0.3.0 的"外盒减开口腔"布尔差平壁方案，改用与 omega-column 一致的**中心线偏移法**：
    1. 按带钢展开顺序定义 C 型截面**中性层折线**（6 个尖角点：下卷边端→下卷边/下翼缘→下翼缘/腹板→腹板/上翼缘→上翼缘/上卷边→上卷边端；无卷边时 4 个点）。
    2. `_rounded_centerline` 对 4 个转角（腹板-翼缘 2 个内转角、翼缘-卷边 2 个外转角）用**二次贝塞尔曲线**近似圆角，半径为 `neutralBendRadius`。
    3. `_offset_side` 将开放多段线向两侧各偏移壁厚/2，`_thick_polyline_polygon` 拼接成闭合多边形。
    4. `_make_prism_from_yz_polygon` 在 X=0 平面构建 Y-Z 截面，沿 +X 方向拉伸 length。
  - 四个转角均为圆角，内外半径由原料 `profileStandardData.outerRadius`/`innerRadius` 驱动。
  - 卷边向内弯折（上卷边沿 -Z、下卷边沿 +Z），卷边末端为自由端。
- **参数校验体系增强**：
  - 表达式求值器扩展：支持 `&&`/`||`/`===`/`!==`（JS风格）→ Python 语法自动转换，支持 `null`/`true`/`false` 字面量，支持字符串比较和 `is None` 检查。
  - 校验规则从 13 条扩充到 **16 条模板规则 + 4 条原料绑定规则 = 20 条**，新增 `lip-height-range`、`lip-height-vs-flange`、`outer-radius-positive`、`wall-thickness-positive`、`profile-standard-data`、`radius-consistency`、`neutral-radius-positive` 等。
  - `developedLength` 改为按圆角中性层中心线实际长度计算（不再用简单直线段求和）。
  - `validation-report.json` 新增 `templateVersion` 字段，`computed` 段增加 `lipClearHeight`、`neutralBendRadius`。
- **GLB 导出改进**：网格精度从 0.2mm 提升到 0.15mm，更精细地表现圆角。
- **孔位置计算**：支持从 `holeSystems` 读取 `centerYExpression` 动态计算孔中心 Y 坐标。
- **坐标系调整**：截面在 Y-Z 平面构建（之前也是 Y-Z，但外轮廓原点/方向因新构建方法自然对齐）。
- **模板文件升级**：`template.json` 版本升至 0.6.0，`geometryRules.sectionConstruction.method` 更新为 `centerline-offset-extrude`，接口规则扩展到 15 个（新增卷边端面/卷边边缘线/安装孔轴线）。
- **文档更新**：`docs/source-analysis.md` 完整重写，新增卷边/圆角几何分析、参数表扩充到 26 个参数、校验规则扩充到 11 条、接口表重写。
- **示例更新**：`examples/instance-default.json` 新增 `lipHeight=5`，模板版本号更新。
- 旧的 `examples/interfaces-default.json`（v0.5.0）标记为过时，将在下次接口导出时重新生成。

## 0.5.0 - 2026-06-24

- 生成 `examples/interfaces-default.json`，根据 `template.json` 的 `interfaceRules` 为默认实例展开全部接口定义。
  - **固定接口 5 个**：`start_end`（X=0 端面）、`end_end`（X=3000 端面）、`brace_axis`（0≤X≤3000 轴线）、`start_hole`（X=20 贯穿腹板孔）、`end_hole`（X=2980 贯穿腹板孔）。
  - **规则接口 7 个**：`web_outer_face`（Y=30）、`top_flange_face`（Z=20）、`bottom_flange_face`（Z=−20）、`open_side`（Y=0 开口侧）、`midpoint`（X=1500）、`quarter_1`（X=750）、`quarter_3`（X=2250）。
  - **参数化规则接口 3 个**：`ratio_position`（ratio×length）、`start_offset`（startOffset）、`end_offset`（length−endOffset），需运行时传入 ruleParameter 才能求值 X 坐标。
  - 合计 15 个接口，完整覆盖模板 `interfaceRules` 中 5 个固定 + 10 个规则。
- 每个接口均包含 6 个核心字段：`id`、`type`、`featureType`、`position`（零部件局部坐标）、`normal`、`compatibleWith`、`drivenBy`。
- 新增 `drivingParameters` 段，描述每个参数变化时哪些接口的坐标会同步更新：`length` 影响 8 个接口、`holeEdgeDistance` 影响 2 个孔接口、`holeDiameter` 影响孔直径、`flangeWidth`/`sectionHeight` 各影响对应截面面。
- 新增 `holeDerivedInterfaces` 段，记录由 `holeSystems.end_mounting_holes` 自动生成的孔接口及其 `xExpression` 求值结果，与固定接口中的孔接口交叉验证一致。
- 一致性校验：29 项检查全部 PASS（含 1 项分组差异说明：模板 ruleInterfaces 10 个，JSON 拆为 ruleInterfaces 7 + parameterizedRuleInterfaces 3，ID 集合 1:1 覆盖）。
- 本轮未修改 `generator.py`、未生成 STEP。

## 0.4.0 - 2026-06-24

- 在 `generator.py` 中加入孔型与孔位规则引擎，按 `template.json` 的 `holeSystems` / `holeRules` 驱动。
  - 新增安全表达式求值器 `_eval_expr`（基于 `ast` 模块，仅允许算术运算与变量引用），用于解析 `holeSystems.positions[].xExpression`。
  - 新增 `resolve_hole_positions`：按 holeSystem 定义解析孔位（X/Y/Z 轴向、直径），支持显式 positions 与 `two-end-symmetric` pattern 冗余校核、count 校核。
  - 新增 `build_hole_cutter`：构建沿 Y 轴贯穿腹板的圆柱切刀，覆盖腹板并双侧外延保证干净切穿。
  - 新增 `apply_hole_systems`：遍历 template.holeSystems，对每个 through-hole 调用真实 `BRepAlgoAPI_Cut` 布尔差切孔。
  - 主流程 `load_and_build` / `generate` 更新为返回 `resolved_holes` 清单，输出 JSON 新增 `resolvedHoles` 字段。
- 运行默认实例生成 `examples/output-default.step`（OCP 报告 **830 实体**，vs 无孔 662）。
- **独立读回 STEP 校核**（通过 STEPControl_Reader + 表面类型枚举）：
  - 总面数 12（+2 圆柱面 = 2 个真实贯穿孔）。
  - 孔 1：中心 X=20, Z=0, 半径 6.0（直径 12）, 轴沿 Y。
  - 孔 2：中心 X=2980, Z=0, 半径 6.0（直径 12）, 轴沿 Y。
  - 外包尺寸不变：3000×30×40；腹板厚不变：1.5 mm（来自原料）。
  - 6 项校核全部 PASS。
- 孔位完全由模板规则驱动，无硬编码：孔径来自 `holeDiameter`、位置来自 `xExpression`（`holeEdgeDistance` / `length - holeEdgeDistance`）、轴向/目标来自 holeSystem.axis/throughTarget。

## 0.3.0 - 2026-06-24

- 编写 `generator.py` 第一版：基于 OCP 7.8.1.1（与 `rectangular-tube-beam` 同一 CAD 栈）。
  - 读取 `template.json` / `material-default.json` / `instance-default.json`；
  - 合并顺序：模板默认值 → 实例参数 → 原料 `readFields`；校验 templateId / materialId 一致；
  - 在 Y-Z 平面以**平壁布尔差**构建 C 型截面（外盒减开口腔）：背腹板在 +Y 侧、上下翼缘、-Y 侧开口；
  - 沿 +X 拉伸 `length`；导出 STEP。
- 实现模板 `validationRules` 中的核心校验：长度/定尺长、截面/壁厚、展开长度 ≤ 带钢宽、孔径 ≤ 腹板内高、端距 ≥ 半孔径、孔距 > 0、原料类型 = strip-steel。
- 派生并解析弯角圆角半径（`outerRadius`/`innerRadius`，来自原料型材标准），但**第一版不进入几何**（平壁截面），故外包尺寸与平壁厚度不受影响。
- 运行默认实例生成 `examples/output-default.step`（OCP 报告 662 实体）。
- **独立读回 STEP 校核**（不依赖 generator 内部状态，通过 STEPControl_Reader + 表面坐标探测）：
  - 外包尺寸：`3000 × 30 × 40 mm`（长度 × 翼缘宽 × 截面外高），与实例参数一致。
  - 平表面坐标：Y∈{0, 28.5, 30}、Z∈{-20, -18.5, 18.5, 20}，共 10 个平面。
  - 腹板厚 = 1.5 mm、上翼缘厚 = 1.5 mm、下翼缘厚 = 1.5 mm，均与原料 `wallThickness=1.5` 一致 → **厚度来自原料**。
  - 开口侧确认在 Y=0，无腹板覆盖（C 型截面成立）。
  - 体积 = 436500 mm³，与理论值 `L·W·H − L·(W−t)·(H−2t) = 3000×30×40 − 3000×28.5×37` 完全吻合（偏差 0）。
- 第一版**未实现**：复杂孔位（两端贯穿腹板孔）、接口 JSON、GLB、DXF。后续版本处理。

## 0.2.1 - 2026-06-24

- 新增 `examples/material-default.json`：模拟原料库中的带钢记录，`materialId = TEST-STRIP-125-1.5-Q235`，含带钢宽 `125 mm`、壁厚 `1.5 mm`、材质 `Q235`、定尺长 `6000 mm`、表面处理 `none`，并携带冷弯型材测试标准派生的内外圆角（外 `3.0` / 内 `1.5`）。
- 新增 `examples/instance-default.json`：引用 `templateId = c-shaped-brace`（v0.2.0）与 `materialId = TEST-STRIP-125-1.5-Q235`。
  - `parameters`：用户级 `length=3000`、`sectionHeight=40`、`flangeWidth=30`、`holeDiameter=12`、`holeEdgeDistance=20`。
  - `computedParameters`：原料读取字段（带钢宽/壁厚/材质/原料类型/定尺长/型材标准）+ 派生量（`innerHeight=37`、`flangeClearWidth=28.5`、`outerRadius=3.0`、`innerRadius=1.5`、`developedLength=100`、`holePitch=2960`）+ 模板固定项（轴向/截面方向/开口侧/孔数/孔轴）。
  - `parameterStates`：覆盖全部 23 个模板参数的 `source / visibleInInstance / editableInInstance` 状态。
  - `interfaces`：12 个接口（5 固定：`start_end`/`end_end`/`brace_axis`/`start_hole`/`end_hole`；4 截面方向面/开口；3 长度分位基准面）。
  - `assets`：`step/glb/drawing/preview` 全部为 `null`，不生成 STEP。
- 厚度、材质、表面处理、原料宽、原料定尺长度、型材标准均来自 `materialId` 对应的原料记录（按 `materialBinding.readFields` 读取）。
- 完成交叉一致性校验：templateId/version/materialId 一致；6 个 `readFields` 在原料与实例间一致；4 个派生量按公式复算一致；9 条关键校验规则全部 PASS（含 `developedLength=100 ≤ stripWidth=125`）；23 个模板参数全部在 `parameterStates` 中有状态；12 个接口的方向向量均合法。
- 修正一处数值错误：`developedLength` 初版误写 `110.0`，按公式 `sectionHeight + 2×flangeWidth = 40+60 = 100` 改为 `100.0`。
- 本轮未生成 STEP，未修改 `generator.py`。

## 0.2.0 - 2026-06-24

- 完成 4 张源图识别，更新 `docs/source-analysis.md`：C 型冷弯截面斜撑，图示名义尺寸截面外高 `40`、翼缘宽 `30`、总长 `3000`、两端 `Φ12` 贯穿腹板圆孔、端距 `20`。
- 经确认固化两项决策：**不做倾角处理**（零部件本体为直线杆件，30° 仅作装配示意）；**圆孔仅贯穿腹板**（沿局部 Y 轴）。
- 将材质模型由成品矩形管改为**带钢（冷弯成形）**：截面外高 `sectionHeight`、翼缘宽 `flangeWidth` 升级为用户设计参数，并新增由带钢宽度约束的可行性校验。
- 生成 `template.json` v0.2.0，定义 23 个参数（user/material/computed/template 四类来源齐全）。
- 原料绑定：`materialCategory` 收紧为 `strip-steel`，读取字段 `materialStripWidth`、`wallThickness`、`materialGrade`、`stockLength`、`profileStandard`；测试绑定 `125 mm 宽 × 1.5 mm 厚 × Q235` 带钢。
- 新增 13 条校验规则，含冷弯成形特有的 `developed-length-fits-strip`（展开长度 ≤ 带钢宽度）、`hole-fits-web-height`（孔径 ≤ 腹板内高）、`hole-edge-distance-valid`、`hole-pitch-positive` 等。
- 几何规则定义 C 型截面布局（背腹板在 +Y、翼缘向 -Y、开口在 Y=0）、沿 +X 拉伸、两端贯穿腹板孔做布尔差。
- 孔位规则：新增 `holeSystems.end_mounting_holes`（两端对称、贯穿腹板、Z=0）及 4 条 `holeRules`。
- 接口规则：5 个固定接口（含两端 `start_hole`/`end_hole` 圆柱孔接口）+ 10 个规则接口（含腹板外侧面、上下翼缘面、开口侧、长度分位与偏置）。
- 生成器与导出策略：`generator.instanceExports = [STEP, GLB]`、`templateLibraryExports = []`，模板库不导出几何文件；本轮**未修改 generator.py**。

## 0.1.0 - 2026-06-24

- 创建 `c-shaped-brace` 模板目录骨架。
- 建立 `docs/`、`examples/` 目录结构，与 `rectangular-tube-beam` 保持一致。
- 本轮仅创建空白基础文件，未定义参数、几何规则、接口或 CAD 生成逻辑。

