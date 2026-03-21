"""
@File: utils.py
@Description: 绘图工具函数集合
@Project_Context: Streamlit 应用的工具模块
@Dependencies: numpy, math
@Communication: 被 chart_engine.py 调用
@AI_Notes: 纯函数设计，无副作用
"""
import numpy as np
import math


def auto_y_axis(*series, target_ticks=5, force_integer=True):
    """
    自动计算Y轴上限和刻度（避免刻度过密或过疏）
    
    参数：
        series: 任意多个数据序列
        target_ticks: 目标刻度数量（默认5）
        force_integer: 是否强制使用整数刻度（默认True，适用于病例数等离散数据）
    
    返回：
        ymax: Y轴上限
        yticks: 刻度数组
    
    说明：
        - 遵循期刊级绘图规范，Y轴上限为数据最大值的 1.15 倍（15% 留白）
        - 防止数据峰值触碰图表顶部边界或与图例重叠
    """
    # 1. 获取全局最大值并上浮15%留白（期刊级规范）
    max_val = max([np.nanmax(s) for s in series]) * 1.15
    
    # 2. 计算数量级（如 max_val=350 → magnitude=100）
    magnitude = 10 ** math.floor(math.log10(max_val))
    
    # 3. 基础步长为数量级的一半
    step = magnitude / 2
    
    # 4. 强制整数刻度（病例数等离散数据）
    if force_integer and step < 1:
        step = 1  # 最小步长为1
    elif force_integer and step != int(step):
        # 如果步长是小数，向上取整到合适的整数
        if step < 5:
            step = math.ceil(step)
        else:
            step = math.ceil(step / 5) * 5  # 向上取整到5的倍数
    
    # 5. 向上取整到步长的倍数
    ymax = math.ceil(max_val / step) * step
    
    # 6. 若刻度太多则调整步长
    if ymax / step > target_ticks + 1:
        if force_integer:
            step = magnitude if magnitude >= 1 else 1
        else:
            step = magnitude
        ymax = math.ceil(max_val / step) * step
    
    # 7. 确保刻度为整数（如果需要）
    if force_integer:
        step = int(step)
        ymax = int(ymax)
        yticks = np.arange(0, ymax + step, step, dtype=int)
    else:
        yticks = np.arange(0, ymax + step, step)
    
    return ymax, yticks


def smart_format_value(value):
    """
    智能格式化数值：整数显示为整数，小数保留合适位数
    
    参数：
        value: 数值
    
    返回：
        格式化后的字符串
    """
    if value == int(value):
        # 如果是整数，直接显示整数
        return str(int(value))
    elif abs(value) >= 10:
        # 大于等于10的小数，保留1位小数
        return f"{value:.1f}"
    elif abs(value) >= 1:
        # 1-10之间的小数，保留2位小数
        return f"{value:.2f}"
    else:
        # 小于1的小数，保留3位小数
        return f"{value:.3f}"


def annotate_peak(ax, x_series, y_series, color="#f23b3b", fontsize=18):
    """
    在峰值处标注数值
    
    参数：
        ax: matplotlib 坐标轴对象
        x_series: X轴数据（周次或月份）
        y_series: Y轴数据（病例数）
        color: 标注颜色
        fontsize: 字号
    """
    # 找到最大值的索引
    idx = y_series.idxmax()
    
    # 提取峰值坐标
    px = x_series.iloc[idx] if hasattr(x_series, 'iloc') else x_series[idx]
    py = y_series.iloc[idx]
    
    # 绘制峰值标记点
    ax.plot(px, py, "o", color=color, markersize=10, zorder=5)
    
    # 添加数值标注（在点上方14pt处）
    ax.annotate(
        smart_format_value(py),
        xy=(px, py),
        xytext=(0, 14),
        textcoords="offset points",
        ha="center", 
        va="bottom",
        fontsize=fontsize,
        color=color,
        fontweight="bold"
    )


def validate_facet_bar_data(df, year_col, month_col, value_col):
    """
    验证分面柱状图数据完整性
    
    参数：
        df: 数据框
        year_col: 年份列名
        month_col: 月份列名
        value_col: 数值列名
    
    返回：
        dict: {
            'is_valid': bool,
            'warnings': list of str,
            'missing_data': list of dict,
            'years': list,
        }
    """
    result = {
        'is_valid': True,
        'warnings': [],
        'missing_data': [],
        'years': [],
    }
    
    # 检查列是否存在
    for col in [year_col, month_col, value_col]:
        if col not in df.columns:
            result['is_valid'] = False
            result['warnings'].append(f"缺少必需列：{col}")
            return result
    
    # 获取所有年份
    years = sorted(df[year_col].dropna().unique().tolist())
    result['years'] = years
    
    if len(years) == 0:
        result['is_valid'] = False
        result['warnings'].append("数据中没有有效的年份")
        return result
    
    # 检查每个年份的月份完整性
    expected_months = set(range(1, 13))
    
    for year in years:
        year_data = df[df[year_col] == year]
        actual_months = set(year_data[month_col].dropna().astype(int).tolist())
        missing_months = expected_months - actual_months
        
        if missing_months:
            result['warnings'].append(
                f"{year} 缺少月份数据：{sorted(missing_months)}"
            )
            result['missing_data'].append({
                'year': year,
                'missing_months': sorted(missing_months)
            })
        
        # 检查是否有重复月份
        if len(actual_months) < len(year_data):
            result['warnings'].append(f"{year} 存在重复的月份数据")
        
        # 检查数值列是否有空值
        null_count = year_data[value_col].isnull().sum()
        if null_count > 0:
            result['warnings'].append(f"{year} 有 {null_count} 个月份的数值为空")
    
    return result


def should_show_label(value, y_max, threshold_ratio=0.05):
    """
    判断是否应该显示数值标签（智能化）
    
    参数：
        value: 当前数值
        y_max: Y轴最大值
        threshold_ratio: 阈值比例（低于此比例不显示）
    
    返回：
        bool: 是否显示标签
    """
    if value <= 0:
        return False
    if y_max <= 0:
        return True
    return (value / y_max) >= threshold_ratio
