"""
@File: chart_engine.py
@Description: 核心绘图引擎，接收数据和参数，返回 matplotlib 图表
@Project_Context: Streamlit 应用的绘图核心模块
@Dependencies: matplotlib, pandas, numpy, config, utils
@Communication: 被 app.py 调用，返回 matplotlib Figure 对象
@AI_Notes:
  - 纯绘图逻辑，不包含任何 UI 代码
  - extra_series 支持动态添加任意数量的折线序列
  - show_ci 控制均值线 ±1SD 置信区间带
  - x_range 控制 X 轴显示范围
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from utils import auto_y_axis, annotate_peak, smart_format_value
from config import *

# ============================================================================
# 全局字体设置：中文宋体，英文/数字 Times New Roman
# ============================================================================
plt.rcParams['font.sans-serif'] = ['SimSun', 'Times New Roman']
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题

# 创建自定义字体属性，用于不同语言
from matplotlib import font_manager

# 定义字体路径（Windows 系统）
SIMSUN_FONT = 'SimSun'  # 宋体
TIMES_FONT = 'Times New Roman'  # Times New Roman

def set_font_properties(text, fontsize, is_chinese=True):
    """
    根据文本内容自动设置字体属性
    中文使用宋体，英文/数字使用 Times New Roman
    """
    from matplotlib.font_manager import FontProperties
    
    # 创建字体属性
    font_prop = FontProperties()
    font_prop.set_size(fontsize)
    
    # 检查文本中是否包含中文字符
    has_chinese = any('\u4e00' <= char <= '\u9fff' for char in str(text))
    
    if has_chinese:
        font_prop.set_family(['SimSun', 'Times New Roman'])
    else:
        font_prop.set_family('Times New Roman')
    
    return font_prop

# 额外序列可用的线型
LINESTYLE_OPTIONS = {
    "实线": "-",
    "虚线": "--",
    "点线": ":",
    "点划线": "-.",
    "短虚线": (0, (3, 4)),
}


def draw_epidemic_curve(
    df, time_col, disease_name, chart_type="week",
    figsize=DEFAULT_FIGSIZE, show_peak=True, show_trough=False,
    # 列名映射
    col_current=None, col_prev=None, col_avg_list=None,
    # 图例文字
    label_current="2025年", label_prev="2024年", label_avg="2022–2024年平均",
    # 颜色
    color_2025=COLOR_2025, color_2024=COLOR_2024, color_avg=COLOR_AVG,
    # 字号
    label_fs=LABEL_FS, tick_fs=TICK_FS, legend_fs=LEGEND_FS, title_fs=TITLE_FS,
    # 线条 / 坐标轴
    line_width=LINE_WIDTH, spine_width=SPINE_WIDTH,
    # Y 轴手动覆盖
    y_manual=False, y_min=0.0, y_max=None,
    # 特定时间点标注
    mark_points=None,
    # === 新增参数 ===
    extra_series=None,   # list of dict: {col, label, color, linestyle}
    show_ci=False,       # 是否显示均值 ±1SD 置信区间带
    x_range=None,        # (x_min, x_max) 或 None 表示自动
):
    """
    绘制流行曲线（支持动态序列、X轴范围、置信区间）

    新增参数：
        extra_series : 额外折线序列列表，每项为 dict:
                       {"col": 列名, "label": 图例文字, "color": 颜色, "linestyle": 线型}
        show_ci      : 是否在均值线周围绘制 ±1SD 半透明区间带
        x_range      : (x_min, x_max) 限制 X 轴显示范围，None 为自动
    """
    # ---------- 列名默认值 ----------
    if col_current is None:
        col_current = "2025年病例数"
    if col_prev is None:
        col_prev = "2024年病例数"
    if col_avg_list is None:
        col_avg_list = ["2022年病例数", "2023年病例数", "2024年病例数"]

    # ---------- 字体 ----------
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False

    # ---------- X 轴数据 ----------
    if chart_type == "week":
        x_data = df[time_col]
    else:
        x_data = np.arange(1, len(df) + 1)

    # ---------- 基础 Y 数据 ----------
    y_current = df[col_current]
    y_prev    = df[col_prev]
    y_avg     = df[col_avg_list].mean(axis=1)

    # ---------- 置信区间数据 ----------
    if show_ci and len(col_avg_list) >= 2:
        y_std = df[col_avg_list].std(axis=1, ddof=1)
        y_ci_upper = y_avg + y_std
        y_ci_lower = (y_avg - y_std).clip(lower=0)
    else:
        y_std = None

    # ---------- 画布 ----------
    fig, ax = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # ---------- 收集所有 Y 数据用于 auto_y_axis ----------
    all_y = [y_current, y_prev, y_avg]
    if y_std is not None:
        all_y.append(y_ci_upper)

    # ---------- 基础三条折线 ----------
    ax.plot(x_data, y_current, color=color_2025, linewidth=line_width,
            linestyle="-", label=label_current)
    ax.plot(x_data, y_prev,    color=color_2024, linewidth=line_width,
            linestyle="-", label=label_prev)
    ax.plot(x_data, y_avg,     color=color_avg,  linewidth=line_width,
            linestyle=DASH_STYLE, dash_capstyle="round", label=label_avg)

    # ---------- 置信区间带 ----------
    if y_std is not None:
        ax.fill_between(x_data, y_ci_lower, y_ci_upper,
                        color=color_avg, alpha=0.15, label="±1SD")

    # ---------- 额外动态序列 ----------
    if extra_series:
        for s in extra_series:
            col = s["col"]
            if col not in df.columns:
                continue
            y_extra = df[col]
            all_y.append(y_extra)
            ls = s.get("linestyle", "-")
            ax.plot(x_data, y_extra, color=s.get("color", "#888888"),
                    linewidth=line_width, linestyle=ls,
                    label=s.get("label", col))

    # ---------- 坐标轴样式 ----------
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(spine_width)
    ax.spines["bottom"].set_linewidth(spine_width)
    ax.tick_params(axis="both", which="major", direction="out",
                   length=TICK_LENGTH, width=TICK_WIDTH, labelsize=tick_fs)

    # ---------- Y 轴范围 ----------
    if y_manual and y_max is not None:
        ax.set_ylim(y_min, y_max)
        step = (y_max - y_min) / 4
        ax.set_yticks(np.arange(y_min, y_max + step * 0.01, step))
    else:
        ymax, yticks = auto_y_axis(*all_y)
        ax.set_ylim(0, ymax)
        ax.set_yticks(yticks)

    # ---------- X 轴 ----------
    if chart_type == "week":
        ax.set_xticks(np.arange(1, 53, 2))
        if x_range:
            ax.set_xlim(x_range[0] - 0.5, x_range[1])
        else:
            ax.set_xlim(0.5, 52)
        ax.set_xlabel("周次", fontsize=label_fs)
    else:
        ax.set_xticks(x_data)
        ax.set_xticklabels(df[time_col], fontsize=tick_fs)
        if x_range:
            ax.set_xlim(x_range[0] - 0.5, x_range[1])
        else:
            ax.set_xlim(x_data.iloc[0] - 0.5 if hasattr(x_data, "iloc") else x_data[0] - 0.5,
                        x_data.iloc[-1] if hasattr(x_data, "iloc") else x_data[-1])
        ax.set_xlabel("月份", fontsize=label_fs)

    ax.margins(x=0)
    ax.set_ylabel("报告病例数（例）", fontsize=label_fs)
    ax.set_title(disease_name, fontsize=title_fs, pad=50)

    # ---------- 图例（动态列数） ----------
    handles, labels = ax.get_legend_handles_labels()
    ncol = min(len(handles), 4)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.15),
              ncol=ncol, frameon=False, fontsize=legend_fs)

    # ---------- 峰值标注 ----------
    if show_peak:
        annotate_peak(ax, x_data, y_current, color=color_2025, fontsize=tick_fs)

    # ---------- 谷值标注 ----------
    if show_trough:
        idx = y_current.idxmin()
        px = x_data.iloc[idx] if hasattr(x_data, "iloc") else x_data[idx]
        py = y_current.iloc[idx]
        ax.plot(px, py, "o", color=color_2025, markersize=10, zorder=5)
        ax.annotate(
            smart_format_value(py),
            xy=(px, py), xytext=(0, -18), textcoords="offset points",
            ha="center", va="top", fontsize=tick_fs,
            color=color_2025, fontweight="bold"
        )

    # ---------- 特定时间点标注 ----------
    if mark_points:
        for xv, txt in mark_points:
            x_arr = np.array(x_data)
            closest_idx = int(np.argmin(np.abs(x_arr - xv)))
            yv = float(y_current.iloc[closest_idx])
            ax.axvline(x=xv, color="gray", linewidth=1.2, linestyle="--", alpha=0.6)
            ax.annotate(
                txt,
                xy=(xv, yv), xytext=(6, 0), textcoords="offset points",
                ha="left", va="center", fontsize=tick_fs - 2,
                color="gray",
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="gray", alpha=0.7)
            )

    plt.tight_layout()
    return fig


def draw_facet_curve(
    df,
    disease_col="疾病名称",
    year_col="年份",
    value_col="病例数",
    diseases=None,          # 指定要展示的疾病列表（None = 全部）
    ncols=2,                # 每行子图数
    figsize=None,           # None = 自动按 ncols/nrows 计算
    line_width=3,
    marker_size=6,
    label_fs=13,
    tick_fs=11,
    legend_fs=11,
    title_fs=13,
    spine_width=1.5,
    colors=None,            # 每条折线的颜色列表，None = 使用 FACET_COLORS
    show_legend=True,
    x_label_rotation=45,
    value_label="病例数（例）",
    hspace=0.4,             # 子图行间距（相对子图高度）
    wspace=0.3,             # 子图列间距（相对子图宽度）
):
    """
    绘制多疾病分面折线图（ggplot2 风格）

    数据格式（长表 Long Format）：
        year_col    : 年份列（如 2019, 2020, ...）
        disease_col : 疾病名称列（如 "手足口病", "流感"）
        value_col   : 病例数列（数值）

    参数：
        diseases        : 要展示的疾病名称列表，None 表示使用数据中全部疾病
        ncols           : 每行子图数量（默认 2，即 2×N 布局）
        figsize         : 图表总尺寸，None 时自动计算
        colors          : 各疾病折线颜色列表
        show_legend     : 是否显示图例（年份序列）
        x_label_rotation: X 轴年份标签旋转角度
        value_label     : Y 轴标签文字

    返回：
        fig: matplotlib Figure 对象
    """
    # ---------- 字体 ----------
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False

    # ---------- 确定疾病列表 ----------
    if diseases is None:
        diseases = df[disease_col].dropna().unique().tolist()
    n = len(diseases)
    if n == 0:
        raise ValueError("没有可绘制的疾病数据")

    nrows = (n + ncols - 1) // ncols  # 向上取整

    # ---------- 颜色（按疾病分配） ----------
    if colors is None:
        colors = FACET_COLORS
    disease_colors = {d: colors[i % len(colors)] for i, d in enumerate(diseases)}

    # ---------- 画布 ----------
    if figsize is None:
        figsize = (ncols * 7.0, nrows * 5.0)

    fig, axes = plt.subplots(
        nrows, ncols,
        figsize=figsize,
        sharey=False,   # 各子图 Y 轴独立
        sharex=False,
    )
    fig.patch.set_facecolor("white")

    # 统一为二维数组方便索引
    if n == 1:
        axes = [[axes]]
    elif nrows == 1:
        axes = [axes]
    elif ncols == 1:
        axes = [[ax] for ax in axes]

    # ---------- 逐疾病绘图 ----------
    for idx, disease in enumerate(diseases):
        row, col = divmod(idx, ncols)
        ax = axes[row][col]

        # ggplot 风格背景
        ax.set_facecolor("#F5F5F5")
        ax.grid(color="white", linewidth=1.2, linestyle="-", zorder=0)

        # 筛选该疾病数据，按年份排序
        sub = df[df[disease_col] == disease].copy()
        sub = sub.sort_values(year_col)

        # 每种疾病画一条连续折线，X 轴为年份字符串，颜色按疾病分配
        x_labels = sub[year_col].astype(str).tolist()
        y_vals_plot = sub[value_col].tolist()

        ax.plot(
            x_labels,
            y_vals_plot,
            color=disease_colors[disease],
            linewidth=line_width,
            marker="o",
            markersize=marker_size,
            label=disease,
            zorder=3,
        )

        # 坐标轴样式
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_linewidth(spine_width)
        ax.spines["bottom"].set_linewidth(spine_width)
        ax.tick_params(axis="both", labelsize=tick_fs, direction="out",
                       length=4, width=spine_width * 0.6)
        # 只有最后一行显示 X 轴刻度标签
        is_last_row = (row == nrows - 1) or (idx >= n - ncols)
        if is_last_row:
            ax.tick_params(axis="x", rotation=x_label_rotation)
        else:
            ax.tick_params(axis="x", labelbottom=False)

        # Y 轴自动刻度
        y_series = sub[value_col].dropna()
        if not y_series.empty:
            ymax, yticks = auto_y_axis(y_series)
            ax.set_ylim(0, ymax)
            ax.set_yticks(yticks)

        ax.set_ylabel("")
        ax.set_xlabel("")

        # 暂存疾病名，供 tight_layout 后绘制条带用
        ax._facet_label = disease

    # ---------- 隐藏多余的空白子图 ----------
    total_cells = nrows * ncols
    for blank_idx in range(n, total_cells):
        r, c = divmod(blank_idx, ncols)
        axes[r][c].set_visible(False)

    # ---------- 整图共享轴标题 ----------
    fig.supylabel(value_label, fontsize=label_fs, x=0.02)
    fig.supxlabel("年份", fontsize=label_fs, y=0.01)

    # ---------- tight_layout 后绘制全宽条带 ----------
    # strip_ratio：条带高度占单个子图高度的比例
    strip_ratio = 0.10
    fig.tight_layout(h_pad=0, w_pad=0)
    fig.subplots_adjust(hspace=hspace, wspace=wspace)
    fig.canvas.draw()  # 触发布局计算，使 get_position() 返回最终坐标

    from matplotlib.patches import FancyBboxPatch
    for idx in range(n):
        row, col = divmod(idx, ncols)
        ax = axes[row][col]
        pos = ax.get_position()          # Bbox in figure fraction [x0,y0,x1,y1]
        strip_h_fig = pos.height * strip_ratio
        rect = FancyBboxPatch(
            (pos.x0, pos.y1),            # 左下角（条带紧贴子图顶部）
            pos.width, strip_h_fig,
            boxstyle="square,pad=0",
            facecolor=FACET_STRIP_COLOR,
            edgecolor="none",
            transform=fig.transFigure,
            clip_on=False,
            zorder=5,
        )
        fig.add_artist(rect)
        fig.text(
            pos.x0 + pos.width / 2,
            pos.y1 + strip_h_fig / 2,
            ax._facet_label,
            ha="center", va="center",
            fontsize=title_fs,
            color=FACET_STRIP_TEXT_COLOR,
            transform=fig.transFigure,
            zorder=6,
        )

    return fig


def draw_facet_bar(
    df,
    year_col="年份",
    month_col="月份",
    value_col="发病数",
    years=None,             # 指定要展示的年份列表（None = 全部）
    ncols=2,                # 每行子图数
    figsize=None,           # None = 自动按 ncols/nrows 计算
    bar_width=0.6,          # 柱子宽度
    bar_alpha=0.85,         # 柱子透明度
    bar_color="#4472C4",    # 柱子颜色
    label_fs=13,
    tick_fs=11,
    title_fs=13,
    spine_width=1.5,
    x_label_rotation=0,
    value_label="发病数（例）",
    hspace=0.4,             # 子图行间距
    wspace=0.3,             # 子图列间距
    show_values=False,      # 是否在柱顶显示数值
    # === 新增参数 ===
    y_manual=False,         # 是否手动设置Y轴范围
    y_min=0,                # Y轴最小值
    y_max=None,             # Y轴最大值
    show_grid=True,         # 是否显示网格线
    grid_color="white",     # 网格线颜色
    grid_width=1.2,         # 网格线粗细
    bg_color="#F5F5F5",     # 背景颜色
    title_position="strip", # 标题位置：strip/inside/none
    show_all_xlabels=False, # 是否所有子图都显示X轴标签
    reference_lines=None,   # 参考线列表：[{"value": 100, "color": "red", "label": "目标值"}, ...]
):
    """
    绘制按年份分面的月度柱状图（ggplot2 风格）

    数据格式（长表 Long Format）：
        year_col  : 年份列（如 "2022年", "2023年"）
        month_col : 月份列（如 1, 2, ..., 12）
        value_col : 发病数列（数值）

    参数：
        years           : 要展示的年份列表，None 表示使用数据中全部年份
        ncols           : 每行子图数量（默认 2，即 2×N 布局）
        figsize         : 图表总尺寸，None 时自动计算
        bar_color       : 柱状图颜色
        show_values     : 是否在柱顶显示数值
        x_label_rotation: X 轴月份标签旋转角度
        value_label     : Y 轴标签文字
        y_manual        : 是否手动设置Y轴范围
        y_min           : Y轴最小值（y_manual=True 时生效）
        y_max           : Y轴最大值（y_manual=True 时生效）
        show_grid       : 是否显示网格线
        grid_color      : 网格线颜色
        grid_width      : 网格线粗细
        bg_color        : 背景颜色
        title_position  : 标题位置（strip=顶部条带, inside=子图内部, none=不显示）
        show_all_xlabels: 是否所有子图都显示X轴标签
        reference_lines : 参考线列表，格式：[{"value": 数值, "color": 颜色, "label": 标签文字}, ...]

    返回：
        fig: matplotlib Figure 对象
    """
    # ---------- 字体 ----------
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False

    # ---------- 确定年份列表 ----------
    if years is None:
        years = sorted(df[year_col].dropna().unique().tolist())
    n = len(years)
    if n == 0:
        raise ValueError("没有可绘制的年份数据")

    nrows = (n + ncols - 1) // ncols  # 向上取整

    # ---------- 画布 ----------
    if figsize is None:
        figsize = (ncols * 7.0, nrows * 5.0)

    fig, axes = plt.subplots(
        nrows, ncols,
        figsize=figsize,
        sharey=False,   # 各子图 Y 轴独立
        sharex=True,    # X 轴共享（都是 1-12 月）
    )
    fig.patch.set_facecolor("white")

    # 统一为二维数组方便索引
    if n == 1:
        axes = [[axes]]
    elif nrows == 1:
        axes = [axes]
    elif ncols == 1:
        axes = [[ax] for ax in axes]

    # ---------- 逐年份绘图 ----------
    for idx, year in enumerate(years):
        row, col = divmod(idx, ncols)
        ax = axes[row][col]

        # ggplot 风格背景（可自定义）
        ax.set_facecolor(bg_color)
        if show_grid:
            ax.grid(axis="y", color=grid_color, linewidth=grid_width, linestyle="-", zorder=0)

        # 筛选该年份数据，按月份排序
        sub = df[df[year_col] == year].copy()
        sub = sub.sort_values(month_col)

        # 绘制柱状图
        months = sub[month_col].astype(int).tolist()
        values = sub[value_col].tolist()

        bars = ax.bar(
            months,
            values,
            width=bar_width,
            color=bar_color,
            alpha=bar_alpha,
            edgecolor="none",
            zorder=3,
        )

        # 柱顶数值标签（智能化，黑色）
        if show_values:
            from utils import should_show_label
            # 计算当前年份的Y轴最大值用于智能判断
            y_max_current = max(values) if values else 0
            
            for m, v in zip(months, values):
                # 智能判断：只显示大于阈值的数值
                if should_show_label(v, y_max_current, threshold_ratio=0.05):
                    # 根据数值大小调整标签位置
                    offset = 8 if v < y_max_current * 0.8 else 6
                    ax.annotate(smart_format_value(v),
                                xy=(m, v), xytext=(0, offset), textcoords="offset points",
                                ha="center", va="bottom", fontsize=tick_fs - 2,
                                color="black")

        # 坐标轴样式
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_linewidth(spine_width)
        ax.spines["bottom"].set_linewidth(spine_width)
        ax.tick_params(axis="both", labelsize=tick_fs, direction="out",
                       length=4, width=spine_width * 0.6)

        # X 轴刻度：1-12 月
        ax.set_xticks(range(1, 13))
        ax.set_xticklabels([str(i) for i in range(1, 13)], rotation=x_label_rotation)
        ax.set_xlim(0.5, 12.5)
        
        # X 轴标签显示策略
        is_last_row = (row == nrows - 1) or (idx >= n - ncols)
        if not show_all_xlabels and not is_last_row:
            ax.tick_params(axis="x", labelbottom=False)

        # Y 轴范围（手动或自动）
        if y_manual and y_max is not None:
            ax.set_ylim(y_min, y_max)
            step = (y_max - y_min) / 5
            ax.set_yticks([y_min + step * i for i in range(6)])
        else:
            y_series = sub[value_col].dropna()
            if not y_series.empty:
                ymax, yticks = auto_y_axis(y_series)
                ax.set_ylim(0, ymax)
                ax.set_yticks(yticks)

        # 参考线
        if reference_lines:
            for ref in reference_lines:
                ref_value = ref.get("value", 0)
                ref_color = ref.get("color", "red")
                ref_label = ref.get("label", "")
                ref_linestyle = ref.get("linestyle", "--")
                ref_linewidth = ref.get("linewidth", 1.5)
                
                ax.axhline(y=ref_value, color=ref_color, linestyle=ref_linestyle,
                          linewidth=ref_linewidth, alpha=0.7, zorder=4)
                
                # 在右侧添加标签
                if ref_label:
                    ax.text(12.3, ref_value, ref_label,
                           fontsize=tick_fs - 2, color=ref_color,
                           va="center", ha="left")

        ax.set_ylabel("")
        ax.set_xlabel("")

        # 暂存年份标签，供 tight_layout 后绘制条带用
        ax._facet_label = str(year)
        ax._title_position = title_position  # 保存标题位置设置

    # ---------- 隐藏多余的空白子图 ----------
    total_cells = nrows * ncols
    for blank_idx in range(n, total_cells):
        r, c = divmod(blank_idx, ncols)
        axes[r][c].set_visible(False)

    # ---------- 整图共享轴标题 ----------
    fig.supylabel(value_label, fontsize=label_fs, x=0.02)
    fig.supxlabel("月份", fontsize=label_fs, y=0.01)

    # ---------- tight_layout 后绘制标题 ----------
    strip_ratio = 0.10
    fig.tight_layout(h_pad=0, w_pad=0)
    fig.subplots_adjust(hspace=hspace, wspace=wspace)
    fig.canvas.draw()

    from matplotlib.patches import FancyBboxPatch
    for idx in range(n):
        row, col = divmod(idx, ncols)
        ax = axes[row][col]
        pos = ax.get_position()
        title_pos = ax._title_position
        
        if title_pos == "strip":
            # 顶部条带标题
            strip_h_fig = pos.height * strip_ratio
            rect = FancyBboxPatch(
                (pos.x0, pos.y1),
                pos.width, strip_h_fig,
                boxstyle="square,pad=0",
                facecolor=FACET_STRIP_COLOR,
                edgecolor="none",
                transform=fig.transFigure,
                clip_on=False,
                zorder=5,
            )
            fig.add_artist(rect)
            fig.text(
                pos.x0 + pos.width / 2,
                pos.y1 + strip_h_fig / 2,
                ax._facet_label,
                ha="center", va="center",
                fontsize=title_fs,
                color=FACET_STRIP_TEXT_COLOR,
                transform=fig.transFigure,
                zorder=6,
            )
        elif title_pos == "inside":
            # 子图内部标题（右上角）
            ax.text(0.98, 0.95, ax._facet_label,
                   transform=ax.transAxes,
                   fontsize=title_fs,
                   color=FACET_STRIP_TEXT_COLOR,
                   ha="right", va="top",
                   bbox=dict(boxstyle="round,pad=0.3", 
                            facecolor=FACET_STRIP_COLOR, 
                            edgecolor="none", alpha=0.9))
        # title_pos == "none" 时不显示标题

    return fig


def draw_dual_axis_curve(
    df,
    time_col,
    disease_name,
    chart_type="week",
    figsize=DEFAULT_FIGSIZE,
    # 左Y轴（病例数）配置
    left_col_current=None,
    left_col_prev=None,
    left_col_avg_list=None,
    left_label_current="2025年",
    left_label_prev="2024年",
    left_label_avg="2022–2024年平均",
    left_y_label="报告病例数（例）",
    left_color_2025=COLOR_2025,
    left_color_2024=COLOR_2024,
    left_color_avg=COLOR_AVG,
    # 右Y轴（发病率）配置
    right_col_current=None,
    right_col_prev=None,
    right_col_avg_list=None,
    right_label_current="2025年发病率",
    right_label_prev="2024年发病率",
    right_label_avg="2022–2024年平均发病率",
    right_y_label="发病率（1/10万）",
    right_color_2025="#FF6B9D",
    right_color_2024="#C44569",
    right_color_avg="#A29BFE",
    # 通用样式
    label_fs=LABEL_FS,
    tick_fs=TICK_FS,
    legend_fs=LEGEND_FS,
    title_fs=TITLE_FS,
    line_width=LINE_WIDTH,
    spine_width=SPINE_WIDTH,
    show_peak=False,
    x_range=None,
):
    """
    绘制双Y轴流行曲线（左轴：病例数，右轴：发病率）

    参数：
        df              : 数据框
        time_col        : 时间列名
        disease_name    : 疾病名称（图表标题）
        chart_type      : "week" 或 "month"
        left_*          : 左Y轴相关配置（病例数）
        right_*         : 右Y轴相关配置（发病率）
        x_range         : X轴显示范围 (x_min, x_max)

    返回：
        fig: matplotlib Figure 对象
    """
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False

    # X 轴数据
    if chart_type == "week":
        x_data = df[time_col]
    else:
        x_data = np.arange(1, len(df) + 1)

    # 左Y轴数据（病例数）
    y_left_current = df[left_col_current]
    y_left_prev = df[left_col_prev]
    y_left_avg = df[left_col_avg_list].mean(axis=1)

    # 右Y轴数据（发病率）
    y_right_current = df[right_col_current]
    y_right_prev = df[right_col_prev]
    y_right_avg = df[right_col_avg_list].mean(axis=1)

    # 创建画布和左Y轴
    fig, ax_left = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor("white")
    ax_left.set_facecolor("white")

    # 创建右Y轴
    ax_right = ax_left.twinx()

    # 绘制左Y轴折线（病例数，实线）
    ax_left.plot(x_data, y_left_current, color=left_color_2025, linewidth=line_width,
                 linestyle="-", label=left_label_current, zorder=3)
    ax_left.plot(x_data, y_left_prev, color=left_color_2024, linewidth=line_width,
                 linestyle="-", label=left_label_prev, zorder=3)
    ax_left.plot(x_data, y_left_avg, color=left_color_avg, linewidth=line_width,
                 linestyle=DASH_STYLE, dash_capstyle="round", label=left_label_avg, zorder=3)

    # 绘制右Y轴折线（发病率，虚线）
    ax_right.plot(x_data, y_right_current, color=right_color_2025, linewidth=line_width,
                  linestyle="--", label=right_label_current, zorder=2)
    ax_right.plot(x_data, y_right_prev, color=right_color_2024, linewidth=line_width,
                  linestyle="--", label=right_label_prev, zorder=2)
    ax_right.plot(x_data, y_right_avg, color=right_color_avg, linewidth=line_width,
                  linestyle=":", label=right_label_avg, zorder=2)

    # 左Y轴样式
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["left"].set_linewidth(spine_width)
    ax_left.spines["bottom"].set_linewidth(spine_width)
    ax_left.tick_params(axis="both", which="major", direction="out",
                        length=TICK_LENGTH, width=TICK_WIDTH, labelsize=tick_fs)
    ax_left.set_ylabel(left_y_label, fontsize=label_fs, color="black")
    ax_left.tick_params(axis="y", labelcolor="black")

    # 右Y轴样式
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["right"].set_linewidth(spine_width)
    ax_right.tick_params(axis="y", which="major", direction="out",
                         length=TICK_LENGTH, width=TICK_WIDTH, labelsize=tick_fs)
    ax_right.set_ylabel(right_y_label, fontsize=label_fs, color="black")
    ax_right.tick_params(axis="y", labelcolor="black")

    # 左Y轴范围（自动）
    ymax_left, yticks_left = auto_y_axis(y_left_current, y_left_prev, y_left_avg)
    ax_left.set_ylim(0, ymax_left)
    ax_left.set_yticks(yticks_left)

    # 右Y轴范围（自动）
    ymax_right, yticks_right = auto_y_axis(y_right_current, y_right_prev, y_right_avg)
    ax_right.set_ylim(0, ymax_right)
    ax_right.set_yticks(yticks_right)

    # X 轴设置
    if chart_type == "week":
        ax_left.set_xticks(np.arange(1, 53, 2))
        if x_range:
            ax_left.set_xlim(x_range[0] - 0.5, x_range[1])
        else:
            ax_left.set_xlim(0.5, 52)
        ax_left.set_xlabel("周次", fontsize=label_fs)
    else:
        ax_left.set_xticks(x_data)
        ax_left.set_xticklabels(df[time_col], fontsize=tick_fs)
        if x_range:
            ax_left.set_xlim(x_range[0] - 0.5, x_range[1])
        else:
            ax_left.set_xlim(x_data.iloc[0] - 0.5 if hasattr(x_data, "iloc") else x_data[0] - 0.5,
                             x_data.iloc[-1] if hasattr(x_data, "iloc") else x_data[-1])
        ax_left.set_xlabel("月份", fontsize=label_fs)

    ax_left.margins(x=0)
    ax_left.set_title(disease_name, fontsize=title_fs, pad=50)

    # 合并图例（左轴 + 右轴）
    handles_left, labels_left = ax_left.get_legend_handles_labels()
    handles_right, labels_right = ax_right.get_legend_handles_labels()
    all_handles = handles_left + handles_right
    all_labels = labels_left + labels_right
    ncol = min(len(all_handles), 3)
    ax_left.legend(all_handles, all_labels, loc="upper center",
                   bbox_to_anchor=(0.5, 1.15), ncol=ncol, frameon=False, fontsize=legend_fs)

    # 峰值标注（仅左Y轴当前年）
    if show_peak:
        annotate_peak(ax_left, x_data, y_left_current, color=left_color_2025, fontsize=tick_fs)

    plt.tight_layout()
    return fig


def draw_dual_axis_trend(
    df,
    x_col,
    left_col,
    right_col,
    left_label="发病数",
    right_label="发病率",
    left_color="#f23b3b",
    right_color="#4169e1",
    title="",
    figsize=DEFAULT_FIGSIZE,
    label_fs=LABEL_FS,
    tick_fs=TICK_FS,
    legend_fs=LEGEND_FS,
    title_fs=TITLE_FS,
    line_width=LINE_WIDTH,
    spine_width=SPINE_WIDTH,
    marker_size=6,
    show_marker=True,
    show_peak=False,
    x_range=None,
    # --- 新增参数 ---
    bar_alpha=0.75,             # 柱子透明度
    bar_width=0.6,              # 柱子宽度
    show_bar_labels=False,      # 柱顶显示数值标签
    show_line_labels=False,     # 折线点显示数值标签
    right_decimal=2,            # 右轴（发病率）小数位数
    left_y_manual=False,        # 左轴手动范围
    left_y_max=None,            # 左轴最大值
    right_y_manual=False,       # 右轴手动范围
    right_y_max=None,           # 右轴最大值
    show_right_peak=False,      # 标注右轴峰值
    show_right_trough=False,    # 标注右轴谷值
    show_left_trough=False,     # 标注左轴谷值
    event_marks=None,           # 事件标注 [(年份字符串, 文字), ...]
):
    """
    绘制多年趋势双Y轴图（左轴：病例数柱状图，右轴：发病率折线图）

    参数：
        df               : 数据框
        x_col            : X轴列名（年份）
        left_col         : 左Y轴数据列（病例数）
        right_col        : 右Y轴数据列（发病率）
        left_label       : 左Y轴图例/标题文字
        right_label      : 右Y轴图例/标题文字
        left_color       : 柱状图颜色
        right_color      : 折线颜色
        bar_alpha        : 柱子透明度 (0~1)
        bar_width        : 柱子宽度 (0~1)
        show_bar_labels  : 是否在柱顶显示数值
        show_line_labels : 是否在折线点旁显示数值
        right_decimal    : 右轴数值保留小数位数
        left_y_manual    : 是否手动指定左轴范围
        left_y_max       : 左轴最大值（left_y_manual=True 时生效）
        right_y_manual   : 是否手动指定右轴范围
        right_y_max      : 右轴最大值（right_y_manual=True 时生效）
        show_peak        : 标注左轴峰值
        show_left_trough : 标注左轴谷值
        show_right_peak  : 标注右轴峰值
        show_right_trough: 标注右轴谷值
        event_marks      : 事件标注列表 [(年份字符串, 标注文字), ...]
        x_range          : X轴范围 (起始年份, 结束年份)

    返回：
        fig: matplotlib Figure 对象
    """
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False

    # X轴数据
    x_labels = df[x_col].astype(str).tolist()
    x_pos = list(range(len(x_labels)))

    # X轴范围筛选
    if x_range:
        start_year, end_year = x_range
        try:
            start_idx = x_labels.index(str(start_year))
            end_idx = x_labels.index(str(end_year))
            if start_idx <= end_idx:
                x_labels = x_labels[start_idx:end_idx + 1]
                x_pos = list(range(len(x_labels)))
                df = df.iloc[start_idx:end_idx + 1].reset_index(drop=True)
        except ValueError:
            pass

    # 左右Y轴数据
    y_left = df[left_col].reset_index(drop=True)
    y_right = df[right_col].reset_index(drop=True)

    # 创建画布和左Y轴
    fig, ax_left = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor("white")
    ax_left.set_facecolor("white")

    # 创建右Y轴
    ax_right = ax_left.twinx()

    # 绘制左Y轴柱状图（发病数）
    ax_left.bar(x_pos, y_left, color=left_color, alpha=bar_alpha,
                width=bar_width, label=left_label, zorder=2)

    # 绘制右Y轴折线图（发病率）
    marker_right = "o" if show_marker else "none"
    ax_right.plot(x_pos, y_right, color=right_color, linewidth=line_width,
                  linestyle="-", marker=marker_right, markersize=marker_size,
                  label=right_label, zorder=3)

    # 左Y轴样式
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["right"].set_visible(False)
    ax_left.spines["left"].set_linewidth(spine_width)
    ax_left.spines["bottom"].set_linewidth(spine_width)
    ax_left.tick_params(axis="both", which="major", direction="out",
                        length=TICK_LENGTH, width=TICK_WIDTH, labelsize=tick_fs)
    ax_left.set_ylabel(left_label, fontsize=label_fs, color="black")
    ax_left.tick_params(axis="y", labelcolor="black")

    # 右Y轴样式
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["left"].set_visible(False)
    ax_right.spines["right"].set_linewidth(spine_width)
    ax_right.tick_params(axis="y", which="major", direction="out",
                         length=TICK_LENGTH, width=TICK_WIDTH, labelsize=tick_fs)
    ax_right.set_ylabel(right_label, fontsize=label_fs, color="black")
    ax_right.tick_params(axis="y", labelcolor="black")

    # 右轴刻度格式（小数位数）
    import matplotlib.ticker as mticker
    ax_right.yaxis.set_major_formatter(mticker.FormatStrFormatter(f"%.{right_decimal}f"))

    # 左Y轴范围
    if left_y_manual and left_y_max is not None:
        ax_left.set_ylim(0, left_y_max)
        step = left_y_max / 5
        ax_left.set_yticks([round(step * i) for i in range(6)])
    else:
        ymax_left, yticks_left = auto_y_axis(y_left)
        ax_left.set_ylim(0, ymax_left)
        ax_left.set_yticks(yticks_left)

    # 右Y轴范围
    if right_y_manual and right_y_max is not None:
        ax_right.set_ylim(0, right_y_max)
        step = right_y_max / 5
        ax_right.set_yticks([round(step * i, right_decimal) for i in range(6)])
    else:
        ymax_right, yticks_right = auto_y_axis(y_right)
        ax_right.set_ylim(0, ymax_right)
        ax_right.set_yticks(yticks_right)

    # X轴设置
    ax_left.set_xticks(x_pos)
    ax_left.set_xticklabels(x_labels, fontsize=tick_fs, rotation=45, ha="right")
    ax_left.set_xlim(-0.3, len(x_pos) - 0.7)
    ax_left.set_xlabel("年份", fontsize=label_fs)

    ax_left.set_title(title, fontsize=title_fs, pad=50)

    # 合并图例
    handles_left, labels_left = ax_left.get_legend_handles_labels()
    handles_right, labels_right = ax_right.get_legend_handles_labels()
    ax_left.legend(handles_left + handles_right, labels_left + labels_right,
                   loc="upper center", bbox_to_anchor=(0.5, 1.15),
                   ncol=2, frameon=False, fontsize=legend_fs)

    # ── 柱顶数值标签 ──
    if show_bar_labels:
        for xi, yi in zip(x_pos, y_left):
            ax_left.text(xi, yi, smart_format_value(yi),
                         ha="center", va="bottom", fontsize=tick_fs - 2,
                         color=left_color)

    # ── 折线点数值标签 ──
    if show_line_labels:
        fmt = f"{{:.{right_decimal}f}}"
        for xi, yi in zip(x_pos, y_right):
            ax_right.annotate(fmt.format(yi),
                              xy=(xi, yi), xytext=(0, 6), textcoords="offset points",
                              ha="center", va="bottom", fontsize=tick_fs - 2,
                              color=right_color)

    # ── 左轴峰值标注 ──
    if show_peak:
        idx_max = y_left.idxmax()
        px, py = x_pos[idx_max], y_left.iloc[idx_max]
        ax_left.plot(px, py, "o", color=left_color, markersize=10, zorder=5)
        ax_left.annotate(smart_format_value(py),
                         xy=(px, py), xytext=(0, 12), textcoords="offset points",
                         ha="center", va="bottom", fontsize=tick_fs,
                         color=left_color, fontweight="bold")

    # ── 左轴谷值标注 ──
    if show_left_trough:
        idx_min = y_left.idxmin()
        px, py = x_pos[idx_min], y_left.iloc[idx_min]
        ax_left.plot(px, py, "v", color=left_color, markersize=10, zorder=5)
        ax_left.annotate(smart_format_value(py),
                         xy=(px, py), xytext=(0, -16), textcoords="offset points",
                         ha="center", va="top", fontsize=tick_fs,
                         color=left_color, fontweight="bold")

    # ── 右轴峰值标注 ──
    if show_right_peak:
        idx_max = y_right.idxmax()
        px, py = x_pos[idx_max], y_right.iloc[idx_max]
        fmt = f"{{:.{right_decimal}f}}"
        ax_right.plot(px, py, "o", color=right_color, markersize=10, zorder=5)
        ax_right.annotate(fmt.format(py),
                          xy=(px, py), xytext=(0, 12), textcoords="offset points",
                          ha="center", va="bottom", fontsize=tick_fs,
                          color=right_color, fontweight="bold")

    # ── 右轴谷值标注 ──
    if show_right_trough:
        idx_min = y_right.idxmin()
        px, py = x_pos[idx_min], y_right.iloc[idx_min]
        fmt = f"{{:.{right_decimal}f}}"
        ax_right.plot(px, py, "v", color=right_color, markersize=10, zorder=5)
        ax_right.annotate(fmt.format(py),
                          xy=(px, py), xytext=(0, -16), textcoords="offset points",
                          ha="center", va="top", fontsize=tick_fs,
                          color=right_color, fontweight="bold")

    # ── 事件标注 ──
    if event_marks:
        y_top = ax_left.get_ylim()[1]
        for year_str, event_text in event_marks:
            if year_str in x_labels:
                xi = x_labels.index(year_str)
                ax_left.axvline(xi, color="gray", linestyle="--", linewidth=1, alpha=0.6, zorder=1)
                ax_left.text(xi, y_top * 0.97, event_text,
                             fontsize=tick_fs - 2, color="gray",
                             ha="center", va="top", rotation=0,
                             bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="gray", alpha=0.7))

    plt.tight_layout()
    return fig


def draw_trend_curve(
    df,
    x_col,                  # X 轴列名（年份列）
    series_configs,         # list of dict: {col, label, color, linestyle}
    title="",
    figsize=DEFAULT_FIGSIZE,
    label_fs=LABEL_FS,
    tick_fs=TICK_FS,
    legend_fs=LEGEND_FS,
    title_fs=TITLE_FS,
    line_width=LINE_WIDTH,
    spine_width=SPINE_WIDTH,
    marker_size=6,
    show_marker=True,
    x_label="年份",
    y_label="报告病例数（例）",
    y_manual=False,
    y_min=0.0,
    y_max=None,
    x_label_rotation=45,
    show_peak=False,        # 是否标注峰值
    show_trough=False,      # 是否标注谷值
    event_marks=None,       # 事件标注：[(年份字符串, 标注文字), ...]
    x_range=None,           # X 轴范围：(起始年份字符串, 结束年份字符串) 或 None
    legend_loc="upper center",  # 图例位置
    legend_bbox=(0.5, 1.15),    # 图例锚点
):
    """
    绘制多年时间趋势折线图（自由序列，宽表格式）

    参数：
        df              : 宽表 DataFrame，每列为一个序列
        x_col           : X 轴列名（年份列，值为字符串或数值）
        series_configs  : 序列配置列表，每项为：
                          {"col": 列名, "label": 图例文字,
                           "color": 颜色, "linestyle": 线型}
        title           : 图表标题
        marker_size     : 数据点大小（0 = 不显示）
        show_marker     : 是否显示数据点标记
        x_label_rotation: X 轴标签旋转角度
        show_peak       : 是否标注每条折线的峰值
        show_trough     : 是否标注每条折线的谷值
        event_marks     : 事件标注列表，格式：[(年份字符串, 标注文字), ...]
        x_range         : X 轴显示范围，格式：(起始年份字符串, 结束年份字符串)
        legend_loc      : 图例位置（matplotlib loc 参数）
        legend_bbox     : 图例锚点（bbox_to_anchor 参数）

    返回：
        fig: matplotlib Figure 对象
    """
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    x_labels = df[x_col].astype(str).tolist()
    x_pos = list(range(len(x_labels)))

    # X 轴范围筛选
    if x_range:
        start_year, end_year = x_range
        try:
            start_idx = x_labels.index(str(start_year))
            end_idx = x_labels.index(str(end_year))
            if start_idx <= end_idx:
                x_labels = x_labels[start_idx:end_idx + 1]
                x_pos = list(range(len(x_labels)))
                # 同步筛选数据
                df = df.iloc[start_idx:end_idx + 1].reset_index(drop=True)
        except ValueError:
            pass  # 年份不在数据中，忽略筛选

    all_y = []
    series_data = []  # 保存每条线的数据，供后续标注用
    for s in series_configs:
        col = s["col"]
        if col not in df.columns:
            continue
        y = df[col]
        all_y.append(y)
        marker = "o" if show_marker else "none"
        ax.plot(
            x_pos, y,
            color=s.get("color", "#333333"),
            linewidth=line_width,
            linestyle=s.get("linestyle", "-"),
            marker=marker,
            markersize=marker_size,
            label=s.get("label", col),
            zorder=3,
        )
        series_data.append({"x": x_pos, "y": y, "color": s.get("color", "#333333")})

    # X 轴刻度
    ax.set_xticks(x_pos)
    ax.set_xticklabels(x_labels, fontsize=tick_fs, rotation=x_label_rotation,
                       ha="right" if x_label_rotation > 0 else "center")
    ax.set_xlim(-0.3, len(x_pos) - 0.7)

    # Y 轴
    if y_manual and y_max is not None:
        ax.set_ylim(y_min, y_max)
        step = (y_max - y_min) / 4
        ax.set_yticks(np.arange(y_min, y_max + step * 0.01, step))
    elif all_y:
        ymax, yticks = auto_y_axis(*all_y)
        ax.set_ylim(0, ymax)
        ax.set_yticks(yticks)

    ax.tick_params(axis="y", labelsize=tick_fs)

    # 坐标轴样式
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(spine_width)
    ax.spines["bottom"].set_linewidth(spine_width)
    ax.tick_params(direction="out", length=TICK_LENGTH, width=TICK_WIDTH)

    ax.set_xlabel(x_label, fontsize=label_fs)
    ax.set_ylabel(y_label, fontsize=label_fs)
    ax.set_title(title, fontsize=title_fs, pad=50)

    # 图例
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ncol = min(len(handles), 4)
        ax.legend(loc=legend_loc, bbox_to_anchor=legend_bbox,
                  ncol=ncol, frameon=False, fontsize=legend_fs)

    # ---------- 峰值/谷值标注 ----------
    if show_peak or show_trough:
        for sd in series_data:
            y_vals = sd["y"]
            if show_peak:
                idx_max = y_vals.idxmax()
                px = sd["x"][idx_max]
                py = y_vals.iloc[idx_max]
                ax.plot(px, py, "o", color=sd["color"], markersize=10, zorder=5)
                ax.annotate(
                    smart_format_value(py),
                    xy=(px, py), xytext=(0, 12), textcoords="offset points",
                    ha="center", va="bottom", fontsize=tick_fs,
                    color=sd["color"], fontweight="bold"
                )
            if show_trough:
                idx_min = y_vals.idxmin()
                px = sd["x"][idx_min]
                py = y_vals.iloc[idx_min]
                ax.plot(px, py, "o", color=sd["color"], markersize=10, zorder=5)
                ax.annotate(
                    smart_format_value(py),
                    xy=(px, py), xytext=(0, -18), textcoords="offset points",
                    ha="center", va="top", fontsize=tick_fs,
                    color=sd["color"], fontweight="bold"
                )

    # ---------- 事件标注 ----------
    if event_marks:
        for year_str, event_text in event_marks:
            if year_str in x_labels:
                x_idx = x_labels.index(year_str)
                ax.axvline(x=x_idx, color="gray", linewidth=1.5, linestyle="--",
                           alpha=0.6, zorder=2)
                # 文字标注放在图表顶部
                ax.text(
                    x_idx, ax.get_ylim()[1] * 0.95, event_text,
                    fontsize=tick_fs - 2, color="gray",
                    ha="center", va="top", rotation=0,
                    bbox=dict(boxstyle="round,pad=0.3", fc="white",
                              ec="gray", alpha=0.8)
                )

    plt.tight_layout()
    return fig


def draw_continuous_timeline_bar(
    df,
    year_col="年份",
    month_col="月份",
    value_col="发病数",
    figsize=(16.0, 6.0),
    bar_color="#5B9BD5",
    bar_alpha=0.85,
    bar_width=0.8,
    label_fs=LABEL_FS,
    tick_fs=TICK_FS,
    title_fs=TITLE_FS,
    spine_width=2.0,
    title="",
    y_label="报告病例数（例）",
    show_values=False,
    value_threshold=0.05,  # 显示数值的阈值（相对于最大值）
    y_manual=False,
    y_min=0,
    y_max=None,
    show_grid=True,
    grid_color="#E0E0E0",
    grid_width=1.0,
    bg_color="#FFFFFF",
    reference_lines=None,
    x_tick_interval=3,  # X轴刻度间隔（月）
    event_marks=None,   # 事件标注列表，格式：[{"year":2024,"month":7,"text":"事件名"}]
    event_fontsize=13,  # 事件标注字号
):
    """
    绘制连续时间轴柱状图（跨年份的月度数据）
    
    数据格式（长表 Long Format）：
        year_col  : 年份列（如 "2022年", "2023年"）
        month_col : 月份列（如 1, 2, ..., 12）
        value_col : 发病数列（数值）
    
    参数：
        df              : 数据框
        year_col        : 年份列名
        month_col       : 月份列名
        value_col       : 数值列名
        figsize         : 图表尺寸
        bar_color       : 柱子颜色
        bar_alpha       : 柱子透明度
        bar_width       : 柱子宽度（0-1，相对于间隔）
        title           : 图表标题
        y_label         : Y轴标签
        show_values     : 是否显示柱顶数值
        value_threshold : 显示数值的阈值（低于最大值的此比例不显示）
        y_manual        : 是否手动设置Y轴
        y_min           : Y轴最小值
        y_max           : Y轴最大值
        show_grid       : 是否显示网格线
        grid_color      : 网格线颜色
        grid_width      : 网格线粗细
        bg_color        : 背景颜色
        reference_lines : 参考线列表
        x_tick_interval : X轴刻度间隔（月数）
    
    返回：
        fig: matplotlib Figure 对象
    """
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False
    
    # 数据预处理：创建连续的时间索引
    df_sorted = df.copy()
    
    # 提取年份数字（去掉"年"字）
    df_sorted['year_num'] = df_sorted[year_col].astype(str).str.replace('年', '').astype(int)
    df_sorted['month_num'] = df_sorted[month_col].astype(int)
    
    # 按年份和月份排序
    df_sorted = df_sorted.sort_values(['year_num', 'month_num'])
    
    # 创建连续的时间索引（从第一个数据点开始）
    start_year = df_sorted['year_num'].min()
    start_month = df_sorted[df_sorted['year_num'] == start_year]['month_num'].min()
    
    # 计算每个数据点的位置索引
    df_sorted['time_index'] = (df_sorted['year_num'] - start_year) * 12 + df_sorted['month_num'] - start_month
    
    # 创建画布
    fig, ax = plt.subplots(figsize=figsize)
    fig.patch.set_facecolor("white")
    ax.set_facecolor(bg_color)
    
    # 网格线
    if show_grid:
        ax.grid(axis="y", color=grid_color, linewidth=grid_width, linestyle="-", zorder=0, alpha=0.7)
    
    # 绘制柱状图
    x_positions = df_sorted['time_index'].values
    y_values = df_sorted[value_col].values
    
    ax.bar(x_positions, y_values, width=bar_width, color=bar_color,
           alpha=bar_alpha, edgecolor="none", zorder=3)
    
    # 每年峰值标注：找出每年最大值对应的柱子，标注数字
    if show_values:
        for year_num, grp in df_sorted.groupby('year_num'):
            peak_idx = grp[value_col].idxmax()
            peak_row = grp.loc[peak_idx]
            ax.annotate(
                smart_format_value(peak_row[value_col]),
                xy=(peak_row['time_index'], peak_row[value_col]),
                xytext=(0, 4), textcoords="offset points",
                ha="center", va="bottom", fontsize=tick_fs - 1,
                color="black", fontweight="bold",
            )
    
    # ── X 轴两级标签 ──────────────────────────────────────────────────────────
    # 第一级：月份刻度（按 x_tick_interval 间隔显示）
    x_ticks, x_labels = [], []
    seen = set()
    for _, row in df_sorted.iterrows():
        time_idx = int(row['time_index'])
        month    = int(row['month_num'])
        # 始终显示每年 1 月；其余月份按间隔显示
        if month == 1 or month % x_tick_interval == 1:
            if time_idx not in seen:
                seen.add(time_idx)
                x_ticks.append(time_idx)
                x_labels.append(f"{month}月")

    ax.set_xticks(x_ticks)
    ax.set_xticklabels(x_labels, fontsize=tick_fs, rotation=0)

    x_max_pos = int(max(x_positions))
    ax.set_xlim(-1, x_max_pos + 1)

    # 第二级：年份标签，放在每年第一个月的下方
    from matplotlib.transforms import offset_copy
    year_groups = df_sorted.groupby('year_num')['time_index']
    xaxis_trans = ax.get_xaxis_transform()
    offset_trans = offset_copy(xaxis_trans, fig=fig,
                               x=0, y=-(tick_fs * 2.6 + 6), units='points')
    for year_num, group_idx in year_groups:
        first_x = group_idx.min()  # 该年第一个数据点的位置
        ax.text(
            first_x, 0,
            f"{year_num}年",
            transform=offset_trans,
            ha="center", va="top",
            fontsize=tick_fs,
            clip_on=False,
        )
    
    # Y轴设置
    if y_manual and y_max is not None:
        ax.set_ylim(y_min, y_max)
        step = (y_max - y_min) / 5
        ax.set_yticks([int(y_min + step * i) for i in range(6)])
    else:
        ymax, yticks = auto_y_axis(pd.Series(y_values), force_integer=True)
        ax.set_ylim(0, ymax)
        ax.set_yticks(yticks)
    
    # 参考线
    if reference_lines:
        for ref in reference_lines:
            ref_value = ref.get("value", 0)
            ref_color = ref.get("color", "red")
            ref_label = ref.get("label", "")
            ref_linestyle = ref.get("linestyle", "--")
            ref_linewidth = ref.get("linewidth", 1.5)
            
            ax.axhline(y=ref_value, color=ref_color, linestyle=ref_linestyle,
                      linewidth=ref_linewidth, alpha=0.7, zorder=4)
            
            if ref_label:
                ax.text(max(x_positions) + 0.5, ref_value, ref_label,
                       fontsize=tick_fs - 2, color=ref_color,
                       va="center", ha="left")

    # 事件标注：在指定年月的柱子上方画箭头 + 文字
    if event_marks:
        y_top = ax.get_ylim()[1]
        y_bot = ax.get_ylim()[0]
        y_range = y_top - y_bot
        for ev in event_marks:
            ev_year  = int(ev.get("year", 0))
            ev_month = int(ev.get("month", 1))
            ev_text  = ev.get("text", "")
            match = df_sorted[
                (df_sorted['year_num'] == ev_year) &
                (df_sorted['month_num'] == ev_month)
            ]
            if match.empty:
                continue
            ev_x = match['time_index'].values[0]
            ev_y = match[value_col].values[0]
            
            # 文字位置：柱顶上方 12% 图高处
            text_y = ev_y + y_range * 0.12
            ax.annotate(
                ev_text,
                xy=(ev_x, ev_y),
                xytext=(ev_x, text_y),
                fontsize=event_fontsize,
                ha="center", va="bottom",
                color="#D62728",
                fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", 
                         edgecolor="#D62728", linewidth=1.2, alpha=0.9),
                arrowprops=dict(
                    arrowstyle="->",
                    color="#D62728",
                    lw=1.5,
                    shrinkA=0,
                    shrinkB=0,
                ),
                zorder=10,
            )

    # 坐标轴样式
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(spine_width)
    ax.spines["bottom"].set_linewidth(spine_width)
    ax.tick_params(axis="both", labelsize=tick_fs, direction="out",
                   length=TICK_LENGTH, width=TICK_WIDTH)
    
    ax.set_xlabel("时间", fontsize=label_fs)
    ax.set_ylabel(y_label, fontsize=label_fs)
    
    if title:
        ax.set_title(title, fontsize=title_fs, pad=20)
    
    plt.tight_layout()
    return fig



# ============================================================================
# 通用分面图引擎 (Universal Facet Chart Engine)
# ============================================================================

def _calculate_facet_layout(n_facets):
    """
    计算分面图的最优行列布局
    
    参数:
        n_facets : 分面数量
    
    返回:
        (n_rows, n_cols) : 行数和列数的元组
    
    布局规则:
        - ≤3 个分面: 排成 1 行
        - 4-6 个分面: 排成 2 行
        - >6 个分面: 使用接近正方形的网格布局
    """
    if n_facets <= 3:
        return (1, n_facets)
    elif n_facets <= 6:
        return (2, (n_facets + 1) // 2)
    else:
        n_rows = int(np.ceil(np.sqrt(n_facets)))
        n_cols = int(np.ceil(n_facets / n_rows))
        return (n_rows, n_cols)


def _render_geometry(ax, x_data, y_data, geom_type, **style_params):
    """
    在指定的坐标轴上渲染几何对象
    
    参数:
        ax           : matplotlib Axes 对象
        x_data       : X 轴数据
        y_data       : Y 轴数据
        geom_type    : 几何类型 ('line', 'bar', 'scatter')
        **style_params : 样式参数字典
    
    异常:
        ValueError : 如果 geom_type 不在支持的类型列表中
    """
    if geom_type == 'line':
        line_width = style_params.get('line_width', 1.4)
        line_color = style_params.get('line_color', '#2E86AB')
        show_markers = style_params.get('show_markers', True)
        marker_size = style_params.get('line_marker_size', 6)
        
        # 绘制折线，带数据点标记
        ax.plot(x_data, y_data, 
                linewidth=line_width, 
                color=line_color,
                marker='o' if show_markers else None,
                markersize=marker_size,
                markerfacecolor=line_color,
                markeredgecolor='white',
                markeredgewidth=0.5,
                zorder=4)
    elif geom_type == 'bar':
        bar_width = style_params.get('bar_width', 0.6)
        bar_alpha = style_params.get('bar_alpha', 1.0)
        bar_color = style_params.get('bar_color', '#A23B72')
        ax.bar(x_data, y_data, zorder=3, color=bar_color, width=bar_width, alpha=bar_alpha)
    elif geom_type == 'scatter':
        marker_size = style_params.get('marker_size', 50)
        marker_alpha = style_params.get('marker_alpha', 0.7)
        marker_color = style_params.get('marker_color', '#F18F01')
        ax.scatter(x_data, y_data, zorder=4, color=marker_color, s=marker_size, alpha=marker_alpha)
    else:
        supported = ['line', 'bar', 'scatter']
        raise ValueError(f"不支持的几何类型 '{geom_type}'。支持的类型: {supported}")


def plot_universal_facet_chart(
    df,
    x_col,
    y_col,
    facet_col,
    facet_order=None,
    geom_type='line',
    sharey=True,
    ncols=None,
    fig_width_per_col=5.0,
    fig_height_per_row=4.0,
    hspace=0.4,
    wspace=0.3,
    # 样式参数
    label_fs=12,
    tick_fs=11,
    title_fs=13,
    spine_width=1.5,
    show_grid=True,
    grid_color='#FFFFFF',
    grid_width=1.2,
    bg_color='#F5F5F5',
    # 几何样式参数
    line_width=1.4,
    line_color='#2E86AB',
    show_markers=True,  # 是否显示折线数据点
    line_marker_size=6,  # 折线数据点大小
    bar_width=0.6,
    bar_alpha=1.0,
    bar_color='#A23B72',
    marker_size=50,
    marker_alpha=0.7,
    marker_color='#F18F01',
    # 配色模式
    use_facet_colors=True,  # True=多分面时每个分面不同颜色，False=统一使用单一颜色
    # 轴标签
    x_label=None,  # X 轴标签，None=使用列名
    y_label=None,  # Y 轴标签，None=使用列名
):
    """
    通用分面图绘制引擎
    
    基于 Grammar of Graphics 原理,接受任意 DataFrame 和列名参数,
    动态生成分面可视化图表。支持折线图、柱状图和散点图三种几何类型。
    
    参数:
        df                : pandas DataFrame,包含所有数据
        x_col             : X 轴变量的列名
        y_col             : Y 轴变量的列名(必须为数值型)
        facet_col         : 分面变量的列名(分类变量)
        facet_order       : 分面显示顺序列表,None=使用数据中的顺序
        geom_type         : 几何类型,可选 'line'(折线图)、'bar'(柱状图)、'scatter'(散点图)
        sharey            : 是否共享 Y 轴刻度。True=所有分面使用相同刻度,False=各分面独立刻度
        ncols             : 每行子图数,None=自动计算
        fig_width_per_col : 每列子图的宽度(英寸)
        fig_height_per_row: 每行子图的高度(英寸)
        hspace            : 子图行间距(相对于子图高度)
        wspace            : 子图列间距(相对于子图宽度)
        label_fs          : 轴标签字号
        tick_fs           : 刻度字号
        title_fs          : 分面标题字号
        spine_width       : 轴线粗细
        show_grid         : 是否显示网格线
        grid_color        : 网格线颜色
        grid_width        : 网格线粗细
        bg_color          : 背景颜色
        line_width        : 折线宽度(仅 geom_type='line' 时生效)
        line_color        : 折线颜色(仅 geom_type='line' 时生效)
        show_markers      : 是否在折线上显示数据点标记(仅 geom_type='line' 时生效)
        line_marker_size  : 折线数据点标记大小(仅 geom_type='line' 时生效)
        bar_width         : 柱子宽度(仅 geom_type='bar' 时生效)
        bar_alpha         : 柱子透明度(仅 geom_type='bar' 时生效)
        bar_color         : 柱子颜色(仅 geom_type='bar' 时生效)
        marker_size       : 标记大小(仅 geom_type='scatter' 时生效)
        marker_alpha      : 标记透明度(仅 geom_type='scatter' 时生效)
        marker_color      : 标记颜色(仅 geom_type='scatter' 时生效)
        use_facet_colors  : 配色模式。True=多分面时每个分面使用不同颜色(从FACET_COLORS调色板取色),
                           False=所有分面统一使用单一颜色(line_color/bar_color/marker_color)
        x_label           : X 轴标签文字,None=使用列名
        y_label           : Y 轴标签文字,None=使用列名
    
    返回:
        fig : matplotlib Figure 对象
    
    异常:
        ValueError : 当列名不存在、几何类型不支持或分面列无唯一值时抛出
    
    示例:
        # 时序数据，多分面不同颜色
        fig = plot_universal_facet_chart(df, 'week', 'cases', 'region', 
                                         geom_type='line', use_facet_colors=True)
        
        # 单分面，统一颜色
        fig = plot_universal_facet_chart(df, 'week', 'cases', 'region',
                                         geom_type='bar', use_facet_colors=False,
                                         bar_color='#5B9BD5')
    """
    # ---------- 输入验证 ----------
    # 检查列是否存在
    for col_name, col_desc in [(x_col, 'X轴'), (y_col, 'Y轴'), (facet_col, '分面')]:
        if col_name not in df.columns:
            raise ValueError(f"{col_desc}列 '{col_name}' 在 DataFrame 中不存在")
    
    # 检查几何类型
    supported_geoms = ['line', 'bar', 'scatter']
    if geom_type not in supported_geoms:
        raise ValueError(f"不支持的几何类型 '{geom_type}'。支持的类型: {supported_geoms}")
    
    # 获取分面值（使用自定义顺序或数据顺序）
    if facet_order is not None:
        facet_values = [v for v in facet_order if v in df[facet_col].values]
    else:
        facet_values = df[facet_col].dropna().unique()
    
    n_facets = len(facet_values)
    if n_facets == 0:
        raise ValueError(f"分面列 '{facet_col}' 没有唯一值")
    
    # ---------- 字体设置 ----------
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False
    
    # ---------- 计算布局 ----------
    if ncols is None:
        # 自动计算布局
        n_rows, n_cols = _calculate_facet_layout(n_facets)
    else:
        # 手动指定列数
        n_cols = int(ncols)
        n_rows = (n_facets + n_cols - 1) // n_cols
    
    # ---------- 创建画布 ----------
    figsize = (fig_width_per_col * n_cols, fig_height_per_row * n_rows)
    fig, axes = plt.subplots(
        n_rows, n_cols,
        figsize=figsize,
        sharex=True,  # 共享 X 轴
        sharey=sharey  # 根据参数决定是否共享 Y 轴
    )
    fig.patch.set_facecolor("white")
    
    # 统一为二维数组方便索引
    if n_facets == 1:
        axes = np.array([[axes]])
    elif n_rows == 1:
        axes = axes.reshape(1, -1)
    elif n_cols == 1:
        axes = axes.reshape(-1, 1)
    
    # ---------- Y 轴范围计算 ----------
    if sharey:
        # 共享 Y 轴:计算全局最大值
        global_max = df[y_col].max()
        if pd.isna(global_max) or global_max == 0:
            global_max = 10.0  # 兜底默认值
        y_limit = (0, global_max * 1.15)  # 15% 顶部留白
    
    # ---------- 配色方案 ----------
    from config import FACET_COLORS
    
    if use_facet_colors and n_facets > 1:
        # 多分面模式：每个分面使用不同颜色
        facet_color_map = {}
        for idx, fv in enumerate(facet_values):
            facet_color_map[fv] = FACET_COLORS[idx % len(FACET_COLORS)]
    else:
        # 单色模式：所有分面使用统一颜色
        facet_color_map = None
    
    # ---------- 逐分面绘图 ----------
    style_params = {
        'line_width': line_width,
        'line_color': line_color,
        'show_markers': show_markers,
        'line_marker_size': line_marker_size,
        'bar_width': bar_width,
        'bar_alpha': bar_alpha,
        'bar_color': bar_color,
        'marker_size': marker_size,
        'marker_alpha': marker_alpha,
        'marker_color': marker_color,
    }
    
    for idx, facet_value in enumerate(facet_values):
        row, col = divmod(idx, n_cols)
        ax = axes[row][col]
        
        # 筛选当前分面的数据
        facet_data = df[df[facet_col] == facet_value].copy()
        
        # 按 X 轴排序(确保折线图连续)
        facet_data = facet_data.sort_values(x_col)
        
        x_data = facet_data[x_col]
        y_data = facet_data[y_col]
        
        # 如果启用分面配色，覆盖样式参数中的颜色
        if facet_color_map is not None:
            current_color = facet_color_map[facet_value]
            if geom_type == 'line':
                style_params['line_color'] = current_color
            elif geom_type == 'bar':
                style_params['bar_color'] = current_color
            elif geom_type == 'scatter':
                style_params['marker_color'] = current_color
        
        # 渲染几何对象
        _render_geometry(ax, x_data, y_data, geom_type, **style_params)
        
        # ggplot 风格背景
        ax.set_facecolor(bg_color)
        if show_grid:
            ax.grid(color=grid_color, linewidth=grid_width, linestyle="-", zorder=0)
        ax.set_axisbelow(True)  # 确保网格在数据下方
        
        # 坐标轴样式
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_linewidth(spine_width)
        ax.spines["bottom"].set_linewidth(spine_width)
        ax.tick_params(axis="both", labelsize=tick_fs, direction="out",
                       length=4, width=spine_width * 0.6)
        
        # Y 轴范围设置
        if sharey:
            ax.set_ylim(y_limit)
        else:
            # 独立 Y 轴:计算当前分面的最大值
            local_max = y_data.max()
            if pd.isna(local_max) or local_max == 0:
                local_max = 10.0
            ax.set_ylim(0, local_max * 1.15)
        
        # 分面标题（暂存，稍后绘制条带）
        ax._facet_label = str(facet_value)
        
        # 轴标签：不在子图上显示，稍后用 fig.supxlabel/supylabel 统一显示
        ax.set_xlabel("")
        ax.set_ylabel("")
    
    # ---------- 隐藏多余的空白子图 ----------
    total_cells = n_rows * n_cols
    for blank_idx in range(n_facets, total_cells):
        r, c = divmod(blank_idx, n_cols)
        axes[r][c].set_visible(False)
    
    # ---------- 整图共享轴标签 ----------
    # 使用 supxlabel 和 supylabel 在整个图表底部和左侧显示统一的轴标签
    final_x_label = x_label if x_label is not None else x_col
    final_y_label = y_label if y_label is not None else y_col
    
    fig.supxlabel(final_x_label, fontsize=label_fs, y=0.02)
    fig.supylabel(final_y_label, fontsize=label_fs, x=0.02)
    
    # ---------- 布局调整 ----------
    fig.tight_layout(h_pad=0, w_pad=0)
    fig.subplots_adjust(hspace=hspace, wspace=wspace)
    
    # ---------- 绘制分面标签条带 ----------
    # 需要在 tight_layout 之后绘制，以获取准确的子图位置
    fig.canvas.draw()  # 触发布局计算
    
    from matplotlib.patches import FancyBboxPatch
    from config import FACET_STRIP_COLOR, FACET_STRIP_TEXT_COLOR
    
    strip_ratio = 0.10  # 条带高度占子图高度的比例
    
    for idx in range(n_facets):
        row, col = divmod(idx, n_cols)
        ax = axes[row][col]
        pos = ax.get_position()  # 获取子图在 figure 中的位置 [x0, y0, width, height]
        
        strip_h_fig = pos.height * strip_ratio
        
        # 创建条带矩形
        rect = FancyBboxPatch(
            (pos.x0, pos.y1),  # 左下角坐标（条带紧贴子图顶部）
            pos.width, strip_h_fig,  # 宽度和高度
            boxstyle="square,pad=0",
            facecolor=FACET_STRIP_COLOR,
            edgecolor="none",
            transform=fig.transFigure,
            clip_on=False,
            zorder=5,
        )
        fig.add_artist(rect)
        
        # 添加条带文字
        fig.text(
            pos.x0 + pos.width / 2,  # 水平居中
            pos.y1 + strip_h_fig / 2,  # 垂直居中
            ax._facet_label,
            ha="center", va="center",
            fontsize=title_fs,
            color=FACET_STRIP_TEXT_COLOR,
            transform=fig.transFigure,
            zorder=6,
        )
    
    return fig


# ============================================================================
# 矩阵热力图引擎
# ============================================================================

def plot_matrix_heatmap(
    pivot_df,
    title="",
    y_label="",
    x_label="",
    figsize=None,
    cmap="YlOrRd",
    annot=True,
    fmt="d",
    linewidths=0.5,
    linecolor="white",
    cbar_label="病例数（例）",
    label_fs=LABEL_FS,
    tick_fs=TICK_FS,
    title_fs=TITLE_FS,
    spine_width=SPINE_WIDTH,
    make_square=False,
    show_values=True,
    sort_years_desc=True,
    transpose=False,
    cbar_shrink=0.65,
    cbar_nbins=5,
    cbar_aspect=25,
    cbar_position="右侧",
):
    """
    绘制二维矩阵热力图（期刊级样式）
    
    适用场景：
        - 季节性热力图：Y轴=年份，X轴=周次/月份
        - 地区-时间热力图：Y轴=地区/机构，X轴=周次/月份
    
    参数：
        pivot_df        : 透视后的 DataFrame（Index=行维度，Columns=列维度，Values=数值）
        title           : 图表标题
        y_label         : Y 轴标签
        x_label         : X 轴标签
        figsize         : 图表尺寸，None 时自动计算
        cmap            : 配色方案（seaborn colormap 名称）
        annot           : 是否在格子中显示数值
        fmt             : 数值格式（"d"=整数，".1f"=1位小数）
        linewidths      : 格子边框宽度
        linecolor       : 格子边框颜色
        cbar_label      : 颜色条标签
        label_fs        : 轴标签字号
        tick_fs         : 刻度标签字号
        title_fs        : 标题字号
        spine_width     : 坐标轴线粗细
        make_square     : 是否强制正方形网格
        show_values     : 是否显示数值标注（annot 的别名，便于理解）
        sort_years_desc : 是否对年份降序排列（仅当行索引包含"年"字时生效）
        transpose       : 是否转置矩阵
        cbar_shrink     : 颜色条高度比例（0.1-1.0），1.0表示顶天立地
        cbar_nbins      : 颜色条刻度数量，数值越大刻度越密集
        cbar_aspect     : 颜色条宽高比，数值越大柱子越细
        cbar_position   : 颜色条位置，"右侧"或"底部"
    
    返回：
        fig: matplotlib Figure 对象
    
    示例：
        # 季节性热力图
        pivot = df.pivot_table(index='年份', columns='月份', values='病例数', aggfunc='sum', fill_value=0)
        fig = plot_matrix_heatmap(pivot, title='手足口病季节性分布', 
                                  y_label='年份', x_label='月份')
        
        # 地区-时间热力图
        pivot = df.pivot_table(index='地区', columns='周次', values='病例数', aggfunc='sum', fill_value=0)
        fig = plot_matrix_heatmap(pivot, title='各地区周发病分布',
                                  y_label='地区', x_label='周次')
    """
    import seaborn as sns
    
    # ---------- 字体设置 ----------
    plt.rcParams["font.family"] = "SimSun"
    plt.rcParams["axes.unicode_minus"] = False
    
    # ---------- 数据预处理 ----------
    df_plot = pivot_df.copy()
    
    # 转置处理
    if transpose:
        df_plot = df_plot.T
        y_label, x_label = x_label, y_label  # 交换标签
    
    # 年份降序排列（仅当行索引包含"年"字时）
    if sort_years_desc and len(df_plot.index) > 0:
        # 检查索引是否为年份格式
        first_idx = str(df_plot.index[0])
        if "年" in first_idx or first_idx.isdigit():
            try:
                # 尝试按年份降序排列
                df_plot = df_plot.sort_index(ascending=False)
            except Exception:
                pass
    
    # ---------- 尺寸计算 ----------
    n_rows, n_cols = df_plot.shape
    
    if figsize is None:
        # 自适应高度：每行约 0.6 英寸，最小 4 英寸
        fig_height = max(4, n_rows * 0.6 + 1.5)
        # 宽度：每列约 0.5 英寸，最小 8 英寸
        fig_width = max(8, n_cols * 0.5 + 2)
        figsize = (fig_width, fig_height)
    
    # ---------- 创建画布 ----------
    # 根据图例位置调整画布布局
    if cbar_position == "底部":
        fig, ax = plt.subplots(figsize=figsize)
        cbar_kws = {
            "label": cbar_label,
            "shrink": 0.8,  # 底部图例使用固定比例
            "pad": 0.1,     # 与图表的间距
            "orientation": "horizontal",  # 水平方向
        }
    else:
        fig, ax = plt.subplots(figsize=figsize)
        cbar_kws = {
            "label": cbar_label,
            "shrink": cbar_shrink,  # 图例高度比例（由用户自定义）
            "pad": 0.02,     # 与图表的间距
            "aspect": cbar_aspect,    # 图例宽高比(数值越大越细长)
        }
    
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    
    # ---------- 绘制热力图（期刊级样式）----------
    # 使用细边框,呈现精致效果
    sns.heatmap(
        df_plot,
        ax=ax,
        cmap=cmap,
        annot=annot and show_values,
        fmt=fmt,
        linewidths=1.0,  # 1px 白色分隔线
        linecolor="white",  # 白色分隔线
        cbar_kws=cbar_kws,
        annot_kws={"size": tick_fs - 2, "weight": "normal"} if annot and show_values else None,
    )
    
    # ---------- 为颜色条添加边框与优化刻度 ----------
    cbar = ax.collections[0].colorbar
    cbar.outline.set_linewidth(1.0)  # 1px 颜色条边框
    cbar.outline.set_edgecolor('black')
    
    # 优化图例刻度标签(减少数量,提高可读性)
    if cbar_position == "底部":
        cbar.ax.tick_params(labelsize=tick_fs - 1, length=3, width=1.0)
        # 底部图例调整刻度位置
        cbar.ax.xaxis.set_ticks_position('bottom')
    else:
        cbar.ax.tick_params(labelsize=tick_fs - 1, length=3, width=1.0)
    
    # 自动调整刻度数量(避免过于密集)
    import matplotlib.ticker as ticker
    cbar.locator = ticker.MaxNLocator(nbins=cbar_nbins)  # 使用用户自定义的刻度数量
    cbar.update_ticks()
    
    # ---------- X 轴标签防重叠 ----------
    if n_cols > 15:
        ax.set_xticklabels(ax.get_xticklabels(), rotation=45, ha="right", fontsize=tick_fs)
    else:
        ax.set_xticklabels(ax.get_xticklabels(), rotation=0, ha="center", fontsize=tick_fs)
    
    # ---------- Y 轴标签 ----------
    ax.set_yticklabels(ax.get_yticklabels(), rotation=0, fontsize=tick_fs)
    
    # ---------- 正方形网格 ----------
    if make_square:
        ax.set_aspect("equal")
    
    # ---------- 坐标轴样式（精致细边框）----------
    # 显示所有边框并设置为 1px 黑线
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.0)  # 1px 细边框
        spine.set_edgecolor('black')
    
    # ---------- 刻度样式 ----------
    ax.tick_params(
        axis='both',
        which='major',
        direction='out',
        length=3,  # 3px 刻度长度
        width=1.0,  # 1px 刻度宽度
        labelsize=tick_fs,
        color='black'
    )
    
    # ---------- 标签与标题 ----------
    if y_label:
        ax.set_ylabel(y_label, fontsize=label_fs, weight='normal', 
                      fontproperties=set_font_properties(y_label, label_fs))
    if x_label:
        ax.set_xlabel(x_label, fontsize=label_fs, weight='normal',
                      fontproperties=set_font_properties(x_label, label_fs))
    if title:
        ax.set_title(title, fontsize=title_fs, pad=20, weight='bold',
                     fontproperties=set_font_properties(title, title_fs))
    
    # ---------- 设置刻度标签字体 ----------
    # X轴刻度标签
    for label in ax.get_xticklabels():
        label.set_fontproperties(set_font_properties(label.get_text(), tick_fs))
    
    # Y轴刻度标签
    for label in ax.get_yticklabels():
        label.set_fontproperties(set_font_properties(label.get_text(), tick_fs))
    
    # 设置颜色条标签字体
    if cbar_position == "底部":
        cbar.set_label(cbar_label, fontproperties=set_font_properties(cbar_label, tick_fs), labelpad=10)
    else:
        cbar.set_label(cbar_label, fontproperties=set_font_properties(cbar_label, tick_fs))
    
    plt.tight_layout()
    return fig
