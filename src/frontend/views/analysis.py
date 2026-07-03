"""多维分析页面 — 可插拔分析模块中心"""

import streamlit as st
import pandas as pd
from datetime import datetime
from src.frontend.services.api_client import get, health_check
from src.frontend.components.ui import page_header, api_not_ready, subtitle, state_error
from src.frontend.services import state


# ── 模块名 → 图表组件映射 ─────────────────
def _render_module(module_name: str, result: dict, total: int):
    """根据模块名渲染对应图表"""
    from src.frontend.components.charts import bar_chart, scatter_curve

    if module_name == "city_salary":
        data = result.get("city_rankings", [])
        if data:
            subtitle(f"各城市薪资中位数排名（共 {total} 条记录）")
            from src.frontend.components.charts import city_heatmap
            fig = city_heatmap(data)
            st.plotly_chart(fig, width='stretch')

    elif module_name == "experience_value":
        curve = result.get("experience_curve", [])
        if curve:
            subtitle("经验年限与薪资关系曲线")
            fig = scatter_curve(curve, x_field="experience_years",
                                y_field="median_salary", fitted_field="mean_salary",
                                title="经验-薪资曲线")
            st.plotly_chart(fig, width='stretch')
        edu = result.get("education_marginal", [])
        if edu:
            subtitle("各学历相对于基准的薪资溢价")
            fig = bar_chart(edu, x_field="education_label", y_field="marginal_effect",
                            title="学历边际溢价", y_label="溢价 (K)")
            st.plotly_chart(fig, width='stretch')

    elif module_name == "industry_premium":
        ind = result.get("by_industry", [])
        if ind:
            subtitle("不同行业薪资中位数对比")
            fig = bar_chart(ind, x_field="group", y_field="median_salary",
                            title="行业薪资排行", y_label="月薪中位数 (K)")
            st.plotly_chart(fig, width='stretch')
        size = result.get("by_company_size", [])
        if size:
            subtitle("公司规模与薪资关系")
            fig = bar_chart(size, x_field="group", y_field="median_salary",
                            title="公司规模-薪资分布", y_label="月薪中位数 (K)",
                            color="#06D6A0")
            st.plotly_chart(fig, width='stretch')

    elif module_name == "competition":
        data = result.get("city_job_competition", [])
        if data:
            subtitle("不同城市岗位的竞争激烈程度（R 值越高竞争越激烈）")
            cities = []
            for item in data:
                if len(cities) >= 10:
                    break
                if item['city'] == '未知' or item['city'] in cities:
                    continue
                cities.append(item['city'])
                r_display = f"{item['R']:.2f}" if item['R'] is not None else "N/A"
                st.markdown(
                    f"- **{item['city']}** | {item['title']} | "
                    f"竞争度: {item['supply_level']} | R={r_display}")
            with st.expander("查看完整竞争度排行"):
                df = pd.DataFrame(data)
                st.dataframe(df, use_container_width=True, hide_index=True)

    elif module_name == "skill_network":
        nodes = result.get("nodes", [])
        edges = result.get("edges", [])
        premiums = result.get("premiums", [])
        if nodes and edges:
            from src.frontend.components.charts import skill_network
            subtitle("技能共现网络")
            fig = skill_network(nodes, edges)
            st.plotly_chart(fig, width='stretch')
        if premiums:
            from src.frontend.components.charts import bar_chart as bc
            top10 = sorted(premiums, key=lambda x: -x["coef"])[:10]
            fig = bc(top10, x_field="skill", y_field="coef",
                     title="技能溢价 TOP 10", y_label="溢价 (K)")
            st.plotly_chart(fig, width='stretch')


# ── 页面主体 ───────────────────────

