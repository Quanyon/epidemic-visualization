"""
@File: page_epidemic_curve.py
@Description: 单疾病流行曲线页面模块（上传文件 / 粘贴数据 / 批量导出 / 多年趋势 / 双Y轴）
@Project_Context: Streamlit 应用的 Tab 1，被 app.py 调用
@Dependencies: streamlit, pandas, matplotlib, chart_engine, config
@Communication: 由 app.py 调用 render(export_dpi)，所有样式参数在本模块内部管理
@AI_Notes:
  - 所有样式参数（字号/颜色/尺寸/时间粒度/预设主题）均在本模块内部的 expander 中管理
  - app.py 只传入 export_dpi（全局导出分辨率）
  - widget key 以 "ec_" 开头（epidemic curve），避免与其他 Tab 冲突
  - 缩略图预览在侧边栏中展示，参数来自本模块内部的样式状态
"""
import json
import zipfile
import traceback
import matplotlib.pyplot as plt
import streamlit as st
import pandas as pd
from io import BytesIO, StringIO

from chart_engine import (
    draw_epidemic_curve, draw_trend_curve, draw_dual_axis_curve,
    draw_dual_axis_trend, draw_continuous_timeline_bar,
    plot_matrix_heatmap, LINESTYLE_OPTIONS
)
from config import (
    DEFAULT_DPI, DEFAULT_FIGSIZE, FACET_COLORS,
    COLOR_2025, COLOR_2024, COLOR_AVG,
    LABEL_FS, TICK_FS, LEGEND_FS, TITLE_FS,
    LINE_WIDTH, SPINE_WIDTH, THEMES,
    HEATMAP_COLORMAPS as HEATMAP_CONFIG, HEATMAP_DEFAULT_CMAP
)

# 额外序列备选颜色
EXTRA_COLORS = ["#9C27B0", "#FF9800", "#009688", "#795548",
                "#607D8B", "#E91E63", "#3F51B5", "#CDDC39"]

# 默认样式（与 config 保持一致）
DEFAULT_STYLE = {
    "color_2025":  COLOR_2025,
    "color_2024":  COLOR_2024,
    "color_avg":   COLOR_AVG,
    "label_fs":    LABEL_FS,
    "tick_fs":     TICK_FS,
    "legend_fs":   LEGEND_FS,
    "title_fs":    TITLE_FS,
    "line_width":  float(LINE_WIDTH),
    "spine_width": float(SPINE_WIDTH),
    "fig_width":   DEFAULT_FIGSIZE[0],
    "fig_height":  DEFAULT_FIGSIZE[1],
}


# -------------------------------------------------------
# 工具函数
# -------------------------------------------------------
@st.cache_data
def load_excel(file_bytes, sheet_name):
    return pd.read_excel(BytesIO(file_bytes), sheet_name=sheet_name)

@st.cache_data
def load_csv_text(csv_text):
    """
    智能解析粘贴的表格数据，自动识别分隔符（逗号、Tab、空格等）
    
    参数：
        csv_text: 粘贴的文本数据
    
    返回：
        DataFrame
    
    说明：
        - sep=None: 让 Pandas 自动推断分隔符（支持逗号、Tab、多个空格）
        - engine='python': 使用 Python 引擎以支持自动推断功能
        - 完美兼容 Excel 复制粘贴（Tab 分隔）和手动输入的 CSV（逗号分隔）
    """
    return pd.read_csv(StringIO(csv_text), sep=None, engine='python')

def fig_to_png_bytes(fig, dpi=DEFAULT_DPI):
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    buf.seek(0)
    return buf.read()


# -------------------------------------------------------
# 友好错误提示
# -------------------------------------------------------
def friendly_error(e, chart_type=None, df=None):
    msg = str(e)
    if isinstance(e, KeyError) or "Worksheet" in msg:
        sheet_label = "周次(week)" if chart_type == "week" else "月度(month)"
        st.error(f"❌ 找不到工作表 **'{chart_type}'**")
        st.info(
            f"**修复建议：**\n"
            f"1. 打开 Excel 文件，确认底部有名为 `{chart_type}` 的工作表标签\n"
            f"2. 如果工作表名称不同（如 `Sheet1`），请重命名为 `{chart_type}`\n"
            f"3. 当前选择的时间粒度是「{sheet_label}」，可在「图表样式设置」中切换"
        )
        return
    if "not in index" in msg or "KeyError" in msg or "None of" in msg:
        st.error(f"❌ 数据列名不匹配：{msg}")
        available = "、".join(df.columns.tolist()) if df is not None else "未知"
        st.info(
            f"**修复建议：**\n"
            f"1. 展开「列名映射」面板，将下拉框选为实际的列名\n"
            f"2. 当前数据包含的列：`{available}`\n"
            f"3. 确保时间列、当前年、上一年、均值列都已正确映射"
        )
        return
    if "tokenizing" in msg or "ParserError" in msg or "EmptyDataError" in msg:
        st.error("❌ CSV 数据解析失败")
        st.info(
            "**修复建议：**\n"
            "1. 确保第一行是列名，用英文逗号 `,` 分隔\n"
            "2. 数据行的列数必须与列名行一致\n"
            "3. 不要包含合并单元格或多余的空行"
        )
        return
    if "empty" in msg.lower() or "0 rows" in msg:
        st.error("❌ 数据为空，无法绘图")
        st.info("**修复建议：** 检查上传的文件或粘贴的数据是否包含有效数据行")
        return
    st.error(f"❌ 发生错误：{msg}")
    with st.expander("查看详细错误信息"):
        st.code(traceback.format_exc(), language="text")


# -------------------------------------------------------
# 样式参数面板（迁移自侧边栏，在 Tab 内部管理）
# -------------------------------------------------------
def style_panel_ui() -> dict:
    """
    渲染图表样式设置面板，返回 chart_params 和 thumb_params 以及 chart_type。
    放在可折叠的 expander 中，默认收起，不干扰主流程。
    """
    with st.expander("🎨 图表样式设置", expanded=False):

        # 配置加载
        st.subheader("💾 配置管理")
        cfg_file = st.file_uploader("加载配置文件（.json）", type=["json"], key="ec_cfg_upload")
        if cfg_file is not None:
            try:
                style = {**DEFAULT_STYLE, **json.load(cfg_file)}
                st.success("✅ 配置已加载")
            except Exception:
                st.warning("⚠️ 配置文件格式错误，已使用默认值")
                style = DEFAULT_STYLE.copy()
        else:
            style = DEFAULT_STYLE.copy()

        st.markdown("---")

        # 时间粒度
        chart_type = st.radio(
            "📈 时间粒度",
            options=["week", "month"],
            format_func=lambda x: "周次流行曲线" if x == "week" else "月度流行曲线",
            key="ec_chart_type",
        )

        st.markdown("---")

        # 预设主题
        st.subheader("🎨 预设主题")
        theme_names = ["自定义"] + list(THEMES.keys())
        selected_theme = st.selectbox("一键切换配色方案", theme_names, index=0, key="ec_theme")
        if selected_theme != "自定义":
            t = THEMES[selected_theme]
            style["color_2025"] = t["color_2025"]
            style["color_2024"] = t["color_2024"]
            style["color_avg"]  = t["color_avg"]
            pc1, pc2, pc3 = st.columns(3)
            pc1.color_picker("当前年", value=style["color_2025"], disabled=True, key="ec_tp1")
            pc2.color_picker("上一年", value=style["color_2024"], disabled=True, key="ec_tp2")
            pc3.color_picker("均值",   value=style["color_avg"],  disabled=True, key="ec_tp3")

        st.markdown("---")

        # 图表尺寸
        st.subheader("📐 图表尺寸")
        sc1, sc2 = st.columns(2)
        fig_width  = sc1.number_input("宽度（英寸）", value=style["fig_width"],
                                      step=0.5, min_value=5.0, max_value=20.0, key="ec_fw")
        fig_height = sc2.number_input("高度（英寸）", value=style["fig_height"],
                                      step=0.5, min_value=3.0, max_value=15.0, key="ec_fh")

        # 折线颜色
        st.subheader("🎨 折线颜色")
        if selected_theme == "自定义":
            cc1, cc2, cc3 = st.columns(3)
            color_2025 = cc1.color_picker("当前年",   value=style["color_2025"], key="ec_cp1")
            color_2024 = cc2.color_picker("上一年",   value=style["color_2024"], key="ec_cp2")
            color_avg  = cc3.color_picker("历史均值", value=style["color_avg"],  key="ec_cp3")
        else:
            color_2025 = style["color_2025"]
            color_2024 = style["color_2024"]
            color_avg  = style["color_avg"]
            st.caption(f"当前使用「{selected_theme}」主题配色")

        # 字号
        st.subheader("🔤 字号设置")
        fa, fb = st.columns(2)
        label_fs  = fa.slider("轴标签",   10, 36, style["label_fs"],  step=1, key="ec_lfs")
        tick_fs   = fb.slider("刻度标签",  8, 30, style["tick_fs"],   step=1, key="ec_tfs")
        fc, fd = st.columns(2)
        legend_fs = fc.slider("图例",      8, 30, style["legend_fs"], step=1, key="ec_lgfs")
        title_fs  = fd.slider("标题",     16, 60, style["title_fs"],  step=1, key="ec_ttfs")

        # 线条
        st.subheader("📏 线条 / 坐标轴")
        line_width  = st.slider("折线宽度", 1.0, 8.0, style["line_width"],  step=0.5, key="ec_lw")
        spine_width = st.slider("轴线粗细", 0.5, 6.0, style["spine_width"], step=0.5, key="ec_sw")

        st.markdown("---")

        # 配置保存
        current_style = dict(
            color_2025=color_2025, color_2024=color_2024, color_avg=color_avg,
            label_fs=label_fs, tick_fs=tick_fs, legend_fs=legend_fs, title_fs=title_fs,
            line_width=line_width, spine_width=spine_width,
            fig_width=fig_width, fig_height=fig_height,
        )
        st.download_button(
            label="💾 保存当前配置",
            data=json.dumps(current_style, ensure_ascii=False, indent=2),
            file_name="chart_style.json", mime="application/json",
            use_container_width=True, key="ec_save_cfg"
        )

    # 组装 chart_params
    chart_params = dict(
        chart_type=chart_type,
        figsize=(fig_width, fig_height),
        color_2025=color_2025, color_2024=color_2024, color_avg=color_avg,
        label_fs=label_fs, tick_fs=tick_fs, legend_fs=legend_fs, title_fs=title_fs,
        line_width=line_width, spine_width=spine_width,
    )

    THUMB_SCALE = 0.45
    thumb_params = {
        **chart_params,
        "figsize":     (fig_width * THUMB_SCALE, fig_height * THUMB_SCALE),
        "label_fs":    max(8,  int(label_fs  * THUMB_SCALE)),
        "tick_fs":     max(6,  int(tick_fs   * THUMB_SCALE)),
        "legend_fs":   max(6,  int(legend_fs * THUMB_SCALE)),
        "title_fs":    max(10, int(title_fs  * THUMB_SCALE)),
        "line_width":  max(1.0, line_width  * THUMB_SCALE),
        "spine_width": max(0.5, spine_width * THUMB_SCALE),
    }

    return chart_params, thumb_params, chart_type


