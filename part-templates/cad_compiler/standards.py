from __future__ import annotations


CATEGORY_TAXONOMY: dict[str, tuple[str, ...]] = {
    "立柱类": ("立柱",),
    "横梁类": ("横梁",),
    "支撑/拉杆类": ("斜撑", "横撑", "拉杆"),
    "连接件类": ("柱抓", "连接件"),
    "附件类": ("底脚", "隔撑", "其他附件"),
    "测试件类": ("测试件",),
}

UNSUPPORTED_CAPABILITIES: dict[str, str] = {
    "sheet-metal-bend": "钣金折弯、展开与回弹",
    "stamping-form": "冲压凸台、压筋和局部成形",
    "thread-geometry": "真实螺纹几何",
    "draft-feature": "拔模特征",
}
