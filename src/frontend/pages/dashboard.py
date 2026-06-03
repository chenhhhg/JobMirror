"""驾驶舱页面"""

import streamlit as st
import requests
import pandas as pd

API = "http://localhost:8000"


@st.cache_data(ttl=300)
def fetch(endpoint: str) -> list:
    try:
        r = requests.get(f"{API}{endpoint}", timeout=10)
        if r.status_code == 200:
            data = r.json()
            return data if isinstance(data, list) else [data]
    except Exception:
        pass
    return []


@st.cache_data(ttl=300)
def fetch_kpi() -> dict:
    try:
        r = requests.get(f"{API}/dashboard/kpi", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def render_dashboard():
    st.markdown("<h1 style='margin-bottom: 0.5rem;'>📊 数据驾驶舱</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color: #8D99AE; margin-bottom: 1.5rem;'>城市薪资梯度 · 行业排行 · 经验价值 · 技能需求</p>",
                unsafe_allow_html=True)

    # ── KPI 卡片 ──
    kpi = fetch_kpi()

    cols = st.columns(4)
    metrics = [
        ("📋 职位总量", kpi.get("total_jobs", 0), "条"),
        ("🏙️ 覆盖城市", kpi.get("city_count", 0), "个"),
        ("🏢 雇主数量", kpi.get("company_count", 0), "家"),
        ("💰 平均月薪", kpi.get("avg_salary", 0), "K"),
    ]
    for col, (label, value, unit) in zip(cols, metrics):
        with col:
            formatted = f"{value:,.0f}" if isinstance(value, (int, float)) and value >= 1000 else str(value)
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="label">{label}</div>'
                f'<div class="value">{formatted}<span style="font-size:0.9rem;color:#8D99AE;"> {unit}</span></div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<br>", unsafe_allow_html=True)

    # ── 城市热力图 + 行业排行 ──
    from src.frontend.components.charts import city_heatmap, bar_chart, scatter_curve, skill_wordcloud

    col1, col2 = st.columns([3, 2])
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        city_data = fetch("/dashboard/city-heatmap")
        fig = city_heatmap(city_data)
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        ind_data = fetch("/dashboard/industry-top?limit=8")
        fig = bar_chart(ind_data, x_field="industry", y_field="median_salary",
                        title="行业薪资 TOP 8", y_label="月薪中位数 (K)")
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)

    # ── 经验薪资曲线 + 技能词云 ──
    col1, col2 = st.columns([3, 2])
    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        exp_data = fetch("/dashboard/experience-salary")
        fig = scatter_curve(exp_data, x_field="experience_years", y_field="median_salary",
                            title="经验-薪资曲线", fitted_field="mean_salary")
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        wc_data = fetch("/dashboard/skill-wordcloud?limit=50")
        fig = skill_wordcloud(wc_data)
        st.plotly_chart(fig, width='stretch')
        st.markdown('</div>', unsafe_allow_html=True)