# -------------------------------------------------------
# UI 组件
# -------------------------------------------------------
def col_mapping_ui(all_cols, chart_type, key_prefix=""):
    st.markdown("**将 Excel 列名映射到图表序列，并自定义图例文字**")
    time_col_default = "周次" if chart_type == "week" else "月份"
    time_col_guess = time_col_default if time_col_default in all_cols else all_cols[0]
    time_col = st.selectbox("时间列", all_cols,
                            index=all_cols.index(time_col_guess),
                            key=f"{key_prefix}time_col")
    m1, m2 = st.columns(2)
    cur_guess = next((c for c in all_cols if "2025" in c), all_cols[1] if len(all_cols) > 1 else all_cols[0])
    col_current = m1.selectbox("当前年数据列", all_cols, index=all_cols.index(cur_guess),
                               key=f"{key_prefix}col_current")
    label_current = m2.text_input("当前年图例文字", value="2025年", key=f"{key_prefix}label_current")
    m3, m4 = st.columns(2)
    prev_guess = next((c for c in all_cols if "2024" in c), all_cols[2] if len(all_cols) > 2 else all_cols[0])
    col_prev = m3.selectbox("上一年数据列", all_cols, index=all_cols.index(prev_guess),
                            key=f"{key_prefix}col_prev")
    label_prev = m4.text_input("上一年图例文字", value="2024年", key=f"{key_prefix}label_prev")
    avg_candidates = [c for c in all_cols if c not in [time_col, col_current]]
    avg_guess = [c for c in avg_candidates if any(y in c for y in ["2022", "2023", "2024"])]
    col_avg_list = st.multiselect(
        "历史均值列（可多选，自动取均值）",
        options=avg_candidates,
        default=avg_guess if avg_guess else avg_candidates[:3],
        key=f"{key_prefix}col_avg_list"
    )
    label_avg = st.text_input("历史均值图例文字", value="2022–2024年平均",
                              key=f"{key_prefix}label_avg")
    show_ci = False
    if len(col_avg_list) >= 2:
        show_ci = st.checkbox("显示均值 ±1SD 置信区间带", value=False,
                              key=f"{key_prefix}show_ci")
    elif len(col_avg_list) == 1:
        st.caption("💡 选择 2 列以上均值数据可启用置信区间带")
    return dict(time_col=time_col, col_current=col_current, col_prev=col_prev,
                col_avg_list=col_avg_list, label_current=label_current,
                label_prev=label_prev, label_avg=label_avg, show_ci=show_ci)


def extra_series_ui(all_cols, used_cols, key_prefix=""):
    available = [c for c in all_cols if c not in used_cols]
    if not available:
        st.caption("所有数据列已被使用，无可添加的序列")
        return []
    num = st.number_input("添加额外折线数量", min_value=0, max_value=min(8, len(available)),
                          value=0, step=1, key=f"{key_prefix}extra_num")
    series_list = []
    ls_names = list(LINESTYLE_OPTIONS.keys())
    for i in range(int(num)):
        st.markdown(f"**序列 {i + 1}**")
        ec1, ec2 = st.columns(2)
        col = ec1.selectbox("数据列", available, index=min(i, len(available) - 1),
                            key=f"{key_prefix}extra_col_{i}")
        label = ec2.text_input("图例文字", value=col, key=f"{key_prefix}extra_label_{i}")
        ec3, ec4 = st.columns(2)
        color = ec3.color_picker("颜色", value=EXTRA_COLORS[i % len(EXTRA_COLORS)],
                                 key=f"{key_prefix}extra_color_{i}")
        ls_name = ec4.selectbox("线型", ls_names, index=0, key=f"{key_prefix}extra_ls_{i}")
        series_list.append({"col": col, "label": label, "color": color,
                            "linestyle": LINESTYLE_OPTIONS[ls_name]})
    return series_list


def x_range_ui(chart_type, key_prefix=""):
    enable = st.checkbox("自定义 X 轴显示范围", value=False, key=f"{key_prefix}x_range_on")
    if not enable:
        return None
    if chart_type == "week":
        xc1, xc2 = st.columns(2)
        x_min = xc1.number_input("起始周次", min_value=1, max_value=52, value=1,
                                 step=1, key=f"{key_prefix}x_min")
        x_max = xc2.number_input("结束周次", min_value=1, max_value=52, value=52,
                                 step=1, key=f"{key_prefix}x_max")
    else:
        xc1, xc2 = st.columns(2)
        x_min = xc1.number_input("起始月份", min_value=1, max_value=12, value=1,
                                 step=1, key=f"{key_prefix}x_min")
        x_max = xc2.number_input("结束月份", min_value=1, max_value=12, value=12,
                                 step=1, key=f"{key_prefix}x_max")
    if x_min >= x_max:
        st.warning("起始值必须小于结束值")
        return None
    return (x_min, x_max)


def annotation_ui(key_prefix=""):
    show_peak   = st.checkbox("标注当前年峰值", value=True,  key=f"{key_prefix}peak")
    show_trough = st.checkbox("标注当前年谷值", value=False, key=f"{key_prefix}trough")
    st.markdown("**特定时间点标注**（如节假日、疫情事件）")
    mark_input = st.text_area(
        "每行一条，格式：`数值, 标注文字`",
        placeholder="例：\n5, 春节\n20, 学校开学",
        height=80, key=f"{key_prefix}mark_input"
    )
    mark_points = []
    for line in mark_input.strip().splitlines():
        line = line.strip()
        if "," in line:
            try:
                xv, txt = line.split(",", 1)
                mark_points.append((float(xv.strip()), txt.strip()))
            except ValueError:
                pass
    return show_peak, show_trough, mark_points or None


def y_axis_ui(key_prefix=""):
    y_manual = st.checkbox("手动指定 Y 轴范围", value=False, key=f"{key_prefix}y_manual")
    if y_manual:
        yc1, yc2 = st.columns(2)
        y_min_val = yc1.number_input("Y 轴最小值", value=0.0,   step=10.0, key=f"{key_prefix}ymin")
        y_max_val = yc2.number_input("Y 轴最大值", value=500.0, step=10.0, key=f"{key_prefix}ymax")
    else:
        y_min_val, y_max_val = 0.0, None
    return y_manual, y_min_val, y_max_val


