# c-shaped-brace 源图参数化分析

## 1. 源图识别

参考图：
- `c-shaped-brace-1.png` —— 横截面详图
- `c-shaped-brace-2.png` —— 正视图
- `c-shaped-brace-3.png` —— 侧视图
- `c-shaped-brace-4.png` —— 三维装配图

从图中可识别的名义尺寸（未标注公差）：

| 项目 | 名义值 | 来源 |
|------|--------|------|
| 截面外高 | 40 mm | 横截面 |
| 翼缘外宽 | 30 mm | 横截面 |
| 卷边高度 | 5 mm | 横截面（卷边/ lip） |
| 总长度 | 3000 mm | 正视图 |
| 两端安装孔直径 | 12 mm | 正视图/侧视图 |
| 安装孔端距（中心到端面） | 20 mm | 正视图 |
| 截面形式 | C 形开口冷弯型钢（带卷边/加劲肋） | 横截面 |

## 2. 零部件定位

- 所属层级：货架框架零部件 → C 型斜撑杆件
- 功能：货架结构中受拉/受压支撑构件
- 安装形式：两端通过贯穿腹板的圆孔与立柱/横梁螺栓连接
- 原料形式：带钢冷弯成型，原料为成卷或定尺钢带（strip-steel）
- 截面特征：冷弯薄壁 C 型截面，包含腹板、上下翼缘、上下卷边（lip），各转角为圆角

## 3. 截面几何分析

### 3.1 截面形状（Y-Z 平面，开口朝 -Y 方向）

```
            上卷边(lip)
             ┌───┐
             │   │
  ┌──────────┘   │ 上翼缘
  │              │
  │     腹板      │
  │              │
  │   ┌──────────┘ 下翼缘
  │   │
  └───┘
  下卷边(lip)
```

- 腹板：位于 Y=0 附近，沿 Z 轴竖直方向
- 上翼缘：位于 Z=+H/2 附近，沿 +Y 方向水平延伸
- 下翼缘：位于 Z=-H/2 附近，沿 +Y 方向水平延伸
- 上卷边：位于翼缘端部，沿 -Z 方向向内弯折（高度 = lipHeight）
- 下卷边：位于翼缘端部，沿 +Z 方向向内弯折（高度 = lipHeight）
- 四个转角处均为圆角（外圆角 R 来自原料 profileStandardData.outerRadius）

### 3.2 坐标系约定

与三维平台零部件接口规则保持一致：

- **原点**：起始端面（X=0）的几何中心
- **+X 方向**：斜撑长度方向，从连接点1指向连接点2
- **+Y 方向**：翼缘方向（截面开口朝 -Y）
- **+Z 方向**：腹板高度方向（向上）
- 横截面位于 Y-Z 平面，沿 X 轴拉伸成型

### 3.3 关键决策

1. **不做倾角处理**：三维图中标注的 30° 是斜撑整体在货架框架中的安装角度，属于装配关系，不属于零件自身几何；本模板保持 X 轴与长度轴重合，倾角由装配模块处理。

2. **卷边默认值**：冷弯 C 型钢通常带有卷边（也叫 lip 或加劲肋）以提高截面刚度，默认卷边高度 5mm，作为用户可编辑参数。

3. **圆角处理**：截面各转角为圆角。外圆角半径来自原料 profileStandardData.outerRadius，内圆角半径 = outerRadius - wallThickness，中性层圆角半径 = outerRadius - wallThickness/2。采用折线+二次贝塞尔曲线近似圆角（与 omega-column 一致），避免复杂的 BRep 拓扑操作。

4. **卷边方向**：卷边向截面内侧弯折，即上卷边沿 -Z 方向、下卷边沿 +Z 方向，卷边末端为自由端（不闭合）。

5. **孔轴方向**：两端安装孔沿 Y 轴方向贯穿腹板（不贯穿翼缘和卷边）。

## 4. 参数体系初步

### 4.1 来自原料库（material）

| 参数名 | 类型 | 说明 |
|--------|------|------|
| wallThickness | number | 壁厚（mm），来自钢带规格 |
| materialGrade | string | 材质牌号，如 Q235 |
| stockLength | number | 原料定尺长度（mm） |
| materialStripWidth | number | 原料带钢宽度（mm） |
| profileStandard | string | 型钢执行标准 |
| outerRadius | number | 外圆角半径（mm），来自原料 profileStandardData |
| innerRadius | number | 内圆角半径（mm），= outerRadius - wallThickness |
| neutralBendRadius | number | 中性层弯曲半径（mm），= outerRadius - wallThickness/2 |
| surfaceTreatment | string\|null | 表面处理，如镀锌 |

### 4.2 用户设计参数（user）

| 参数名 | 类型 | 默认 | 范围/说明 |
|--------|------|------|-----------|
| length | number | 3000 | 杆件总长度，800-6000 mm |
| sectionHeight | number | 40 | 截面外高（腹板高度），30-120 mm |
| flangeWidth | number | 30 | 翼缘外宽，15-80 mm |
| lipHeight | number | 5 | 卷边高度，0-20 mm（0 表示无卷边） |
| holeDiameter | number | 12 | 安装孔直径，5-30 mm |
| holeEdgeDistance | number | 20 | 安装孔端距（中心到端面），≥ holeDiameter/2 |

