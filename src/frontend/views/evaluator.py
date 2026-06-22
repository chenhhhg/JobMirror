"""薪资评估器页面"""

import streamlit as st
import pandas as pd
from src.frontend.services.api_client import get, post
from src.frontend.components.ui import page_header, metric_card
from src.frontend.services import state


def render_evaluator():
    page_header("💰 薪资评估器", "输入你的条件，获取精准薪资预测与市场定位")

    from src.frontend.components.charts import market_position_bar, shap_waterfall

    cities = get("/dashboard/city-heatmap", ttl=300)
    cities = sorted([c["city"] for c in cities]) if cities else ["北京", "上海", "广州", "深圳"]
    skills = _fetch_skill_list()

    col1, col2 = st.columns([1, 1.5])

    with col1:
        st.markdown("### 📝 个人信息")
        city = st.selectbox("🏙️ 所在城市", cities, index=0, key="eval_city")
        title = st.text_input("💼 目标职位", "Python开发工程师", key="eval_title")
        col_a, col_b = st.columns(2)
        with col_a:
            exp_years = st.number_input("📅 经验年数", min_value=0.0, max_value=30.0,
                                        value=3.0, step=0.5, key="eval_exp")
        with col_b:
            edu_map = {1: "高中", 2: "大专", 3: "本科", 4: "硕士", 5: "博士"}
            edu_level = st.selectbox("🎓 最高学历", options=list(edu_map.keys()),
                                     format_func=lambda x: edu_map[x], index=2, key="eval_edu")
        default_skills = [s for s in ["Python", "SQL"] if s in skills]
        selected_skills = st.multiselect("🛠️ 掌握技能", skills, default=default_skills,
                                         key="eval_skills", placeholder="搜索或选择技能...")
        st.markdown("<br>", unsafe_allow_html=True)
        evaluate = st.button("🚀 开始评估", use_container_width=True, type="primary")

    with col2:
        if not evaluate and state.get(state.EVAL_RESULT) is None:
            st.markdown(
                '<div class="card" style="text-align:center;padding:4rem;">'
                '<p style="color:#8D99AE;font-size:1.2rem;">👈 填写左侧信息后点击评估</p></div>',
                unsafe_allow_html=True,
            )

        if evaluate:
            result = post("/evaluate", {
                "city": city, "title": title,
                "experience_years": exp_years, "education_level": edu_level,
                "skills": selected_skills,
            })
            if result:
                state.set(state.EVAL_RESULT, result)
                state.set(state.EVAL_INPUT, {
                    "city": city,
                    "title": title,
                    "experience_years": exp_years,
                    "education_level": edu_level,
                    "skills": selected_skills,
                })
            else:
                st.error("评估服务暂时不可用，请稍后重试")
                state.set(state.EVAL_RESULT, None)

        result = state.get(state.EVAL_RESULT)
        if result:
            prediction = result.get("prediction", {})
            market = result.get("market_position", {})
            shap_data = result.get("shap_data", {})
            similar = result.get("similar_jobs", [])

            st.markdown("### 🎯 预测结果")
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                metric_card("下限 (P20)", f'{prediction.get("p20", 0):.1f}', "K")
            with col_b:
                metric_card("预测月薪中位数", f'{prediction.get("median", 0):.1f}', "K")
            with col_c:
                metric_card("上限 (P80)", f'{prediction.get("p80", 0):.1f}', "K")
            st.markdown(
                f'<p style="color:#8D99AE;font-size:0.85rem;text-align:center;margin-top:0.5rem;">'
                f'模型: {result.get("model", "statistical")}</p>',
                unsafe_allow_html=True,
            )

            fig = market_position_bar(
                market.get("percentile", 50), prediction.get("median", 0),
                market.get("city_avg_salary", 0),
            )
            st.plotly_chart(fig, width='stretch')
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                st.metric("📊 市场百分位", f'{market.get("percentile", 0):.0f}%')
            with col_b:
                st.metric("🏙️ 同城均值", f'{market.get("city_avg_salary", 0):.1f}K')
            with col_c:
                st.metric("⚡ 竞争力指数", f'{market.get("competitiveness_index", 0):.0f}',
                          delta=market.get("level", ""))

            if shap_data and shap_data.get("features"):
                fig = shap_waterfall(shap_data)
                st.plotly_chart(fig, width='stretch')

            if similar:
                st.markdown("### 📋 相似真实职位")
                sdf = pd.DataFrame(similar)
                col_map = {"title": "职位", "company": "公司",
                           "salary_min_k": "月薪下限(K)", "salary_max_k": "月薪上限(K)",
                           "experience_years": "经验(年)", "education": "学历"}
                sdf = sdf.rename(columns=col_map)
                sdf = sdf[[c for c in col_map.values() if c in sdf.columns]]
                st.dataframe(sdf, use_container_width=True, hide_index=True)

            st.markdown("<br>", unsafe_allow_html=True)
            if st.button("🧾 生成职业画像报告", type="primary", use_container_width=True):
                state.set(state.REPORT_INPUT, {
                    "result": result,
                    "input": state.get(state.EVAL_INPUT) or {},
                })
                state.set(state.PAGE, "report")
                st.rerun()


@st.cache_data(ttl=300)
def _fetch_skill_list() -> list:
    """获取技能列表（仅在此模块使用）"""
    data = get("/skills/list", params={"min_freq": 5}, ttl=300)
    return [item["skill"] for item in data] if data else []
