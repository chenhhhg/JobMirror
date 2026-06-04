"""可复用 UI 组件

跨页面通用的 UI 元素：标题、说明、空态、错误态、摘要标签。
"""

import streamlit as st


def subtitle(text: str):
    """图表下方的说明文字"""
    st.markdown(
        f'<p style="color:#64748B;font-size:0.8rem;margin-top:-0.3rem;margin-bottom:0.8rem;">{text}</p>',
        unsafe_allow_html=True,
    )


def summary_badges(items: list[str]):
    """页面顶部关键结论摘要条（≤ 3 条）"""
    if not items:
        return
    badges_html = "".join(
        f'<span style="background:#EEF2FF;color:#4338CA;padding:0.25rem 0.7rem;'
        f'border-radius:6px;font-size:0.8rem;margin-right:0.5rem;'
        f'font-weight:500;">{item}</span>'
        for item in items[:3]
    )
    st.markdown(
        f'<div style="margin-bottom:1rem;display:flex;flex-wrap:wrap;gap:0.3rem;">{badges_html}</div>',
        unsafe_allow_html=True,
    )


def state_empty(message: str = "暂无数据"):
    """空数据提示"""
    st.info(f"💡 {message}")


def state_error(endpoint: str):
    """单个模块加载失败提示"""
    st.markdown(
        f'<div style="background:#FFF5F5;border:1px solid #FED7D7;border-radius:8px;'
        f'padding:1rem;text-align:center;color:#C53030;font-size:0.9rem;">'
        f'⚠️ 数据加载失败<br>'
        f'<span style="font-size:0.8rem;color:#9B2C2C;">{endpoint}</span></div>',
        unsafe_allow_html=True,
    )


def page_header(title: str, description: str):
    """统一的页面标题区域"""
    st.markdown(f"<h1 style='margin-bottom: 0.3rem;'>{title}</h1>", unsafe_allow_html=True)
    st.markdown(
        f"<p style='color: #94A3B8; font-size: 0.9rem; margin-bottom: 1.2rem;'>{description}</p>",
        unsafe_allow_html=True,
    )


def api_not_ready():
    """后端未就绪时的占位页面"""
    st.warning("⚠️ 后端服务未连接")
    st.info("💡 请运行 `python scripts/start_all.py` 或 `python scripts/run_api.py` 启动后端")
    st.markdown(
        '<div style="text-align:center;padding:3rem 1rem;color:#8D99AE;">'
        '<div style="font-size:3rem;margin-bottom:1rem;">🔌</div>'
        '<div style="font-size:1.1rem;font-weight:500;">等待后端服务连接...</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def metric_card(label: str, value, unit: str = "", description: str = ""):
    """统一的指标卡片 HTML"""
    formatted = f"{value:,.0f}" if isinstance(value, (int, float)) and 1000 <= abs(value) <= 999999 else str(
        value)
    desc_html = f'<div style="font-size:0.7rem;color:#94A3B8;margin-top:0.15rem;">{description}</div>' if description else ""
    st.markdown(
        f'<div class="metric-card">'
        f'<div class="label">{label}</div>'
        f'<div class="value">{formatted}<span style="font-size:0.9rem;color:#64748B;"> {unit}</span></div>'
        f'{desc_html}'
        f'</div>',
        unsafe_allow_html=True,
    )