# -------------------------------------------------------
# 核心渲染函数（Tab 1 / Tab 2 共用）
# -------------------------------------------------------
def render_chart(df, disease_name, all_cols, key_prefix, chart_params, thumb_params,
                 chart_type, export_dpi, show_thumb=True):
    with st.expander("📋 查看数据（前5行）"):
        st.dataframe(df.head(), use_container_width=True)
    st.markdown("---")

    with st.expander("🗂️ 列名映射 & 图例文字", expanded=False):
        mapping = col_mapping_ui(all_cols, chart_type, key_prefix=key_prefix)

    with st.expander("➕ 额外数据序列", expanded=False):
        st.markdown("在基础三条线之外，添加更多折线序列")
        used = [mapping["time_col"], mapping["col_current"], mapping["col_prev"]]
        extra = extra_series_ui(all_cols, used, key_prefix=key_prefix)

    with st.expander("📏 X 轴范围", expanded=False):
        x_range = x_range_ui(chart_type, key_prefix=key_prefix)

    with st.expander("📊 Y 轴范围设置", expanded=False):
        y_manual, y_min_val, y_max_val = y_axis_ui(key_prefix=key_prefix)

    with st.expander("📌 标注设置", expanded=False):
        show_peak, show_trough, mark_points = annotation_ui(key_prefix=key_prefix)

    st.markdown("---")

    if not mapping["col_avg_list"]:
        st.warning("⚠️ 请至少选择一列作为历史均值数据")
        return

    show_ci = mapping.pop("show_ci")
    draw_kwargs = dict(
        df=df, disease_name=disease_name,
        show_peak=show_peak, show_trough=show_trough,
        y_manual=y_manual, y_min=y_min_val, y_max=y_max_val,
        mark_points=mark_points,
        extra_series=extra if extra else None,
        show_ci=show_ci,
        x_range=x_range,
        **mapping,
    )

    if show_thumb:
        with st.sidebar:
            st.markdown("---")
            st.subheader("🖼️ 缩略图预览")
            try:
                fig_thumb = draw_epidemic_curve(
                    **{**draw_kwargs, "show_peak": False, "show_trough": False,
                       "mark_points": None, "extra_series": None},
                    **thumb_params,
                )
                st.pyplot(fig_thumb, use_container_width=True)
                plt.close(fig_thumb)
            except Exception:
                st.caption("⏳ 调整参数后预览将自动更新")

    with st.spinner("🎨 正在生成图表..."):
        fig = draw_epidemic_curve(**draw_kwargs, **chart_params)

    st.pyplot(fig, use_container_width=True)
    st.markdown("---")
    _, col_dl, _ = st.columns([1, 2, 1])
    with col_dl:
        png_data = fig_to_png_bytes(fig, dpi=export_dpi)
        st.download_button(
            label=f"📥 下载 PNG（{export_dpi} DPI）",
            data=png_data,
            file_name=f"{disease_name}_{chart_type}_流行曲线.png",
            mime="image/png", use_container_width=True
        )
    plt.close(fig)
    st.success("✅ 图表生成成功！")


# -------------------------------------------------------
# 多年趋势图渲染（Tab 4）
# -------------------------------------------------------
def render_trend(chart_params: dict, export_dpi: int):
    st.markdown("展示某疾病在多个地区或人群中**多年间的发病水平变化趋势**。")

    with st.expander("📋 数据格式说明", expanded=False):
        st.markdown("""
        **宽表格式（Wide Format）**：每列为一个序列（地区/人群），第一列为年份。

        | 年份 | 楚雄州 | 楚雄市 | 禄丰市 |
        |------|--------|--------|--------|
        | 2015 | 850    | 320    | 180    |
        | 2016 | 920    | 350    | 210    |

        工作表名称任意，上传后可选择。
        """)

    trend_file = st.file_uploader("上传 Excel 文件", type=["xlsx"], key="trend_upload")
    if trend_file is None:
        st.info("👆 上传 Excel 文件开始绘图")
        return

    try:
        import openpyxl
        trend_bytes = trend_file.read()
        wb = openpyxl.load_workbook(BytesIO(trend_bytes), read_only=True, data_only=True)
        sheet_names = wb.sheetnames
        wb.close()

        trend_sheet = st.selectbox("选择工作表", sheet_names, key="trend_sheet")
        df_trend = pd.read_excel(BytesIO(trend_bytes), sheet_name=trend_sheet)

        with st.expander("📋 数据预览（前5行）"):
            st.dataframe(df_trend.head(), use_container_width=True)

        st.markdown("---")

        all_cols = list(df_trend.columns)
        x_col = st.selectbox(
            "X 轴列（年份）", all_cols,
            index=next((i for i, c in enumerate(all_cols)
                        if "年" in str(c) or "year" in str(c).lower()), 0),
            key="tr_x_col"
        )

        data_cols = [c for c in all_cols if c != x_col]
        if not data_cols:
            st.warning("⚠️ 除年份列外没有可用的数据列")
            return

        st.markdown("**配置折线序列**（至少选择 1 列）")
        selected_cols = st.multiselect(
            "选择要展示的数据列", options=data_cols,
            default=data_cols[:min(3, len(data_cols))],
            key="tr_cols"
        )
        if not selected_cols:
            st.info("请至少选择一列数据")
            return

        series_configs = []
        ls_names = list(LINESTYLE_OPTIONS.keys())
        for i, col in enumerate(selected_cols):
            sc1, sc2, sc3, sc4 = st.columns([2, 2, 1, 1])
            label = sc1.text_input("图例文字", value=str(col), key=f"tr_label_{i}")
            color = sc2.color_picker("颜色", value=FACET_COLORS[i % len(FACET_COLORS)],
                                     key=f"tr_color_{i}")
            ls_name = sc3.selectbox("线型", ls_names, index=0, key=f"tr_ls_{i}")
            series_configs.append({
                "col": col, "label": label, "color": color,
                "linestyle": LINESTYLE_OPTIONS[ls_name],
            })

        st.markdown("---")

        tr_title  = st.text_input("图表标题", value=trend_file.name.replace(".xlsx", ""), key="tr_title")
        tr_ylabel = st.text_input("Y 轴标题", value="报告病例数（例）", key="tr_ylabel")
        tc1, tc2, tc3 = st.columns(3)
        tr_rotation = tc1.slider("X 轴标签旋转", 0, 90, 45, step=15, key="tr_rot")
        tr_marker   = tc2.checkbox("显示数据点", value=True, key="tr_marker")
        tr_msize    = tc3.slider("数据点大小", 2, 12, 6, key="tr_msize") if tr_marker else 6

        with st.expander("📊 Y 轴范围设置", expanded=False):
            y_manual, y_min_val, y_max_val = y_axis_ui(key_prefix="tr_")

        with st.expander("📏 X 轴范围设置", expanded=False):
            tr_x_range_on = st.checkbox("自定义 X 轴显示范围", value=False, key="tr_x_range_on")
            tr_x_range = None
            if tr_x_range_on:
                year_values = df_trend[x_col].astype(str).tolist()
                if len(year_values) >= 2:
                    xrc1, xrc2 = st.columns(2)
                    tr_x_start = xrc1.selectbox("起始年份", year_values, index=0, key="tr_x_start")
                    tr_x_end   = xrc2.selectbox("结束年份", year_values, index=len(year_values)-1, key="tr_x_end")
                    if year_values.index(tr_x_start) <= year_values.index(tr_x_end):
                        tr_x_range = (tr_x_start, tr_x_end)
                    else:
                        st.warning("起始年份必须早于或等于结束年份")

        with st.expander("🎯 图例位置设置", expanded=False):
            legend_presets = {
                "上方居中": ("upper center", (0.5, 1.15)),
                "右上角": ("upper right", (1.0, 1.0)),
                "左上角": ("upper left", (0.0, 1.0)),
                "右下角": ("lower right", (1.0, 0.0)),
                "左下角": ("lower left", (0.0, 0.0)),
                "右侧中间": ("center left", (1.02, 0.5)),
                "左侧中间": ("center right", (-0.02, 0.5)),
            }
            tr_legend_preset = st.selectbox("选择预设位置", list(legend_presets.keys()),
                                            index=0, key="tr_legend_preset")
            tr_legend_loc, tr_legend_bbox = legend_presets[tr_legend_preset]

        with st.expander("📌 标注设置", expanded=False):
            tr_peak   = st.checkbox("标注峰值", value=False, key="tr_peak")
            tr_trough = st.checkbox("标注谷值", value=False, key="tr_trough")
            st.markdown("**事件标注**（如重大疫情、政策变化）")
            event_input = st.text_area(
                "每行一条，格式：`年份, 事件名称`",
                placeholder="例：\n2020, COVID-19\n2015, 疫苗接种政策调整",
                height=80, key="tr_events"
            )
            event_marks = []
            for line in event_input.strip().splitlines():
                line = line.strip()
                if "," in line:
                    try:
                        year_str, event_text = line.split(",", 1)
                        event_marks.append((year_str.strip(), event_text.strip()))
                    except ValueError:
                        pass

        st.markdown("---")

        figsize     = chart_params.get("figsize",     (9.0, 5.5))
        label_fs    = chart_params.get("label_fs",   24)
        tick_fs     = chart_params.get("tick_fs",    18)
        legend_fs   = chart_params.get("legend_fs",  24)
        title_fs    = chart_params.get("title_fs",   30)
        line_width  = chart_params.get("line_width",  4)
        spine_width = chart_params.get("spine_width", 2.8)

        with st.spinner("🎨 正在生成图表..."):
            fig = draw_trend_curve(
                df=df_trend, x_col=x_col, series_configs=series_configs,
                title=tr_title, figsize=figsize,
                label_fs=label_fs, tick_fs=tick_fs, legend_fs=legend_fs,
                title_fs=title_fs, line_width=line_width, spine_width=spine_width,
                marker_size=tr_msize, show_marker=tr_marker,
                y_manual=y_manual, y_min=y_min_val, y_max=y_max_val,
                x_label_rotation=tr_rotation, y_label=tr_ylabel,
                show_peak=tr_peak, show_trough=tr_trough,
                event_marks=event_marks if event_marks else None,
                x_range=tr_x_range,
                legend_loc=tr_legend_loc, legend_bbox=tr_legend_bbox,
            )

        st.pyplot(fig, use_container_width=True)
        st.markdown("---")
        _, col_dl, _ = st.columns([1, 2, 1])
        with col_dl:
            st.download_button(
                label=f"📥 下载 PNG（{export_dpi} DPI）",
                data=fig_to_png_bytes(fig, dpi=export_dpi),
                file_name=f"{tr_title}_多年趋势图.png",
                mime="image/png", use_container_width=True
            )
        plt.close(fig)
        st.success("✅ 图表生成成功！")

    except Exception as e:
        friendly_error(e)


