# Change Log

## 0.1.0 - 2026-06-24

- 创建 `rectangular-tube-beam` 模板定义。
- 定义用户、原料、计算和模板四类参数来源及实例/模板可见性与可编辑性。
- 增加测试原料绑定：`6000 × 40 × 25 × 1.5 mm`、Q235 矩形管。
- 增加参数校验、矩形空心截面几何规则、固定接口和规则接口。
- 绑定 `generator.py` 的 `generate` 函数，但未修改生成器实现。
- 明确模板库不导出 GLB；GLB 仅由零部件实例生成。
- 新增 `examples/material-default.json`，模拟原料数据库中的 `6000 × 40 × 25 × 1.5 mm`、Q235 矩形管记录。
- 新增 `examples/instance-default.json`，引用模板和测试原料，并保存参数、计算参数、参数状态、解析接口及空资产记录。
- 默认测试数据不生成 STEP。
- 编写 `generator.py` 第一版：读取模板、原料和实例 JSON，按模板默认值、实例参数、原料字段及计算参数顺序完成参数解析。
- 第一版生成器建立圆角矩形空心截面，并沿局部 `+X` 方向按实例长度拉伸。
- 第一版仅生成基础 STEP 实体，不实现接口 JSON、GLB 和生产图。
- 运行默认测试实例并生成 `examples/output-default.step`；CAD 校核结果为外包尺寸 `3000 × 25 × 40 mm`。
- 校核原料控制参数：截面外高 `40 mm`、外宽 `25 mm`、壁厚 `1.5 mm`、材质 `Q235` 均由 `material-default.json` 解析。
- 通过内外直壁平面坐标差校核四侧壁厚均为 `1.5 mm`。
- 增加接口生成能力，根据 `template.json` 的 `interfaceRules` 输出 `examples/interfaces-default.json`。
- 接口统一使用零部件局部坐标，并包含 `id`、`type`、`featureType`、`position`、`normal`、`compatibleWith`、`drivenBy`。
- 默认实例生成 3 个固定接口和 7 个已解析规则接口；未提供驱动值的参数化规则保留为跳过记录。
- 端面、安装面和长度分位基准的位置均由当前实例参数重新计算，随长度或截面尺寸变化同步更新。
- 默认长度 `3000 mm` 验证：首接口位置 `[0, 0, 0]`、法向 `[-1, 0, 0]`，末端接口位置 `[3000, 0, 0]`、法向 `[1, 0, 0]`。
- 长度改为 `2400 mm` 的同步验证：固定接口仍为 3 个、规则接口仍为 7 个，末端、中心和四分点分别更新为 `2400`、`1200`、`600`、`1800 mm`。
- 增加实例 GLB 导出能力，输出 glTF 2.0 二进制文件，采用 Y-up、米制坐标供三维平台预览。
- 按 `template.json` 的 `validationRules` 实现 range、enum、computed 三类参数校验，并输出 `examples/validation-report.json`。
- 参数校验在实体构建和 STEP/GLB 写入之前执行；校验失败时返回明确错误、退出码 2，且不生成错误模型。
- 默认实例验证通过 8/8 条规则，并生成有效 GLB v2 文件（1 个 mesh、1 个 node、1 个 scene）。
- 使用 `length = 7000 mm` 进行失败测试时正确命中 `length-within-stock`；失败报告正常生成，测试 STEP、GLB 和接口文件均未生成。