### 4.3 计算派生参数（computed）

| 参数名 | 计算公式 | 说明 |
|--------|----------|------|
| innerHeight | sectionHeight - 2*wallThickness | 腹板内高 |
| flangeClearWidth | flangeWidth - wallThickness | 翼缘内宽（净宽） |
| developedLength | 按中性层展开计算 | 截面展开长度（带圆角和卷边），需 ≤ materialStripWidth |
| holePitch | length - 2*holeEdgeDistance | 两端孔中心距 |
| lipClearHeight | max(lipHeight - wallThickness, 0) | 卷边有效高度（扣除壁厚） |

### 4.4 模板固定参数（template）

| 参数名 | 值 | 说明 |
|--------|-----|------|
| lengthAxis | "X" | 长度轴 |
| sectionOrientation | "YZ" | 横截面所在平面 |
| openSide | "-Y" | 截面开口方向 |
| holeCount | 2 | 孔数量（两端各1个） |
| holeAxis | "Y" | 孔的轴向方向（贯穿腹板） |

## 5. 校验规则

1. length ∈ [800, stockLength]
2. sectionHeight > 2 * wallThickness（腹板内高 > 0）
3. flangeWidth > wallThickness（翼缘净宽 > 0）
4. lipHeight ≥ 0 且 lipHeight < flangeWidth - wallThickness（卷边不超过翼缘宽度）
5. outerRadius > 0，innerRadius ≥ 0
6. holeDiameter < innerHeight（孔径不超过腹板内高）
7. holeDiameter > wallThickness（孔径大于壁厚）
8. holeEdgeDistance ≥ holeDiameter / 2（端距满足最小边距）
9. holeEdgeDistance + holeDiameter/2 < flangeWidth（孔中心到开口侧有足够材料）
10. holePitch > holeDiameter（两孔不重叠）
11. 截面展开长度 developedLength ≤ materialStripWidth（原料带宽足够）

## 6. 接口（连接点/安装面）

### 6.1 固定接口

| 接口ID | 位置 | 类型 | 说明 |
|--------|------|------|------|
| END_1_CENTER | (0, 0, 0) | point | 起始端面几何中心 |
| END_2_CENTER | (length, 0, 0) | point | 终止端面几何中心 |
| WEB_PLANE | Y=0 | plane | 腹板背面 |
| OPEN_SIDE_Y_MAX | Y=flangeWidth | plane | 开口侧翼缘面（卷边所在侧） |
| LENGTH_AXIS | 沿 X 轴 | axis | 长度轴（构件主轴线） |

### 6.2 规则接口

| 接口ID | 位置公式 | 类型 | 说明 |
|--------|----------|------|------|
| HOLE_1_CENTER | (holeEdgeDistance, flangeWidth-wallThickness/2, 0) | point | 起始端安装孔中心 |
| HOLE_2_CENTER | (length-holeEdgeDistance, flangeWidth-wallThickness/2, 0) | point | 终止端安装孔中心 |
| WEB_FRONT_FACE | -Y 方向外表面 | plane | 腹板正面 |
| TOP_FLANGE_FACE | Z=+sectionHeight/2 | plane | 上翼缘外表面 |
| BOTTOM_FLANGE_FACE | Z=-sectionHeight/2 | plane | 下翼缘外表面 |
| TOP_LIP_FACE | Z=+sectionHeight/2-lipHeight | plane | 上卷边内端面 |
| BOTTOM_LIP_FACE | Z=-sectionHeight/2+lipHeight | plane | 下卷边内端面 |
| LENGTH_1_4_POSITION | X=length/4 | plane | 1/4 长度定位面 |
| LENGTH_1_2_POSITION | X=length/2 | plane | 1/2 长度定位面 |
| LENGTH_3_4_POSITION | X=3*length/4 | plane | 3/4 长度定位面 |
| LIP_EDGE_TOP | (X, flangeWidth, sectionHeight/2-lipHeight) | line | 上卷边边缘线 |
| LIP_EDGE_BOTTOM | (X, flangeWidth, -sectionHeight/2+lipHeight) | line | 下卷边边缘线 |

## 7. 孔型规则

- `end_mounting_holes`：共2个，两端对称布置，贯穿腹板的圆柱形通孔
- 孔直径 = holeDiameter
- 孔位置：两端距端面 holeEdgeDistance 处
- 孔轴向：Y 轴方向
- 两个孔位置使用 `two-end-symmetric` pattern 冗余校核

## 8. 不确定项及假设

| 项目 | 不确定内容 | 假设处理 |
|------|-----------|---------|
| 卷边方向 | 向内还是向外 | 标准冷弯 C 型钢卷边向内弯，按向内处理 |
| 卷边高度 | 图中未明确标注卷边尺寸 | 默认 5mm，作为用户可调参数，允许设为 0（无卷边） |
| 安装孔 | 是否同时贯穿翼缘？ | 按图中侧视图，孔仅在腹板上，不贯穿翼缘 |
| 表面处理 | 图中未标注 | 从原料 surfaceTreatment 字段读取 |
| 圆角半径精确值 | 图中未标注 | 外圆角 R 从原料 profileStandardData.outerRadius 读取 |
| 端部是否切斜角 | 斜撑安装时端部可能需要切割 | 本模板暂不处理端部斜切，保持端面垂直于 X 轴 |
