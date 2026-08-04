# Omega Column Multi-Instance Test Report

## Test Scope

使用同一 `omega-column` 模板、Q235 冷弯薄壁钢材料和相同孔型规则，仅改变立柱高度，验证 STEP 生成、孔数量计算、规则接口同步和固定接口稳定性。

测试实例：

| 实例 | 实例文件 | 高度 (mm) | 孔距 (mm) |
| --- | --- | ---: | ---: |
| short | `examples/instance-short.json` | 1000 | 75 |
| standard | `examples/instance-standard.json` | 3000 | 75 |
| long | `examples/instance-long.json` | 6000 | 75 |

## Results

孔数为每个物理面的实际孔数；面1/面2、两个面3和两个面4均分别生成相同孔序列。

| 实例 | 面1/面2每面 | 面3每面 | 面4每面 | 规则接口 | 固定接口 | 接口总数 | STEP 外包尺寸 (mm) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| short | 26 | 26 | 14 | 132 | 6 | 138 | 100 × 70.000063 × 1000 |
| standard | 80 | 79 | 40 | 398 | 6 | 404 | 100 × 70.000063 × 3000 |
| long | 160 | 159 | 80 | 798 | 6 | 804 | 100 × 70.000063 × 6000 |

规则接口数量满足：

`ruleInterfaceCount = 2 × face12HoleCount + 2 × face3HoleCount + 2 × face4HoleCount`

固定接口数量在三种长度下均为 6；接口总数随孔数量同步增加。

## Interface Position Checks

| 实例 | 首个规则接口 | 首个 Z (mm) | 末个规则接口 | 末个 Z (mm) |
| --- | --- | ---: | --- | ---: |
| short | `hole-face1-001` | 20.5 | `hole-face4_bottom-014` | 993 |
| standard | `hole-face1-001` | 20.5 | `hole-face4_bottom-040` | 2943 |
| long | `hole-face1-001` | 20.5 | `hole-face4_bottom-080` | 5943 |

首孔位置不随长度变化；末端接口随孔数量和长度变化，并与对应孔位一致。

## Generated Files

| 实例 | STEP | 接口文件 |
| --- | --- | --- |
| short | `examples/output-short.step` | `examples/interfaces-short.json` |
| standard | `examples/output-standard.step` | `examples/interfaces-standard.json` |
| long | `examples/output-long.step` | `examples/interfaces-long.json` |

三份 STEP 均通过独立 `STEPControl_Reader` 回读，均包含 1 个可传输根，Z 向外包长度与实例高度的误差小于 0.001 mm。三份接口 JSON 均可解析，固定接口、规则接口和总接口计数与生成结果一致。

## Conclusion

多实例测试通过。孔数量随立柱高度增加，规则接口数量与孔数量同步变化，固定接口数量保持不变；三份实例均成功生成可回读 STEP 和独立接口 JSON。交替孔规则按同孔型序列节距计算：圆孔到圆孔、菱形孔到菱形孔、梯形孔到梯形孔均为 75 mm，相邻异型孔为半节距错位。

## Test Limitation

已针对默认实例执行 CAD 快照复核。多实例报告仍以 STEP 独立回读、外包尺寸和接口 JSON 一致性检查作为通过依据。