def render_analysis():
    page_header("📈 多维分析", "按条件筛选 · 动态模块 · 深入洞察")

    ok, _ = health_check()
    if not ok:
        api_not_ready()
        return

    # ── 获取模块列表 ──
    modules_data = get("/analysis/modules", ttl=300)
    modules = modules_data.get("modules", []) if modules_data else []

    # ── 筛选面板 ──
    cities = get("/dashboard/city-heatmap", ttl=300)
    city_options = ["全部"] + sorted([c["city"] for c in cities]) if cities else ["全部"]
    module_names = [m["name"] for m in modules] if modules else []
    default_modules = [m for m in ["city_salary", "experience_value"] if m in module_names]

    saved_params = state.get(state.ANALYSIS_PARAMS) or {}
    saved_modules = state.get(state.ANALYSIS_SELECTED) or default_modules
    if not saved_modules:
        saved_modules = default_modules

    exp_min_default = int(saved_params.get("exp_min", 0) or 0)
    exp_max_default = int(saved_params.get("exp_max", 20) or 20)
    exp_min_default = max(0, min(exp_min_default, 20))
    exp_max_default = max(exp_min_default, min(exp_max_default, 20))
    saved_city = saved_params.get("city", "全部")
    if saved_city not in city_options:
        saved_city = "全部"
    edu_reverse = {None: "全部", 2: "大专", 3: "本科", 4: "硕士"}
    saved_edu = edu_reverse.get(saved_params.get("education"), "本科")

    st.markdown('<div class="filter-panel">', unsafe_allow_html=True)
    col1, col2, col3, col4 = st.columns([1, 1, 1, 1])
    with col1:
        selected_city = st.selectbox(
            "🏙️ 城市",
            city_options,
            index=city_options.index(saved_city),
            key="analysis_city_widget",
        )
    with col2:
        exp_range = st.slider(
            "📅 经验年数",
            0,
            20,
            (exp_min_default, exp_max_default),
            key="analysis_exp_widget",
        )
    with col3:
        edu_map = {"全部": None, "大专": 2, "本科": 3, "硕士": 4}
        edu_labels = list(edu_map.keys())
        edu_label = st.selectbox(
            "🎓 学历要求",
            edu_labels,
            index=edu_labels.index(saved_edu),
            key="analysis_edu_widget",
        )

    # 模块名 → 可读标题映射
    MODULE_TITLES = {
        "city_salary": "🏙️ 城市薪资排行",
        "competition": "⚔️ 岗位竞争度",
        "experience_value": "📈 经验-薪资曲线",
        "industry_premium": "🏭 行业/公司溢价",
        "skill_network": "🔗 技能网络与溢价",
    }

    selected_modules = st.multiselect(
        "📦 选择分析模块",
        options=module_names,
        default=saved_modules,
        format_func=lambda x: MODULE_TITLES.get(x, x),
        key="analysis_modules_widget",
    )
    with col4:
        st.markdown("<br>", unsafe_allow_html=True)
        apply_clicked = st.button("🔄 应用筛选", type="primary", use_container_width=True)
    st.markdown('</div>', unsafe_allow_html=True)

    live_params = {
        "city": selected_city if selected_city != "全部" else None,
        "exp_min": exp_range[0] if exp_range[0] > 0 else None,
        "exp_max": exp_range[1] if exp_range[1] < 20 else None,
        "education": edu_map[edu_label],
    }
    live_params = {k: v for k, v in live_params.items() if v is not None}

    if apply_clicked:
        state.set(state.ANALYSIS_PARAMS, live_params)
        state.set(state.ANALYSIS_SELECTED, selected_modules or default_modules)
        state.set(state.ANALYSIS_LAST_APPLY, datetime.now().strftime("%H:%M:%S"))
        st.rerun()

    params = state.get(state.ANALYSIS_PARAMS) or {}
    enabled_modules = state.get(state.ANALYSIS_SELECTED) or default_modules
    last_apply = state.get(state.ANALYSIS_LAST_APPLY)
    if not enabled_modules:
        st.info("💡 请至少选择一个分析模块")
        return

    st.caption(
        f"当前已应用筛选：city={params.get('city', '全部')}，"
        f"exp={params.get('exp_min', 0)}-{params.get('exp_max', 20)}，"
        f"education={params.get('education', '全部')}。"
        f"{' 应用时间: ' + last_apply if last_apply else ''}"
    )

    # ── 渲染每个选中模块 ──
    for mod_name in enabled_modules:
        mod_title = MODULE_TITLES.get(mod_name, mod_name)
        st.markdown(f"### {mod_title}")

        data = get(f"/analysis/{mod_name}", params=params, ttl=300)
        if data:
            result = data.get("result", {})
            total = data.get("total_records", 0)
            if total > 0 and result:
                _render_module(mod_name, result, total)
                st.markdown(
                    f"<p style='color:#94A3B8;font-size:0.75rem;text-align:right;'>"
                    f"基于 {total} 条记录</p>",
                    unsafe_allow_html=True,
                )
            else:
                st.info("💡 当前筛选条件下没有数据，请调整筛选条件")
        else:
            state_error(f"/analysis/{mod_name}")