# -------------------------------------------------------
# 双Y轴图表渲染（Tab 5）
# -------------------------------------------------------
def render_dual_axis(chart_params: dict, chart_type: str, export_dpi: int):
    st.markdown("同时展示**病例数**（左Y轴）和**发病率**（右Y轴）的时间趋势。")

    with st.expander("📋 数据格式说明", expanded=False):
        st.markdown("""
        **支持两种数据格式：**

        **格式1：周次/月度流行曲线**（需要 week 或 month 工作表）
        | 周次 | 2025年病例数 | 2024年病例数 | 2025年发病率 | 2024年发病率 |
        |------|--------------|--------------|--------------|--------------|
        | 1    | 125          | 467          | 4.5          | 16.8         |

        **格式2：多年趋势**（工作表名称任意）
        | 年份 | 发病数 | 发病率 |
        |------|--------|--------|
        | 2015 | 281    | 10.14  |
        """)

    dual_file = st.file_uploader("上传 Excel 文件", type=["xlsx"], key="dual_upload")
    if dual_file is None:
        st.info("👆 上传包含病例数和发病率的 Excel 文件")
        return

    try:
        import openpyxl
        file_bytes = dual_file.read()
        wb = openpyxl.load_workbook(BytesIO(file_bytes), read_only=True, data_only=True)
        sheet_names = wb.sheetnames
        wb.close()

        has_week_month = chart_type in sheet_names

        if has_week_month:
            df_dual = load_excel(file_bytes, chart_type)
            disease_name = dual_file.name.replace(".xlsx", "")
            is_trend_format = False
        else:
            st.info(f"💡 未找到 '{chart_type}' 工作表，将使用多年趋势格式")
            dual_sheet = st.selectbox("选择工作表", sheet_names, key="dual_sheet")
            df_dual = pd.read_excel(BytesIO(file_bytes), sheet_name=dual_sheet)
            disease_name = dual_file.name.replace(".xlsx", "")
            is_trend_format = True

        with st.expander("📋 数据预览（前5行）"):
            st.dataframe(df_dual.head(), use_container_width=True)

        st.markdown("---")

        all_cols = list(df_dual.columns)
        figsize     = chart_params.get("figsize",     (9.0, 5.5))
        label_fs    = chart_params.get("label_fs",   24)
        tick_fs     = chart_params.get("tick_fs",    18)
        legend_fs   = chart_params.get("legend_fs",  24)
        title_fs    = chart_params.get("title_fs",   30)
        line_width  = chart_params.get("line_width",  4)
        spine_width = chart_params.get("spine_width", 2.8)

        if is_trend_format:
            # 多年趋势格式
            st.markdown("### 数据列配置")
            time_col_guess = next((c for c in all_cols if "年" in str(c) or "year" in str(c).lower()), all_cols[0])
            time_col = st.selectbox("时间列（年份）", all_cols,
                                   index=all_cols.index(time_col_guess), key="dual_time_col")

            tc1, tc2 = st.columns(2)
            left_col_guess = next((c for c in all_cols if "病例" in c or "发病数" in c), all_cols[1])
            left_col  = tc1.selectbox("病例数列", all_cols, index=all_cols.index(left_col_guess), key="dual_left_col")
            left_label = tc2.text_input("病例数图例", value="发病数", key="dual_left_label")

            tc3, tc4 = st.columns(2)
            right_col_guess = next((c for c in all_cols if "发病率" in c or "率" in c), all_cols[2])
            right_col  = tc3.selectbox("发病率列", all_cols, index=all_cols.index(right_col_guess), key="dual_right_col")
            right_label = tc4.text_input("发病率图例", value="发病率", key="dual_right_label")

            st.markdown("---")

            with st.expander("🎨 颜色配置", expanded=False):
                cc1, cc2 = st.columns(2)
                left_color  = cc1.color_picker("柱状图颜色（发病数）", value="#4472C4", key="dual_left_color")
                right_color = cc2.color_picker("折线颜色（发病率）",   value="#FF0000", key="dual_right_color")

            with st.expander("🏛️ 柱状图样式", expanded=False):
                bs1, bs2 = st.columns(2)
                bar_alpha = bs1.slider("柱子透明度", 0.1, 1.0, 0.75, step=0.05, key="dual_bar_alpha")
                bar_width = bs2.slider("柱子宽度",   0.2, 1.0, 0.60, step=0.05, key="dual_bar_width")

            with st.expander("📊 Y 轴范围与格式", expanded=False):
                st.markdown("**左轴（发病数）**")
                ly1, ly2 = st.columns(2)
                left_y_manual = ly1.checkbox("手动指定左轴最大值", value=False, key="dual_ly_manual")
                left_y_max = ly2.number_input("左轴最大值", min_value=1.0, value=500.0,
                                              step=50.0, key="dual_ly_max") if left_y_manual else None
                st.markdown("**右轴（发病率）**")
                ry1, ry2, ry3 = st.columns(3)
                right_y_manual = ry1.checkbox("手动指定右轴最大值", value=False, key="dual_ry_manual")
                right_y_max = ry2.number_input("右轴最大值", min_value=0.1, value=20.0,
                                               step=1.0, key="dual_ry_max") if right_y_manual else None
                right_decimal = int(ry3.number_input("小数位数", min_value=0, max_value=4,
                                                     value=2, step=1, key="dual_r_decimal"))

            with st.expander("🏷️ 数值标签", expanded=False):
                nl1, nl2 = st.columns(2)
                show_bar_labels  = nl1.checkbox("柱顶显示数值",   value=False, key="dual_bar_labels")
                show_line_labels = nl2.checkbox("折线点显示数值", value=False, key="dual_line_labels")

            with st.expander("📌 峰谷值标注", expanded=False):
                pa1, pa2 = st.columns(2)
                dual_show_peak   = pa1.checkbox("标注左轴峰值（发病数）", value=False, key="dual_peak_trend")
                dual_show_trough = pa2.checkbox("标注左轴谷值（发病数）", value=False, key="dual_trough_trend")
                pa3, pa4 = st.columns(2)
                show_right_peak   = pa3.checkbox("标注右轴峰值（发病率）", value=False, key="dual_r_peak")
                show_right_trough = pa4.checkbox("标注右轴谷值（发病率）", value=False, key="dual_r_trough")

            with st.expander("📅 事件标注", expanded=False):
                st.markdown("每行一条，格式：`年份, 事件名称`")
                dual_event_input = st.text_area(
                    "事件标注", label_visibility="collapsed",
                    placeholder="例：\n2020, COVID-19\n2018, 疫苗政策调整",
                    height=80, key="dual_events"
                )
                dual_event_marks = []
                for line in dual_event_input.strip().splitlines():
                    line = line.strip()
                    if "," in line:
                        try:
                            yr, txt = line.split(",", 1)
                            dual_event_marks.append((yr.strip(), txt.strip()))
                        except ValueError:
                            pass

            with st.expander("📏 X 轴范围", expanded=False):
                dual_x_range_on = st.checkbox("自定义 X 轴显示范围", value=False, key="dual_x_range_on")
                dual_x_range = None
                if dual_x_range_on:
                    year_values = df_dual[time_col].astype(str).tolist()
                    if len(year_values) >= 2:
                        xrc1, xrc2 = st.columns(2)
                        dual_x_start = xrc1.selectbox("起始年份", year_values, index=0, key="dual_x_start")
                        dual_x_end   = xrc2.selectbox("结束年份", year_values,
                                                       index=len(year_values) - 1, key="dual_x_end")
                        if year_values.index(dual_x_start) <= year_values.index(dual_x_end):
                            dual_x_range = (dual_x_start, dual_x_end)

            dual_show_marker = st.checkbox("折线显示数据点", value=True, key="dual_marker")
            st.markdown("---")

            with st.spinner("🎨 正在生成双Y轴图表..."):
                fig = draw_dual_axis_trend(
                    df=df_dual, x_col=time_col,
                    left_col=left_col, right_col=right_col,
                    left_label=left_label, right_label=right_label,
                    left_color=left_color, right_color=right_color,
                    title=disease_name, figsize=figsize,
                    label_fs=label_fs, tick_fs=tick_fs, legend_fs=legend_fs,
                    title_fs=title_fs, line_width=line_width, spine_width=spine_width,
                    show_marker=dual_show_marker,
                    bar_alpha=bar_alpha, bar_width=bar_width,
                    show_bar_labels=show_bar_labels, show_line_labels=show_line_labels,
                    right_decimal=right_decimal,
                    left_y_manual=left_y_manual, left_y_max=left_y_max,
                    right_y_manual=right_y_manual, right_y_max=right_y_max,
                    show_peak=dual_show_peak, show_left_trough=dual_show_trough,
                    show_right_peak=show_right_peak, show_right_trough=show_right_trough,
                    event_marks=dual_event_marks if dual_event_marks else None,
                    x_range=dual_x_range,
                )

        else:
            # 周次/月度流行曲线格式
            time_col_default = "周次" if chart_type == "week" else "月份"
            time_col_guess = time_col_default if time_col_default in all_cols else all_cols[0]
            time_col = st.selectbox("时间列", all_cols, index=all_cols.index(time_col_guess),
                                    key="dual_time_col")

            st.markdown("### 左Y轴配置（病例数）")
            lc1, lc2 = st.columns(2)
            left_cur_guess = next((c for c in all_cols if "2025" in c and "病例" in c), all_cols[1])
            left_col_current = lc1.selectbox("当前年病例数列", all_cols,
                                             index=all_cols.index(left_cur_guess), key="dual_left_cur")
            left_label_current = lc2.text_input("图例文字", value="2025年", key="dual_left_cur_label")

            lc3, lc4 = st.columns(2)
            left_prev_guess = next((c for c in all_cols if "2024" in c and "病例" in c), all_cols[2])
            left_col_prev = lc3.selectbox("上一年病例数列", all_cols,
                                          index=all_cols.index(left_prev_guess), key="dual_left_prev")
            left_label_prev = lc4.text_input("图例文字", value="2024年", key="dual_left_prev_label")

            left_avg_candidates = [c for c in all_cols if c not in [time_col, left_col_current] and "病例" in c]
            left_avg_guess = [c for c in left_avg_candidates if any(y in c for y in ["2022", "2023", "2024"])]
            left_col_avg_list = st.multiselect(
                "历史均值列（病例数）", options=left_avg_candidates,
                default=left_avg_guess if left_avg_guess else left_avg_candidates[:2],
                key="dual_left_avg"
            )
            left_label_avg = st.text_input("历史均值图例文字", value="2022–2024年平均", key="dual_left_avg_label")

            st.markdown("### 右Y轴配置（发病率）")
            rc1, rc2 = st.columns(2)
            right_cur_guess = next((c for c in all_cols if "2025" in c and "发病率" in c), all_cols[3])
            right_col_current = rc1.selectbox("当前年发病率列", all_cols,
                                              index=all_cols.index(right_cur_guess), key="dual_right_cur")
            right_label_current = rc2.text_input("图例文字", value="2025年发病率", key="dual_right_cur_label")

            rc3, rc4 = st.columns(2)
            right_prev_guess = next((c for c in all_cols if "2024" in c and "发病率" in c), all_cols[4])
            right_col_prev = rc3.selectbox("上一年发病率列", all_cols,
                                           index=all_cols.index(right_prev_guess), key="dual_right_prev")
            right_label_prev = rc4.text_input("图例文字", value="2024年发病率", key="dual_right_prev_label")

            right_avg_candidates = [c for c in all_cols if c not in [time_col, right_col_current] and "发病率" in c]
            right_avg_guess = [c for c in right_avg_candidates if any(y in c for y in ["2022", "2023", "2024"])]
            right_col_avg_list = st.multiselect(
                "历史均值列（发病率）", options=right_avg_candidates,
                default=right_avg_guess if right_avg_guess else right_avg_candidates[:2],
                key="dual_right_avg"
            )
            right_label_avg = st.text_input("历史均值图例文字", value="2022–2024年平均发病率", key="dual_right_avg_label")

            st.markdown("---")

            with st.expander("🎨 颜色配置", expanded=False):
                st.markdown("**左Y轴颜色（病例数）**")
                cc1, cc2, cc3 = st.columns(3)
                left_color_2025 = cc1.color_picker("当前年", value="#f23b3b", key="dual_left_c1")
                left_color_2024 = cc2.color_picker("上一年", value="#ffa500", key="dual_left_c2")
                left_color_avg  = cc3.color_picker("均值",   value="#4169e1", key="dual_left_c3")
                st.markdown("**右Y轴颜色（发病率）**")
                cc4, cc5, cc6 = st.columns(3)
                right_color_2025 = cc4.color_picker("当前年", value="#FF6B9D", key="dual_right_c1")
                right_color_2024 = cc5.color_picker("上一年", value="#C44569", key="dual_right_c2")
                right_color_avg  = cc6.color_picker("均值",   value="#A29BFE", key="dual_right_c3")

            with st.expander("📏 X 轴范围", expanded=False):
                x_range = x_range_ui(chart_type, key_prefix="dual_")

            dual_show_peak = st.checkbox("标注左Y轴当前年峰值", value=False, key="dual_peak")
            st.markdown("---")

            if not left_col_avg_list or not right_col_avg_list:
                st.warning("⚠️ 请为左右Y轴分别选择至少一列历史均值数据")
                return

            with st.spinner("🎨 正在生成双Y轴图表..."):
                fig = draw_dual_axis_curve(
                    df=df_dual, time_col=time_col, disease_name=disease_name,
                    chart_type=chart_type, figsize=figsize,
                    left_col_current=left_col_current, left_col_prev=left_col_prev,
                    left_col_avg_list=left_col_avg_list,
                    left_label_current=left_label_current, left_label_prev=left_label_prev,
                    left_label_avg=left_label_avg,
                    left_color_2025=left_color_2025, left_color_2024=left_color_2024,
                    left_color_avg=left_color_avg,
                    right_col_current=right_col_current, right_col_prev=right_col_prev,
                    right_col_avg_list=right_col_avg_list,
                    right_label_current=right_label_current, right_label_prev=right_label_prev,
                    right_label_avg=right_label_avg,
                    right_color_2025=right_color_2025, right_color_2024=right_color_2024,
                    right_color_avg=right_color_avg,
                    label_fs=label_fs, tick_fs=tick_fs, legend_fs=legend_fs,
                    title_fs=title_fs, line_width=line_width, spine_width=spine_width,
                    show_peak=dual_show_peak, x_range=x_range,
                )

        st.pyplot(fig, use_container_width=True)
        st.markdown("---")
        _, col_dl, _ = st.columns([1, 2, 1])
        with col_dl:
            filename_suffix = "多年趋势" if is_trend_format else chart_type
            st.download_button(
                label=f"📥 下载 PNG（{export_dpi} DPI）",
                data=fig_to_png_bytes(fig, dpi=export_dpi),
                file_name=f"{disease_name}_双Y轴_{filename_suffix}.png",
                mime="image/png", use_container_width=True
            )
        plt.close(fig)
        st.success("✅ 双Y轴图表生成成功！")

    except Exception as e:
        friendly_error(e, chart_type=chart_type)


