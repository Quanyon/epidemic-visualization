"""
@File: config.py
@Description: 样式配置常量与预设主题
@Project_Context: 集中管理颜色、字号等设计规范
@Communication: 被 chart_engine.py 和 app.py 导入
@AI_Notes: 修改此文件可全局调整图表样式；THEMES 字典供侧边栏一键切换
"""

# 字号配置
LABEL_FS = 24      # 轴标签字号
TICK_FS = 18       # 刻度标签字号
LEGEND_FS = 24     # 图例字号
TITLE_FS = 30      # 标题字号

# 颜色配置
COLOR_2025 = "#f23b3b"    # 2025年折线（红色）
COLOR_2024 = "#4e8edc"    # 2024年折线（蓝色）
COLOR_AVG = "#16b516"     # 平均值折线（绿色）

# 线条样式
LINE_WIDTH = 4
DASH_STYLE = (0, (3, 4))  # 虚线样式

# 坐标轴样式
SPINE_WIDTH = 2.8
TICK_LENGTH = 8
TICK_WIDTH = 2

# 图表尺寸
DEFAULT_FIGSIZE = (9.0, 5.5)
DEFAULT_DPI = 150

# ===============================
# 预设配色主题
# ===============================
THEMES = {
    "默认（红蓝绿）": {
        "color_2025": "#f23b3b",
        "color_2024": "#4e8edc",
        "color_avg":  "#16b516",
    },
    "深色（橙青紫）": {
        "color_2025": "#FF6F00",
        "color_2024": "#00ACC1",
        "color_avg":  "#7E57C2",
    },
    "灰度打印版": {
        "color_2025": "#000000",
        "color_2024": "#777777",
        "color_avg":  "#AAAAAA",
    },
    "学术蓝": {
        "color_2025": "#D32F2F",
        "color_2024": "#1565C0",
        "color_avg":  "#2E7D32",
    },
    "暖色调": {
        "color_2025": "#E53935",
        "color_2024": "#FB8C00",
        "color_avg":  "#8D6E63",
    },
}

# ===============================
# 分面图配色序列（每种疾病一个颜色）
# ===============================
FACET_COLORS = [
    "#E53935",  # 红
    "#1E88E5",  # 蓝
    "#43A047",  # 绿
    "#FB8C00",  # 橙
    "#8E24AA",  # 紫
    "#00ACC1",  # 青
    "#6D4C41",  # 棕
    "#3949AB",  # 靛
]

# 分面图默认尺寸（2列布局）
FACET_FIGSIZE = (14.0, 10.0)

# 分面标题栏样式
FACET_STRIP_COLOR = "#E0E0E0"   # 灰底
FACET_STRIP_TEXT_COLOR = "#333333"  # 深灰字

# ===============================
# 柱状图配色预设
# ===============================
BAR_COLOR_PRESETS = {
    "Excel蓝": "#5B9BD5",
    "学术红": "#C5504B",
    "清新绿": "#70AD47",
    "商务灰": "#7F7F7F",
    "活力橙": "#FFC000",
    "深邃紫": "#7030A0",
    "天空蓝": "#00B0F0",
    "暖阳黄": "#FFD966",
}

# ===============================
# 热力图配色预设
# ===============================
HEATMAP_COLORMAPS = {
    "经典黄橙红": "YlOrRd",
    "清新黄绿蓝": "YlGnBu",
    "蓝色系": "Blues",
    "绿色系": "Greens",
    "橙红渐变": "OrRd",
    "紫蓝渐变": "PuBu",
    "蓝紫渐变": "BuPu",
    "橙色系": "Oranges",
    "红色系": "Reds",
    "紫红渐变": "PuRd",
    "红紫渐变": "RdPu",
    "紫色系": "Purples",
}

# 热力图默认参数
HEATMAP_DEFAULT_CMAP = "YlOrRd"
HEATMAP_DEFAULT_ANNOT = True
HEATMAP_DEFAULT_FMT = "d"
