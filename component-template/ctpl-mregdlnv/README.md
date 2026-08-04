# 带柱抓矩管梁

该目录由 RuiWare 组件模板开发器生成，用于维护参数驱动的组件模板，并通过独立实例生成器验证装配关系。

## 参数语义

- `beam_length`: 矩管梁自身成品长度，直接驱动 `beam_body.parameters.length`；预览中按默认 3000mm 模型做 X 向缩放。
- `up_offset`: 上下偏移，沿矩管梁局部 Z 轴；正值表示柱抓贴合中心上移。
- `front_offser`: 前后偏移，沿矩管梁局部 Y 轴；正值表示 +Y 方向。保留该拼写以兼容已生成模板数据。
- `hook_thickness`: 柱抓板厚，仅作为元数据保留，不再用于扣减矩管梁长度。
- `hook_length`: 柱抓长度，驱动左右柱抓零部件实例并用于预览缩放。

## 零部件槽位

- `beam_body`: 矩管横梁 / `tpl-002`
- `left_hook`: 左柱抓 / `tpl-004`
- `right_hook`: 右柱抓 / `tpl-004`

## 装配约束

- `mate-left-hook-to-beam-start`: 左柱抓 `faceB_outer_surface` 贴合矩管梁 `start_end`，目标点为 `[0, front_offser, up_offset]`。
- `mate-right-hook-to-beam-end`: 右柱抓 `faceB_outer_surface` 贴合矩管梁 `end_end`，目标点为 `[beam_length, front_offser, up_offset]`。

生成器会在实例 JSON 中输出 `resolvedInterfaces` 和 `constraintValidation`，用于验证贴合点距离与法向是否正确。
