"""
@File: app.py
@Description: 流行病学曲线绘图工具 - Streamlit 应用主入口
@Project_Context: 负责页面配置、侧边栏公共参数、Tab 路由
@Dependencies: streamlit, pages.page_epidemic_curve, pages.page_facet_chart
@Communication: 调用各 page 模块的 render() 函数
@AI_Notes:
  - 侧边栏只保留导出 DPI（对所有图表生效）和配置保存/加载
  - 单疾病流行曲线的所有样式参数已迁移到 page_epidemic_curve.py 内部管理
  - 新增功能模块只需：1) 在 pages/ 下新建文件，2) 在 st.tabs 里加一行调用
  - 运行命令：streamlit run app.py
"""
import streamlit as st
from config import DEFAULT_DPI
from pages.page_epidemic_curve import render as render_epidemic
from pages.page_facet_chart import render as render_facet

# -------------------------------------------------------
# 页面配置
# -------------------------------------------------------
st.set_page_config(page_title="流行曲线绘图工具", page_icon="📊", layout="wide")
st.title("📊 流行病学曲线绘图工具")
st.markdown("适用于 PPT 演示的高质量流行曲线生成")
st.markdown("---")

# -------------------------------------------------------
# 侧边栏（全局公共参数，对所有图表生效）
# -------------------------------------------------------
with st.sidebar:
    st.header("⚙️ 全局设置")
    st.caption("此处参数对所有图表生效")

    st.subheader("🖨️ 导出质量")
    export_dpi = st.slider("导出 DPI", min_value=72, max_value=300,
                           value=DEFAULT_DPI, step=12, key="global_dpi")
    st.caption(f"当前：{export_dpi} DPI — 数值越高图片越清晰，文件也越大")

    st.markdown("---")
    st.caption("💡 各图表的样式参数（字号、颜色、尺寸等）请在对应 Tab 内调节")

# -------------------------------------------------------
# Tab 路由
# -------------------------------------------------------
tab_epidemic, tab_facet = st.tabs(["📈 单疾病流行曲线", "🔲 多疾病分面对比图"])

with tab_epidemic:
    render_epidemic(export_dpi=export_dpi)

with tab_facet:
    render_facet(export_dpi=export_dpi)

st.markdown("---")
st.caption("� 基于 Streamlit + Matplotlib 构建 | 适用于流行病学监测数据可视化")