# -------------------------------------------------------
# 热力图渲染（Tab 7）
# -------------------------------------------------------
def render_heatmap(chart_params: dict, export_dpi: int):
    """
    渲染时空与季节性热力图 Tab
    
    支持两种场景：
    1. 季节性热力图：Y轴=年份，X轴=周次/月份
    2. 地区-时间热力图：Y轴=地区，X轴=周次/月份
    """
    st.markdown("展示**二维矩阵热力图**，快速识别季节性发病规律和空间发病趋势。")
    
    with st.expander("📋 数据格式说明（长表 Long Format）", expanded=False):
        st.markdown("""
        **工作表名称：** 任意（上传后可选择）
        
        **必需列（至少3列）：**
        
        | 列名 | 类型 | 说明 |
        |------|------|------|
        | Y轴维度列 | 分类 | 如年份、地区、科室等 |
        | X轴维度列 | 时间 | 如周次、月份等 |
        | 数值列 | 数值 | 如病例数、发病率等 |
        
        **示例数据（季节性热力图）：**
        """)
        st.dataframe(pd.DataFrame({
            "年份":   ["2022年", "2022年", "2023年", "2023年", "2024年", "2024年"],
            "月份":   [1, 2, 1, 2, 1, 2],
            "病例数": [1174, 874, 1200, 950, 360, 150],
        }), use_container_width=True)
        
        st.markdown("**示例数据（地区-时间热力图）：**")
        st.dataframe(pd.DataFrame({
            "地区":   ["楚雄市", "楚雄市", "禄丰市", "禄丰市", "双柏县", "双柏县"],
            "周次":   [1, 2, 1, 2, 1, 2],
            "病例数": [125, 46, 89, 32, 45, 18],
        }), use_container_width=True)
    
    # 文件上传
    heatmap_file = st.file_uploader("上传长表 Excel 文件", type=["xlsx"], key="ec_heatmap_upload")
    
    if heatmap_file is None:
        st.info("👆 上传长表 Excel 文件开始绘制热力图")
        return
    
    try:
        import openpyxl
        heatmap_bytes = heatmap_file.read()
        wb = openpyxl.load_workbook(BytesIO(heatmap_bytes), read_only=True, data_only=True)
        sheet_names = wb.sheetnames
        wb.close()
        
        # 选择工作表
        heatmap_sheet = st.selectbox("选择工作表", sheet_names, key="ec_heatmap_sheet")
        df_heatmap = pd.read_excel(BytesIO(heatmap_bytes), sheet_name=heatmap_sheet)
        
        # 数据预览
        with st.expander("📋 数据预览（前8行）"):
            st.dataframe(df_heatmap.head(8), use_container_width=True)
        
        st.markdown("---")
        
        # ---------- 列名映射 ----------
        all_cols = list(df_heatmap.columns)
        
        st.markdown("### 📊 维度配置")
        
        # Y轴维度选择
        hc1, hc2 = st.columns(2)
        y_axis_col = hc1.selectbox(
            "Y轴维度（行）",
            all_cols,
            index=next((i for i, c in enumerate(all_cols) 
                        if "年" in str(c) or "地区" in str(c) or "区域" in str(c)), 0),
            key="ec_heatmap_y_col",
            help="选择作为热力图行标签的列，如年份、地区等"
        )
        y_label_input = hc2.text_input(
            "Y轴标签文字",
            value=y_axis_col,
            key="ec_heatmap_y_label"
        )
        
        # X轴维度选择
        hc3, hc4 = st.columns(2)
        x_axis_col = hc3.selectbox(
            "X轴维度（列）",
            all_cols,
            index=next((i for i, c in enumerate(all_cols) 
                        if "周" in str(c) or "月" in str(c) or "week" in str(c).lower() or "month" in str(c).lower()), 
                       min(1, len(all_cols) - 1)),
            key="ec_heatmap_x_col",
            help="选择作为热力图列标签的列，如周次、月份等"
        )
        x_label_input = hc4.text_input(
            "X轴标签文字",
            value=x_axis_col,
            key="ec_heatmap_x_label"
        )
        
        # 数值列选择
        hc5, hc6 = st.columns(2)
        value_col = hc5.selectbox(
            "数值列",
            all_cols,
            index=next((i for i, c in enumerate(all_cols) 
                        if "病例" in str(c) or "发病" in str(c) or "数" in str(c) or "count" in str(c).lower()), 
                       min(2, len(all_cols) - 1)),
            key="ec_heatmap_value_col",
            help="选择作为热力图颜色深浅代表的数值列"
        )
        cbar_label = hc6.text_input(
            "颜色条标签",
            value="病例数（例）",
            key="ec_heatmap_cbar_label"
        )
        
        st.markdown("---")
        
        # ---------- 样式配置 ----------
        st.markdown("### 🎨 样式配置")
        
        # 第一行：配色方案、转置、数值标注
        sc1, sc2, sc3 = st.columns([2, 1, 1])
        colormap_options = list(HEATMAP_CONFIG.keys())
        selected_colormap_name = sc1.selectbox(
            "配色方案",
            colormap_options,
            index=0,
            key="ec_heatmap_cmap"
        )
        selected_cmap = HEATMAP_CONFIG[selected_colormap_name]
        
        transpose = sc2.checkbox(
            "🔄 转置矩阵",
            value=False,
            key="ec_heatmap_transpose",
            help="交换行列视角"
        )
        
        show_values = sc3.checkbox(
            "显示数值",
            value=True,
            key="ec_heatmap_show_values",
            help="在格子中显示具体数值"
        )
        
        # 第二行：标题
        chart_title = st.text_input(
            "图表标题（可选）",
            value=heatmap_file.name.replace(".xlsx", ""),
            key="ec_heatmap_title"
        )
        
        # 高级选项
        with st.expander("⚙️ 高级选项", expanded=False):
            ac1, ac2, ac3 = st.columns(3)
            make_square = ac1.checkbox(
                "正方形网格",
                value=False,
                key="ec_heatmap_square",
                help="强制每个格子为正方形"
            )
            sort_years = ac2.checkbox(
                "年份降序排列",
                value=True,
                key="ec_heatmap_sort_years",
                help="最新的年份显示在顶部"
            )
            annot_fmt = ac3.selectbox(
                "数值格式",
                ["d（整数）", ".1f（1位小数）", ".2f（2位小数）"],
                index=0,
                key="ec_heatmap_fmt"
            )
            fmt_value = "d" if "整数" in annot_fmt else annot_fmt.split("（")[0]
            
            # 字号设置（自定义数字输入）
            ac4, ac5, ac6 = st.columns(3)
            heatmap_label_fs = ac4.number_input(
                "轴标签字号", 
                min_value=6, 
                max_value=72, 
                value=14,
                step=1,
                help="设置坐标轴标签的字体大小（6-72）"
            )
            heatmap_tick_fs = ac5.number_input(
                "刻度字号", 
                min_value=6, 
                max_value=72, 
                value=12,
                step=1,
                help="设置刻度标签的字体大小（6-72）"
            )
            heatmap_title_fs = ac6.number_input(
                "标题字号", 
                min_value=6, 
                max_value=72, 
                value=18,
                step=1,
                help="设置图表标题的字体大小（6-72）"
            )
        
        st.markdown("---")
        
        # ---------- 热力图尺寸和图例设置 ----------
        st.subheader("📐 图表尺寸与图例设置")
        
        ac7, ac8, ac9, ac10, ac11 = st.columns(5)
        fig_width = ac7.number_input(
            "热力图宽度（英寸）",
            min_value=4,
            max_value=30,
            value=14,
            step=1,
            help="设置热力图的宽度，单位为英寸"
        )
        fig_height = ac8.number_input(
            "热力图高度（英寸）",
            min_value=4,
            max_value=30,
            value=8,
            step=1,
            help="设置热力图的高度，单位为英寸"
        )
        cbar_nbins = ac9.number_input(
            "图例刻度数量",
            min_value=3,
            max_value=15,
            value=5,
            step=1,
            help="设置图例颜色条的刻度数量，数值越大刻度越密集"
        )
        cbar_shrink = ac10.slider(
            "图例柱子高度比例",
            min_value=0.1,
            max_value=1.0,
            value=0.65,
            step=0.05,
            help="设置图例颜色条相对于图表高度的比例，1.0表示顶天立地"
        )
        cbar_aspect = ac11.number_input(
            "图例柱子宽度",
            min_value=5,
            max_value=50,
            value=25,
            step=1,
            help="设置图例颜色条的宽度，数值越大柱子越细"
        )
        
        # 图例位置选择
        cbar_position = st.radio(
            "图例位置",
            options=["右侧", "底部"],
            index=0,
            horizontal=True,
            help="选择图例颜色条的摆放位置"
        )
        
        # ---------- 数据透视 ----------
        with st.spinner("📊 正在处理数据..."):
            # 检查必要列是否存在
            if y_axis_col not in df_heatmap.columns:
                st.error(f"❌ Y轴维度列 '{y_axis_col}' 不存在")
                return
            if x_axis_col not in df_heatmap.columns:
                st.error(f"❌ X轴维度列 '{x_axis_col}' 不存在")
                return
            if value_col not in df_heatmap.columns:
                st.error(f"❌ 数值列 '{value_col}' 不存在")
                return
            
            # 创建透视表
            pivot_df = df_heatmap.pivot_table(
                index=y_axis_col,
                columns=x_axis_col,
                values=value_col,
                aggfunc='sum',
                fill_value=0
            )
            
            if pivot_df.empty:
                st.error("❌ 透视表为空，请检查数据")
                return
        
        # ---------- 绘图 ----------
        with st.spinner("🎨 正在生成热力图..."):
            fig_heatmap = plot_matrix_heatmap(
                pivot_df=pivot_df,
                title=chart_title,
                y_label=y_label_input,
                x_label=x_label_input,
                cmap=selected_cmap,
                annot=True,
                fmt=fmt_value,
                show_values=show_values,
                make_square=make_square,
                sort_years_desc=sort_years,
                transpose=transpose,
                cbar_label=cbar_label,
                label_fs=heatmap_label_fs,
                tick_fs=heatmap_tick_fs,
                title_fs=heatmap_title_fs,
                figsize=(fig_width, fig_height),
                cbar_shrink=cbar_shrink,
                cbar_nbins=int(cbar_nbins),
                cbar_aspect=int(cbar_aspect),
                cbar_position=cbar_position,
            )
        
        st.pyplot(fig_heatmap, use_container_width=True)
        st.markdown("---")
        
        # 下载按钮
        _, col_dl_heatmap, _ = st.columns([1, 2, 1])
        with col_dl_heatmap:
            st.download_button(
                label=f"📥 下载热力图 PNG（{export_dpi} DPI）",
                data=fig_to_png_bytes(fig_heatmap, dpi=export_dpi),
                file_name=f"{chart_title}_热力图.png",
                mime="image/png",
                use_container_width=True
            )
        
        plt.close(fig_heatmap)
        st.success("✅ 热力图生成成功！")
        
        # 使用提示
        with st.expander("💡 使用提示"):
            st.markdown("""
            **适用场景：**
            - **季节性热力图**：Y轴选择「年份」，X轴选择「月份」或「周次」
              - 可快速发现历史长河中的高发季节聚集特征
            - **地区-时间热力图**：Y轴选择「地区」，X轴选择「月份」或「周次」
              - 可横向对比不同区域的疫情爆发波次和强度
            
            **转置功能：**
            - 季节性分析：Y轴=年份，X轴=月份 → 看"每年的哪个月高发"
            - 年度对比：转置后 Y轴=月份，X轴=年份 → 看"某个月在历年的变化趋势"
            
            **配色建议：**
            - 黄橙红：经典热力图配色，适合强调高值区域
            - 黄绿蓝：清新风格，适合报告展示
            - 蓝色系：专业学术风格
            """)
    
    except Exception as e:
        friendly_error(e)


