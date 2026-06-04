"""驾驶舱页面"""

import streamlit as st
from src.frontend.services.api_client import get, health_check
from src.frontend.components.ui import subtitle, state_error, page_header, metric_card, api_not_ready


def render_dashboard():
    page_header("📊 数据驾驶舱", "城市薪资梯度 · 行业排行 · 经验价值 · 技能需求")

    # ── API 健康检查 ──
    ok, msg = health_check()
    if not ok:
        api_not_ready()
        return

    # ── KPI 卡片 ──
    kpi = get("/dashboard/kpi", ttl=60)
    if kpi:
        cols = st.columns(4)
        metrics = [
            ("📋 职位总量", kpi.get("total_jobs", 0), "条", "收录的有效招聘数据"),
            ("🏙️ 覆盖城市", kpi.get("city_count", 0), "个", "主要一二线城市"),
            ("🏢 雇主数量", kpi.get("company_count", 0), "家", "涵盖不同规模企业"),
            ("💰 平均月薪", kpi.get("avg_salary", 0), "K", "月薪均值的市场参考"),
        ]
        for col, (label, value, unit, desc) in zip(cols, metrics):
            with col:
                metric_card(label, value, unit, desc)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── 城市热力图 + 行业排行 ──
    from src.frontend.components.charts import city_heatmap, bar_chart, scatter_curve, skill_wordcloud

    col1, col2 = st.columns([3, 2])
    with col1:
        subtitle("各目标城市薪资中位数横向对比，颜色越深薪资越高")
        city_data = get("/dashboard/city-heatmap", ttl=120)
        if city_data:
            fig = city_heatmap(city_data)
            st.plotly_chart(fig, width='stretch')
        else:
            state_error("/dashboard/city-heatmap")
    with col2:
        subtitle("不同行业薪资中位数排名，揭示高薪行业分布")
        ind_data = get("/dashboard/industry-top", params={"limit": 8}, ttl=120)
        if ind_data:
            fig = bar_chart(ind_data, x_field="industry", y_field="median_salary",
                            title="行业薪资 TOP 8", y_label="月薪中位数 (K)")
            st.plotly_chart(fig, width='stretch')
        else:
            state_error("/dashboard/industry-top")
    # ── 经验薪资曲线 + 技能词云 ──
    col1, col2 = st.columns([3, 2])
    with col1:
        subtitle("工作经验年限与月薪中位数的对应关系，了解你的薪资增长曲线")
        exp_data = get("/dashboard/experience-salary", ttl=120)
        if exp_data:
            fig = scatter_curve(exp_data, x_field="experience_years", y_field="median_salary",
                                title="经验-薪资曲线", fitted_field="mean_salary")
            st.plotly_chart(fig, width='stretch')
        else:
            state_error("/dashboard/experience-salary")
    with col2:
        subtitle("招聘市场中出现频率最高的技能关键词")
        wc_data = get("/dashboard/skill-wordcloud", params={"limit": 50}, ttl=120)
        if wc_data:
            fig = skill_wordcloud(wc_data)
            st.plotly_chart(fig, width='stretch')
        else:
            state_error("/dashboard/skill-wordcloud")
