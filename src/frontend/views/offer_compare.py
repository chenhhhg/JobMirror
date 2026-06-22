"""Offer 对比器页面"""

import streamlit as st
import pandas as pd

from src.frontend.components.ui import page_header, summary_badges
from src.frontend.services.api_client import get, post
from src.frontend.services import state


def _score_offer(eval_result: dict, skills_count: int) -> dict:
    """基于评估结果计算综合评分"""
    prediction = eval_result.get("prediction", {})
    market = eval_result.get("market_position", {})
    median = float(prediction.get("median", 0) or 0)
    city_avg = float(market.get("city_avg_salary", 0) or 0)
    percentile = float(market.get("percentile", 0) or 0)
    competitiveness = float(market.get("competitiveness_index", 0) or 0)
    skill_match = min(100.0, skills_count * 16.0)

    salary_ratio_score = min(100.0, (median / city_avg) * 100) if city_avg > 0 else 0
    score = salary_ratio_score * 0.45 + percentile * 0.3 + skill_match * 0.15 + min(competitiveness, 150) * 0.1
    return {
        "score": round(score, 1),
        "salary_ratio_score": round(salary_ratio_score, 1),
        "percentile": round(percentile, 1),
        "skill_match": round(skill_match, 1),
        "competitiveness": round(competitiveness, 1),
    }


def render_offer_compare():
    page_header("🧮 Offer 对比器", "多 Offer 横向评估 · 综合评分 · 推荐结论")

    cities_raw = get("/dashboard/city-heatmap", ttl=300) or []
    city_options = sorted([c["city"] for c in cities_raw]) if cities_raw else ["北京", "上海", "广州", "深圳"]
    skills_raw = get("/skills/list", params={"min_freq": 5}, ttl=300) or []
    skill_options = [item["skill"] for item in skills_raw if "skill" in item]
    edu_map = {1: "高中", 2: "大专", 3: "本科", 4: "硕士", 5: "博士"}

    offers = []
    for idx in range(1, 4):
        with st.expander(f"Offer {idx} 输入", expanded=(idx == 1)):
            col1, col2 = st.columns(2)
            with col1:
                city = st.selectbox(f"城市 {idx}", city_options, key=f"offer_city_{idx}")
                title = st.text_input(f"职位 {idx}", "Python开发工程师", key=f"offer_title_{idx}")
                exp_years = st.number_input(
                    f"经验年数 {idx}", min_value=0.0, max_value=30.0, value=3.0, step=0.5, key=f"offer_exp_{idx}"
                )
            with col2:
                edu_level = st.selectbox(
                    f"学历 {idx}",
                    options=list(edu_map.keys()),
                    format_func=lambda x: edu_map[x],
                    index=2,
                    key=f"offer_edu_{idx}",
                )
                skills = st.multiselect(
                    f"技能 {idx}",
                    options=skill_options,
                    default=[s for s in ["Python", "SQL"] if s in skill_options],
                    key=f"offer_skills_{idx}",
                )
            offers.append(
                {
                    "name": f"Offer {idx}",
                    "payload": {
                        "city": city,
                        "title": title,
                        "experience_years": exp_years,
                        "education_level": edu_level,
                        "skills": skills,
                    },
                }
            )

    if st.button("🚀 开始对比", type="primary", use_container_width=True):
        results = []
        for offer in offers:
            eval_result = post("/evaluate", offer["payload"])
            if not eval_result:
                continue
            score_info = _score_offer(eval_result, len(offer["payload"]["skills"]))
            prediction = eval_result.get("prediction", {})
            market = eval_result.get("market_position", {})
            results.append(
                {
                    "Offer": offer["name"],
                    "城市": offer["payload"]["city"],
                    "职位": offer["payload"]["title"],
                    "预测中位数(K)": round(float(prediction.get("median", 0) or 0), 1),
                    "市场分位(%)": round(float(market.get("percentile", 0) or 0), 1),
                    "竞争力指数": score_info["competitiveness"],
                    "综合评分": score_info["score"],
                }
            )
        results = sorted(results, key=lambda x: x["综合评分"], reverse=True)
        state.set(state.OFFER_LIST, results)

    ranking = state.get(state.OFFER_LIST) or []
    if ranking:
        top_offer = ranking[0]
        summary_badges(
            [
                f"推荐：{top_offer['Offer']}",
                f"综合评分：{top_offer['综合评分']}",
                f"预测中位数：{top_offer['预测中位数(K)']}K",
            ]
        )
        rdf = pd.DataFrame(ranking)
        st.dataframe(rdf, use_container_width=True, hide_index=True)

        from src.frontend.components.charts import bar_chart

        chart_data = [{"offer": row["Offer"], "score": row["综合评分"]} for row in ranking]
        fig = bar_chart(chart_data, x_field="offer", y_field="score", title="Offer 综合评分", y_label="评分")
        st.plotly_chart(fig, width="stretch")
        st.info("建议优先选择综合评分更高且市场分位更高的 Offer，同时结合岗位成长性判断。")