# -------------------------------------------------------
# 页面入口
# -------------------------------------------------------
def render(export_dpi: int = DEFAULT_DPI):
    """由 app.py 调用，渲染单疾病流行曲线 Tab 的全部内容"""

    # 样式面板（expander，默认收起）
    chart_params, thumb_params, chart_type = style_panel_ui()

    st.markdown("---")

    tab_upload, tab_paste, tab_batch, tab_trend, tab_dual, tab_timeline, tab_heatmap = st.tabs(
        ["📁 上传文件", "📋 粘贴数据", "📦 批量导出", "📉 多年趋势图", "📊 双Y轴图表", "📊 连续时间轴", "🔥 时空与季节热力图"]
    )

    # --- Tab 1：上传文件 ---
    with tab_upload:
        # 文件已上传时折叠上传区，释放屏幕空间给图表
        has_file = st.session_state.get("single_upload") is not None
        with st.expander("📂 上传数据文件", expanded=not has_file):
            uploaded_file = st.file_uploader(
                "上传 Excel 数据文件（需含 'week' 或 'month' 工作表）",
                type=["xlsx"], key="single_upload"
            )
            if uploaded_file is None:
                st.markdown("""
                **必需工作表：** `week`（周次）、`month`（月度）

                | 列名 | 说明 |
                |------|------|
                | 周次 / 月份 | 时间标识 |
                | 2025年病例数 | 当前年度 |
                | 2024年病例数 | 上一年度 |
                | 2023年病例数 | 用于计算均值 |
                | 2022年病例数 | 用于计算均值 |
                """)

        uploaded_file = st.session_state.get("single_upload")
        if uploaded_file is not None:
            df = None
            try:
                file_bytes = uploaded_file.read()
                df = load_excel(file_bytes, chart_type)
                disease_name = uploaded_file.name.replace(".xlsx", "")
                render_chart(df, disease_name, list(df.columns), "s_",
                             chart_params, thumb_params, chart_type, export_dpi, show_thumb=True)
            except Exception as e:
                friendly_error(e, chart_type=chart_type, df=df)
        else:
            st.info("👆 展开上方面板上传 Excel 文件开始绘图")

    # --- Tab 2：粘贴 CSV ---
    with tab_paste:
        st.markdown("直接从 **Excel 复制粘贴**数据，无需上传文件。支持 Tab 分隔、逗号分隔等多种格式。")
        paste_name = st.text_input("图表标题（疾病名称）", value="手足口病", key="paste_name")
        csv_placeholder = (
            "周次\t2025年病例数\t2024年病例数\t2023年病例数\t2022年病例数\n"
            "1\t125\t467\t11\t293\n"
            "2\t36\t123\t24\t79\n"
            "3\t23\t139\t62\t50"
        )
        st.info("💡 提示：可以直接从 Excel 中选中数据区域（含表头），按 Ctrl+C 复制，然后粘贴到下方文本框")
        csv_text = st.text_area(
            "粘贴数据（支持 Excel 直接复制、CSV 格式等）", 
            value="",
            placeholder=csv_placeholder, 
            height=200, 
            key="csv_input",
            help="支持从 Excel 直接复制粘贴（Tab 分隔）、CSV 格式（逗号分隔）、空格分隔等多种格式"
        )
        if csv_text.strip():
            df_paste = None
            try:
                df_paste = load_csv_text(csv_text.strip())
                render_chart(df_paste, paste_name, list(df_paste.columns), "p_",
                             chart_params, thumb_params, chart_type, export_dpi, show_thumb=False)
            except Exception as e:
                friendly_error(e, chart_type=chart_type, df=df_paste)
        else:
            st.info("👆 在上方文本框中粘贴数据（支持从 Excel 直接复制）")
            with st.expander("📋 查看示例数据格式", expanded=False):
                st.markdown("**方式 1：从 Excel 直接复制粘贴（推荐）**")
                st.markdown("在 Excel 中选中数据区域（含表头），按 Ctrl+C，然后粘贴到上方文本框即可")
                st.markdown("**方式 2：手动输入 CSV 格式**")
                st.code(csv_placeholder, language="text")

    # --- Tab 3：批量导出 ---
    with tab_batch:
        st.markdown("上传多个 Excel 文件，自动生成所有图表并打包下载。")
        st.markdown("每个文件将分别生成**周次**和**月度**两张图（如工作表存在）。")
        batch_files = st.file_uploader(
            "上传多个 Excel 文件", type=["xlsx"],
            accept_multiple_files=True, key="batch_upload"
        )
        if batch_files:
            st.markdown(f"已上传 **{len(batch_files)}** 个文件：" +
                        "、".join(f.name for f in batch_files))
            st.markdown("---")
            try:
                ref_bytes = batch_files[0].read()
                batch_files[0].seek(0)
                ref_df = load_excel(ref_bytes, chart_type)
                ref_cols = list(ref_df.columns)

                with st.expander("🗂️ 批量列名映射 & 图例文字", expanded=True):
                    batch_mapping = col_mapping_ui(ref_cols, chart_type, key_prefix="b_")
                batch_show_ci = batch_mapping.pop("show_ci")

                with st.expander("📊 Y 轴范围设置", expanded=False):
                    y_manual_b, y_min_b, y_max_b = y_axis_ui(key_prefix="b_")

                show_peak_b   = st.checkbox("标注当前年峰值", value=True,  key="b_peak")
                show_trough_b = st.checkbox("标注当前年谷值", value=False, key="b_trough")
                st.markdown("---")

                if not batch_mapping["col_avg_list"]:
                    st.warning("⚠️ 请至少选择一列作为历史均值数据")
                elif st.button("🚀 生成全部图表并打包下载", use_container_width=True):
                    zip_buf = BytesIO()
                    success_count, errors = 0, []
                    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                        progress = st.progress(0, text="正在生成图表...")
                        total = len(batch_files) * 2
                        for i, f in enumerate(batch_files):
                            disease = f.name.replace(".xlsx", "")
                            fbytes = f.read()
                            for ct in ["week", "month"]:
                                step_idx = i * 2 + (0 if ct == "week" else 1)
                                progress.progress(step_idx / total,
                                    text=f"正在处理：{disease} - {'周次' if ct == 'week' else '月度'}")
                                try:
                                    df_b = load_excel(fbytes, ct)
                                    fig_b = draw_epidemic_curve(
                                        df=df_b, disease_name=disease,
                                        show_peak=show_peak_b, show_trough=show_trough_b,
                                        y_manual=y_manual_b, y_min=y_min_b, y_max=y_max_b,
                                        mark_points=None, show_ci=batch_show_ci,
                                        **batch_mapping,
                                        **{**chart_params, "chart_type": ct},
                                    )
                                    zf.writestr(
                                        f"{disease}_{'周次' if ct == 'week' else '月度'}流行曲线.png",
                                        fig_to_png_bytes(fig_b, dpi=export_dpi)
                                    )
                                    plt.close(fig_b)
                                    success_count += 1
                                except KeyError:
                                    errors.append(f"{disease}：缺少 `{ct}` 工作表，已跳过")
                                except Exception as e:
                                    errors.append(f"{disease}（{ct}）：{str(e)}")
                        progress.progress(1.0, text="✅ 全部完成！")
                    zip_buf.seek(0)
                    st.download_button(
                        label=f"📥 下载 ZIP（共 {success_count} 张图表）",
                        data=zip_buf, file_name="流行曲线_批量导出.zip",
                        mime="application/zip", use_container_width=True
                    )
                    if errors:
                        with st.expander(f"⚠️ {len(errors)} 个文件处理时有警告", expanded=True):
                            for err in errors:
                                st.warning(err)
            except Exception as e:
                friendly_error(e, chart_type=chart_type)
        else:
            st.info("👆 上传多个 Excel 文件开始批量处理")

    # --- Tab 4：多年趋势图 ---
    with tab_trend:
        render_trend(chart_params, export_dpi)

    # --- Tab 5：双Y轴图表 ---
    with tab_dual:
        render_dual_axis(chart_params, chart_type, export_dpi)

    # --- Tab 6：连续时间轴 ---
    with tab_timeline:
        st.markdown("展示跨年份的连续时间轴柱状图，适合长时间跨度的趋势分析。")

        with st.expander("📋 数据格式说明（长表 Long Format）", expanded=False):
            st.markdown("""
            **工作表名称：** 任意（上传后可选择）

            **必需三列：**

            | 列名 | 类型 | 说明 |
            |------|------|------|
            | 年份 | 文本 | 如"2022年"、"2023年" |
            | 月份 | 数值 | 1-12 |
            | 发病数 | 数值 | 当月报告病例数 |

            **特点：** X轴为连续的时间刻度（如2022年1月至2025年12月），适合展示长时间跨度的趋势变化。

            **示例数据：**
            """)
            st.dataframe(pd.DataFrame({
                "年份":   ["2022年", "2022年", "2023年", "2023年", "2024年", "2024年"],
                "月份":   [1, 2, 1, 2, 1, 2],
                "发病数": [1174, 874, 1200, 950, 36, 150],
            }), use_container_width=True)

        timeline_file = st.file_uploader("上传长表 Excel 文件", type=["xlsx"], key="ec_timeline_upload")

        if timeline_file is None:
            st.info("👆 上传长表 Excel 文件开始绘制连续时间轴图")
        else:
            df_timeline = None
            try:
                import openpyxl
                timeline_bytes = timeline_file.read()
                wb = openpyxl.load_workbook(BytesIO(timeline_bytes), read_only=True, data_only=True)
                sheet_names = wb.sheetnames
                wb.close()

                timeline_sheet = st.selectbox("选择工作表", sheet_names, key="ec_timeline_sheet")
                df_timeline = pd.read_excel(BytesIO(timeline_bytes), sheet_name=timeline_sheet)

                with st.expander("📋 数据预览（前8行）"):
                    st.dataframe(df_timeline.head(8), use_container_width=True)

                st.markdown("---")

                # ---------- 列名映射 ----------
                timeline_cols = list(df_timeline.columns)
                fc1, fc2, fc3 = st.columns(3)
                year_col = fc1.selectbox(
                    "年份列", timeline_cols,
                    index=next((i for i, c in enumerate(timeline_cols)
                                if "年" in c or "year" in c.lower()), 0),
                    key="ec_timeline_year_col"
                )
                month_col = fc2.selectbox(
                    "月份列", timeline_cols,
                    index=next((i for i, c in enumerate(timeline_cols)
                                if "月" in c or "month" in c.lower()), min(1, len(timeline_cols) - 1)),
                    key="ec_timeline_month_col"
                )
                value_col = fc3.selectbox(
                    "发病数列", timeline_cols,
                    index=next((i for i, c in enumerate(timeline_cols)
                                if "发病" in c or "病例" in c or "数" in c or "count" in c.lower()),
                               min(2, len(timeline_cols) - 1)),
                    key="ec_timeline_value_col"
                )

                st.markdown("---")

                # ---------- 尺寸 & 字号（一行并排）----------
                fl1, fl2, fl3, fl4, fl5 = st.columns(5)
                timeline_fw       = fl1.number_input("宽度(英寸)", min_value=8.0, max_value=30.0, value=16.0, step=1.0, key="ec_timeline_fw")
                timeline_fh       = fl2.number_input("高度(英寸)", min_value=4.0, max_value=15.0, value=6.0,  step=0.5, key="ec_timeline_fh")
                ec_label_fs       = fl3.slider("轴标签字号", 8, 20, 13, key="ec_timeline_label_fs")
                ec_tick_fs        = fl4.slider("刻度字号",   7, 18, 11, key="ec_timeline_tick_fs")
                ec_title_fs       = fl5.slider("标题字号",   8, 20, 14, key="ec_timeline_title_fs")

                # ---------- 柱子样式（一行并排）----------
                fb1, fb2, fb3, fb4, fb5 = st.columns(5)
                bar_width         = fb1.slider("柱子宽度",       0.2, 1.0, 0.8,  step=0.05, key="ec_timeline_bar_width")
                bar_alpha         = fb2.slider("柱子透明度",     0.1, 1.0, 0.85, step=0.05, key="ec_timeline_bar_alpha")
                x_tick_interval   = fb3.slider("X轴刻度间隔(月)", 1, 6, 3, step=1, key="ec_timeline_x_tick_interval")
                spine_width       = fb4.slider("轴线粗细",       0.5, 4.0, 2.0, step=0.5, key="ec_timeline_spine_width")
                show_values       = fb5.checkbox("标注各年峰值", value=False, key="ec_timeline_show_values")

                # ---------- 颜色 & 标题（一行并排）----------
                from config import BAR_COLOR_PRESETS
                fc1, fc2, fc3 = st.columns([1, 1, 2])
                color_preset = fc1.selectbox(
                    "配色预设", options=["自定义"] + list(BAR_COLOR_PRESETS.keys()),
                    index=1, key="ec_timeline_color_preset"
                )
                if color_preset == "自定义":
                    bar_color = fc2.color_picker("自定义颜色", value="#5B9BD5", key="ec_timeline_bar_color")
                else:
                    bar_color = BAR_COLOR_PRESETS[color_preset]
                    fc2.markdown(f"<div style='margin-top:28px;width:100%;height:36px;background:{bar_color};border-radius:4px;border:1px solid #ddd'></div>", unsafe_allow_html=True)
                chart_title = fc3.text_input("图表标题（可选）", value="", key="ec_timeline_title")

                # ---------- 低频选项收进 expander ----------
                event_marks = []  # 在 expander 外初始化，确保作用域正确
                with st.expander("⚙️ 高级选项（Y轴 / 网格 / 背景 / 参考线 / 事件标注）", expanded=False):
                    # Y轴
                    ea1, ea2, ea3 = st.columns(3)
                    y_manual = ea1.checkbox("手动设置Y轴范围", value=False, key="ec_timeline_y_manual")
                    y_min = ea2.number_input("Y轴最小值", value=0.0,    step=10.0,  key="ec_timeline_y_min") if y_manual else 0
                    y_max = ea3.number_input("Y轴最大值", value=1000.0, step=100.0, key="ec_timeline_y_max") if y_manual else None

                    st.divider()

                    # 网格 & 背景（同一行）
                    eb1, eb2, eb3, eb4 = st.columns(4)
                    show_grid  = eb1.checkbox("显示网格线", value=True, key="ec_timeline_show_grid")
                    grid_color = eb2.color_picker("网格线颜色", value="#E0E0E0", key="ec_timeline_grid_color") if show_grid else "#E0E0E0"
                    grid_width = eb3.slider("网格线粗细", 0.5, 3.0, 1.0, step=0.1, key="ec_timeline_grid_width") if show_grid else 1.0
                    bg_options = {"纯白色": "#FFFFFF", "浅灰色": "#F5F5F5"}
                    bg_preset  = eb4.selectbox("背景颜色", list(bg_options.keys()) + ["自定义"], key="ec_timeline_bg_preset")
                    bg_color   = bg_options.get(bg_preset) or st.color_picker("自定义背景", value="#FFFFFF", key="ec_timeline_bg_color")

                    st.divider()

                    # 参考线
                    ec1, ec2, ec3, ec4, ec5 = st.columns(5)
                    add_reference = ec1.checkbox("添加参考线", value=False, key="ec_timeline_add_ref")
                    reference_lines = None
                    if add_reference:
                        ref_value     = ec2.number_input("数值",   value=500.0, step=50.0, key="ec_timeline_ref_value")
                        ref_label     = ec3.text_input("标签",     value="目标值",          key="ec_timeline_ref_label")
                        ref_color     = ec4.color_picker("颜色",   value="#FF0000",         key="ec_timeline_ref_color")
                        ref_linestyle = ec5.selectbox("线型", ["--", "-", ":", "-."],
                                                      format_func=lambda x: {"--":"虚线","-":"实线",":":"点线","-.":"点划线"}[x],
                                                      key="ec_timeline_ref_linestyle")
                        reference_lines = [{"value": ref_value, "color": ref_color,
                                            "label": ref_label, "linestyle": ref_linestyle, "linewidth": 1.5}]

                    st.divider()

                    # 事件标注
                    st.markdown("**📌 事件标注**（在指定月份柱子上方标注文字）")
                    st.caption("格式：每行一条，`年份, 月份, 事件名称`，例：`2024, 7, 登革热暴发`")
                    event_input = st.text_area(
                        "事件列表", value="", height=80,
                        placeholder="2024, 7, 登革热暴发\n2023, 1, 春节返乡",
                        key="ec_timeline_event_marks",
                        label_visibility="collapsed",
                    )
                    # 事件标注字号控制
                    event_fontsize = st.slider(
                        "事件标注字号", 8, 20, 13, step=1,
                        key="ec_timeline_event_fontsize",
                        help="事件标注文字的字号大小"
                    )
                    # 解析事件标注（追加到外部初始化的 event_marks 列表）
                    for line in event_input.strip().splitlines():
                        parts = [p.strip() for p in line.split(",", 2)]
                        if len(parts) == 3:
                            try:
                                event_marks.append({
                                    "year":  int(parts[0]),
                                    "month": int(parts[1]),
                                    "text":  parts[2],
                                })
                            except ValueError:
                                pass

                st.markdown("---")

                # ---------- 绘图 ----------
                with st.spinner("🎨 正在生成连续时间轴图表..."):
                    fig_timeline = draw_continuous_timeline_bar(
                        df=df_timeline,
                        year_col=year_col,
                        month_col=month_col,
                        value_col=value_col,
                        figsize=(timeline_fw, timeline_fh),
                        bar_color=bar_color,
                        bar_alpha=bar_alpha,
                        bar_width=bar_width,
                        label_fs=ec_label_fs,
                        tick_fs=ec_tick_fs,
                        title_fs=ec_title_fs,
                        spine_width=spine_width,
                        title=chart_title,
                        show_values=show_values,
                        y_manual=y_manual,
                        y_min=y_min,
                        y_max=y_max,
                        show_grid=show_grid,
                        grid_color=grid_color,
                        grid_width=grid_width,
                        bg_color=bg_color,
                        reference_lines=reference_lines,
                        x_tick_interval=x_tick_interval,
                        event_marks=event_marks if event_marks else None,
                        event_fontsize=event_fontsize,
                    )

                st.pyplot(fig_timeline, use_container_width=True)
                st.markdown("---")
                _, col_dl_timeline, _ = st.columns([1, 2, 1])
                with col_dl_timeline:
                    st.download_button(
                        label=f"📥 下载连续时间轴图 PNG（{export_dpi} DPI）",
                        data=fig_to_png_bytes(fig_timeline, dpi=export_dpi),
                        file_name=f"连续时间轴_{timeline_file.name.replace('.xlsx', '')}.png",
                        mime="image/png", use_container_width=True
                    )
                plt.close(fig_timeline)
                st.success("✅ 连续时间轴图生成成功！")

            except Exception as e:
                friendly_error(e)

    # --- Tab 7：时空与季节热力图 ---
    with tab_heatmap:
        render_heatmap(chart_params, export_dpi)

