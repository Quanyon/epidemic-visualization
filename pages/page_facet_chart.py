"""
@File: page_facet_chart.py
@Description: 通用分面图页面模块
@Project_Context: Streamlit 应用的通用分面图 Tab，被 app.py 调用
@Dependencies: streamlit, pandas, matplotlib, chart_engine, config
@Communication: 由 app.py 调用 render()，不依赖任何外部状态
@AI_Notes:
  - 所有 widget key 以 "f_" 开头，避免与其他页面冲突
  - 基于 Grammar of Graphics 原理的通用分面图引擎
  - 支持任意数据集的 X/Y/分面维度可视化
"""
import traceback
import matplotlib.pyplot as plt
import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO

from chart_engine import plot_universal_facet_chart
from config import DEFAULT_DPI


def fig_to_png_bytes(fig, dpi=DEFAULT_DPI):
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor='white')
    buf.seek(0)
    return buf.read()


def friendly_error(e):
    msg = str(e)
    st.error(f"❌ 发生错误：{msg}")
    with st.expander("查看详细错误信息"):
        st.code(traceback.format_exc(), language="text")


def render(export_dpi: int = DEFAULT_DPI):
    """由 app.py 调用，渲染通用分面图 Tab 的全部内容"""

    st.markdown("上传**长表格式**的 Excel 数据，生成通用分面图。")

    with st.expander("📋 数据格式说明（长表 Long Format）", expanded=False):
        st.markdown("""
        **工作表名称：** 任意（上传后可选择）

        **数据要求：**
        - 至少包含 3 列数据
        - X 轴列：可以是任意类型（数值、文本、日期）
        - Y 轴列：必须是数值类型
        - 分面列：分类变量（文本或数值）

        **示例数据（时序数据）：**
        """)
        st.dataframe(pd.DataFrame({
            "周次":   [1, 2, 3, 1, 2, 3],
            "病例数": [120, 150, 180, 90, 110, 130],
            "地区":   ["北方", "北方", "北方", "南方", "南方", "南方"],
        }), use_container_width=True)
        
        st.markdown("**示例数据（分类数据）：**")
        st.dataframe(pd.DataFrame({
            "年龄段":   ["0-18", "19-35", "36-50", "0-18", "19-35", "36-50"],
            "发病率":   [2.5, 4.8, 3.2, 2.1, 4.5, 3.0],
            "性别":     ["男", "男", "男", "女", "女", "女"],
        }), use_container_width=True)

    facet_file = st.file_uploader("上传长表 Excel 文件", type=["xlsx"], key="facet_upload")

    if facet_file is None:
        st.info("👆 上传长表 Excel 文件开始绘制通用分面图")
        return

    df_facet = None
    try:
        import openpyxl
        facet_bytes = facet_file.read()
        wb = openpyxl.load_workbook(BytesIO(facet_bytes), read_only=True, data_only=True)
        sheet_names = wb.sheetnames
        wb.close()

        facet_sheet = st.selectbox("选择工作表", sheet_names, key="facet_sheet")
        df_facet = pd.read_excel(BytesIO(facet_bytes), sheet_name=facet_sheet)

        with st.expander("📋 数据预览（前8行）"):
            st.dataframe(df_facet.head(8), use_container_width=True)

        st.markdown("---")
        
        # ========== 通用分面图配置 ==========
        st.subheader("🎯 数据列选择")
        
        # ---------- 数据列选择 ----------
        facet_cols = list(df_facet.columns)
        uc1, uc2, uc3 = st.columns(3)
        
        x_col = uc1.selectbox(
            "X 轴变量",
            facet_cols,
            key="f_x_col",
            help="选择作为 X 轴的列（可以是任意类型）"
        )
        
        y_col = uc2.selectbox(
            "Y 轴变量",
            facet_cols,
            index=min(1, len(facet_cols) - 1),
            key="f_y_col",
            help="选择作为 Y 轴的列（必须是数值类型）"
        )
        
        facet_col = uc3.selectbox(
            "分面变量",
            facet_cols,
            index=min(2, len(facet_cols) - 1),
            key="f_facet_col",
            help="选择用于分面的列（分类变量）"
        )
        
        # 防抖机制：检测列选择变化，延迟 5 秒后继续
        current_selection = (x_col, y_col, facet_col)
        
        if "f_last_confirmed_selection" not in st.session_state:
            st.session_state.f_last_confirmed_selection = current_selection
        
        if current_selection != st.session_state.f_last_confirmed_selection:
            st.warning("⏳ 检测到列选择变化，等待 5 秒后自动更新图表...")
            st.caption("💡 提示：您可以继续调整其他参数，5 秒后将使用最新配置绘图")
            
            # 显示倒计时
            import time
            placeholder = st.empty()
            for remaining in range(5, 0, -1):
                placeholder.info(f"⏱️ {remaining} 秒后更新...")
                time.sleep(1)
            placeholder.empty()
            
            # 确认选择
            st.session_state.f_last_confirmed_selection = current_selection
            st.rerun()
        
        # ---------- 数据验证 ----------
        if x_col == y_col or x_col == facet_col or y_col == facet_col:
            st.error("❌ X轴、Y轴和分面变量必须选择不同的列")
            st.stop()
        
        if not pd.api.types.is_numeric_dtype(df_facet[y_col]):
            st.error(f"❌ Y轴变量 '{y_col}' 必须为数值类型")
            numeric_cols = df_facet.select_dtypes(include=[np.number]).columns.tolist()
            if numeric_cols:
                st.info(f"💡 可用的数值列: {', '.join(numeric_cols)}")
            st.stop()
        
        st.markdown("---")
        
        # ---------- 分面筛选与排序 ----------
        st.subheader("🔀 分面筛选与排序")
        
        all_facets = sorted(df_facet[facet_col].dropna().unique().tolist())
        selected_facets = st.multiselect(
            "选择要展示的分面（留空 = 全部）",
            options=all_facets,
            default=[],
            key="f_selected_facets",
            help="可以筛选只显示部分分面"
        )
        facets_pool = selected_facets if selected_facets else all_facets
        
        if len(facets_pool) > 1:
            st.markdown("**📌 调整分面显示顺序**")
            st.caption("💡 提示：使用上下箭头按钮调整顺序，或直接编辑表格")
            
            # 初始化排序状态
            if "f_facet_order_list" not in st.session_state or set(st.session_state.f_facet_order_list) != set(facets_pool):
                st.session_state.f_facet_order_list = list(facets_pool)
            
            # 创建可排序的列表界面
            order_list = st.session_state.f_facet_order_list
            
            # 使用列布局创建上下移动按钮
            for i, facet in enumerate(order_list):
                col1, col2, col3, col4 = st.columns([0.5, 0.5, 3, 0.5])
                
                # 上移按钮
                if i > 0:
                    if col1.button("⬆️", key=f"up_{i}", help="上移"):
                        order_list[i], order_list[i-1] = order_list[i-1], order_list[i]
                        st.session_state.f_facet_order_list = order_list
                        st.rerun()
                
                # 下移按钮
                if i < len(order_list) - 1:
                    if col2.button("⬇️", key=f"down_{i}", help="下移"):
                        order_list[i], order_list[i+1] = order_list[i+1], order_list[i]
                        st.session_state.f_facet_order_list = order_list
                        st.rerun()
                
                # 显示分面名称
                col3.markdown(f"**{i+1}.** {facet}")
                
                # 删除按钮（可选）
                if col4.button("❌", key=f"del_{i}", help="移除此分面"):
                    order_list.pop(i)
                    st.session_state.f_facet_order_list = order_list
                    st.rerun()
            
            facets_to_plot = st.session_state.f_facet_order_list
        else:
            facets_to_plot = facets_pool
        
        st.markdown("---")
        
        # ---------- 轴标签设置 ----------
        st.subheader("📝 轴标签设置")
        with st.expander("✏️ 自定义轴标签", expanded=False):
            al1, al2 = st.columns(2)
            custom_x_label = al1.text_input(
                "X 轴标签",
                value="",
                placeholder=f"留空使用列名: {x_col}",
                key="f_x_label",
                help="自定义 X 轴标签文字，留空则使用列名"
            )
            custom_y_label = al2.text_input(
                "Y 轴标签",
                value="",
                placeholder=f"留空使用列名: {y_col}",
                key="f_y_label",
                help="自定义 Y 轴标签文字，留空则使用列名"
            )
            
            # 转换空字符串为 None
            x_label_param = custom_x_label if custom_x_label.strip() else None
            y_label_param = custom_y_label if custom_y_label.strip() else None
        
        st.markdown("---")
        
        # ---------- 图表类型选择 ----------
        st.subheader("📈 图表类型")
        geom_type_map = {
            "折线图": "line",
            "柱状图": "bar",
            "散点图": "scatter"
        }
        geom_display = st.radio(
            "选择图表类型",
            options=list(geom_type_map.keys()),
            horizontal=True,
            key="f_geom_type",
            help="选择用于展示数据的图表类型"
        )
        geom_type = geom_type_map[geom_display]
        
        st.markdown("---")
        
        # ---------- Y 轴设置 ----------
        st.subheader("📏 Y 轴设置")
        sharey = st.checkbox(
            "共享 Y 轴",
            value=True,
            key="f_sharey",
            help="勾选：所有分面使用相同的 Y 轴刻度（便于对比绝对值）\n取消勾选：各分面独立计算 Y 轴刻度（便于观察各自趋势）"
        )
        
        st.markdown("---")
        
        # ---------- 布局与样式 ----------
        st.subheader("📐 布局与样式")
        
        # 布局方式
        with st.expander("📐 布局方式", expanded=True):
            layout_mode = st.radio(
                "布局模式",
                options=["auto", "manual"],
                format_func=lambda x: {"auto": "自动布局", "manual": "手动指定"}[x],
                horizontal=True,
                key="f_layout_mode",
                help="自动布局：根据分面数量智能计算行列数\n手动指定：自己设定每行显示几个子图"
            )
            
            if layout_mode == "manual":
                ncols = st.number_input(
                    "每行子图数",
                    min_value=1,
                    max_value=6,
                    value=2,
                    step=1,
                    key="f_ncols",
                    help="指定每行显示几个子图"
                )
            else:
                ncols = None  # 自动计算
        
        # 图表尺寸
        with st.expander("📏 图表尺寸"):
            ul1, ul2 = st.columns(2)
            fig_width_per_col = ul1.number_input(
                "每列宽度（英寸）",
                min_value=3.0,
                max_value=12.0,
                value=5.0,
                step=0.5,
                key="f_width_per_col"
            )
            fig_height_per_row = ul2.number_input(
                "每行高度（英寸）",
                min_value=2.0,
                max_value=10.0,
                value=4.0,
                step=0.5,
                key="f_height_per_row"
            )
        
        # 子图间距
        with st.expander("📏 子图间距"):
            sp1, sp2 = st.columns(2)
            hspace = sp1.slider(
                "行间距",
                0.1, 1.0, 0.4, step=0.05,
                key="f_hspace",
                help="子图之间的垂直间距（相对于子图高度）"
            )
            wspace = sp2.slider(
                "列间距",
                0.1, 1.0, 0.3, step=0.05,
                key="f_wspace",
                help="子图之间的水平间距（相对于子图宽度）"
            )
        
        # 字号设置
        with st.expander("🔤 字号设置"):
            fs1, fs2, fs3 = st.columns(3)
            label_fs = fs1.slider("轴标签字号", 8, 20, 12, key="f_label_fs")
            tick_fs = fs2.slider("刻度字号", 7, 18, 11, key="f_tick_fs")
            title_fs = fs3.slider("分面标题字号", 8, 20, 13, key="f_title_fs")
        
        # 配色模式选择
        with st.expander("🎨 配色方案", expanded=True):
            st.markdown("**配色模式**")
            color_mode = st.radio(
                "选择配色方式",
                options=["auto", "single"],
                format_func=lambda x: {
                    "auto": "🌈 自动配色（多分面时每个分面不同颜色）",
                    "single": "🎯 统一配色（所有分面使用相同颜色）"
                }[x],
                key="f_color_mode",
                help="自动配色：当有多个分面时，每个分面使用不同颜色（从调色板自动分配）\n统一配色：所有分面使用您指定的单一颜色"
            )
            use_facet_colors = (color_mode == "auto")
            
            if not use_facet_colors:
                st.info("💡 提示：统一配色模式下，请在下方的样式设置中选择您想要的颜色")
        
        # 线条/标记样式（根据图表类型显示）
        line_width, line_color = 1.4, "#2E86AB"
        show_markers, line_marker_size = True, 6
        bar_width, bar_alpha, bar_color = 0.6, 1.0, "#A23B72"
        marker_size, marker_alpha, marker_color = 50, 0.7, "#F18F01"
        
        if geom_type == 'line':
            with st.expander("📊 折线样式"):
                ls1, ls2 = st.columns(2)
                line_width = ls1.slider("折线宽度", 0.5, 5.0, 1.4, step=0.1, key="f_line_width")
                if not use_facet_colors:
                    line_color = ls2.color_picker("折线颜色", value="#2E86AB", key="f_line_color")
                else:
                    ls2.markdown("**折线颜色**")
                    ls2.caption("🌈 自动配色模式（从调色板分配）")
                
                # 数据点标记设置
                st.markdown("**数据点标记**")
                mk1, mk2 = st.columns(2)
                show_markers = mk1.checkbox("显示数据点", value=True, key="f_show_markers",
                                           help="在折线上显示圆点标记")
                if show_markers:
                    line_marker_size = mk2.slider("标记大小", 2, 12, 6, step=1, key="f_line_marker_size")
        elif geom_type == 'bar':
            with st.expander("📊 柱状图样式"):
                bs1, bs2, bs3 = st.columns(3)
                bar_width = bs1.slider("柱子宽度", 0.2, 1.0, 0.6, step=0.05, key="f_bar_width")
                bar_alpha = bs2.slider("柱子透明度", 0.1, 1.0, 1.0, step=0.05, key="f_bar_alpha")
                if not use_facet_colors:
                    bar_color = bs3.color_picker("柱子颜色", value="#A23B72", key="f_bar_color")
                else:
                    bs3.markdown("**柱子颜色**")
                    bs3.caption("🌈 自动配色模式（从调色板分配）")
        else:  # scatter
            with st.expander("📊 散点图样式"):
                ss1, ss2, ss3 = st.columns(3)
                marker_size = ss1.slider("标记大小", 10, 200, 50, step=10, key="f_marker_size")
                marker_alpha = ss2.slider("标记透明度", 0.1, 1.0, 0.7, step=0.05, key="f_marker_alpha")
                if not use_facet_colors:
                    marker_color = ss3.color_picker("标记颜色", value="#F18F01", key="f_marker_color")
                else:
                    ss3.markdown("**标记颜色**")
                    ss3.caption("🌈 自动配色模式（从调色板分配）")
        
        # 网格与背景
        with st.expander("🎨 网格与背景"):
            show_grid = st.checkbox("显示网格线", value=True, key="f_show_grid")
            if show_grid:
                gc1, gc2 = st.columns(2)
                grid_color = gc1.color_picker("网格线颜色", value="#FFFFFF", key="f_grid_color")
                grid_width = gc2.slider("网格线粗细", 0.5, 3.0, 1.2, step=0.1, key="f_grid_width")
            else:
                grid_color, grid_width = "#FFFFFF", 1.2
            
            bg_preset = st.radio(
                "背景颜色",
                options=["ggplot灰色", "纯白色", "自定义"],
                horizontal=True,
                key="f_bg_preset"
            )
            if bg_preset == "ggplot灰色":
                bg_color = "#F5F5F5"
            elif bg_preset == "纯白色":
                bg_color = "#FFFFFF"
            else:
                bg_color = st.color_picker("自定义背景颜色", value="#F5F5F5", key="f_bg_color")
        
        # 坐标轴样式
        with st.expander("📐 坐标轴样式"):
            spine_width = st.slider("轴线粗细", 0.5, 3.0, 1.5, step=0.1, key="f_spine_width")
        
        st.markdown("---")
        
        # ---------- 绘图 ----------
        with st.spinner("🎨 正在生成通用分面图..."):
            try:
                fig_facet = plot_universal_facet_chart(
                    df=df_facet,
                    x_col=x_col,
                    y_col=y_col,
                    facet_col=facet_col,
                    facet_order=facets_to_plot,  # 传递排序后的分面列表
                    geom_type=geom_type,
                    sharey=sharey,
                    ncols=ncols,  # 手动布局
                    fig_width_per_col=fig_width_per_col,
                    fig_height_per_row=fig_height_per_row,
                    hspace=hspace,  # 行间距
                    wspace=wspace,  # 列间距
                    # 样式参数
                    label_fs=label_fs,
                    tick_fs=tick_fs,
                    title_fs=title_fs,
                    spine_width=spine_width,
                    show_grid=show_grid,
                    grid_color=grid_color,
                    grid_width=grid_width,
                    bg_color=bg_color,
                    # 几何样式参数
                    line_width=line_width,
                    line_color=line_color,
                    show_markers=show_markers,
                    line_marker_size=line_marker_size,
                    bar_width=bar_width,
                    bar_alpha=bar_alpha,
                    bar_color=bar_color,
                    marker_size=marker_size,
                    marker_alpha=marker_alpha,
                    marker_color=marker_color,
                    # 配色模式
                    use_facet_colors=use_facet_colors,
                    # 轴标签
                    x_label=x_label_param,
                    y_label=y_label_param,
                )
            except Exception as e:
                st.error(f"❌ 绘图失败: {str(e)}")
                with st.expander("查看详细错误信息"):
                    st.code(traceback.format_exc(), language="text")
                st.stop()

        st.pyplot(fig_facet, use_container_width=True)
        st.markdown("---")
        
        _, col_dl_f, _ = st.columns([1, 2, 1])
        with col_dl_f:
            st.download_button(
                label=f"📥 下载分面图 PNG（{export_dpi} DPI）",
                data=fig_to_png_bytes(fig_facet, dpi=export_dpi),
                file_name=f"通用分面图_{geom_display}.png",
                mime="image/png",
                use_container_width=True
            )
        plt.close(fig_facet)
        st.success("✅ 分面图生成成功！")

    except Exception as e:
        friendly_error(e)
