"""薪资评估器页面"""

import streamlit as st
import requests
import pandas as pd

API = "http://localhost:8000"


@st.cache_data(ttl=300)
def fetch_cities() -> list:
    try:
        r = requests.get(f"{API}/dashboard/city-heatmap", timeout=5)
        if r.status_code == 200:
            return sorted([item["city"] for item in r.json()])
    except Exception:
        pass
    return ["北京", "上海", "广州", "深圳"]


@st.cache_data(ttl=300)
def fetch_skills() -> list:
    try:
        r = requests.get(f"{API}/skills/list?min_freq=5", timeout=5)
        if r.status_code == 200:
            return [item["skill"] for item in r.json()]
    except Exception:
        pass
    return []


def render_evaluator():
    st.markdown("<h1 style='margin-bottom: 0.3rem;'>💰 薪资评估器</h1>", unsafe_allow_html=True)
    st.markdown("<p style='color: #94A3B8; font-size: 0.9rem; margin-bottom: 1.2rem;'>输入你的条件，获取精准薪资预测与市场定位</p>",
                unsafe_allow_html=True)

    from src.frontend.components.charts import market_position_bar, shap_waterfall

    cities = fetch_cities()
    skills = fetch_skills()

    # ── 左：输入表单 / 右：结果 ──
    col1, col2 = st.columns([1, 1.5])

    with col1:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("### 📝 个人信息")

        city = st.selectbox("🏙️ 所在城市", cities, index=0, key="eval_city")
        title = st.text_input("💼 目标职位", "Python开发工程师", key="eval_title")

        col_a, col_b = st.columns(2)
        with col_a:
            exp_years = st.number_input("📅 经验年数", min_value=0.0, max_value=30.0,
                                        value=3.0, step=0.5, key="eval_exp")
        with col_b:
            edu_map = {1: "高中", 2: "大专", 3: "本科", 4: "硕士", 5: "博士"}
            edu_level = st.selectbox("🎓 最高学历",
                                     options=list(edu_map.keys()),
                                     format_func=lambda x: edu_map[x],
                                     index=2, key="eval_edu")

        # 只保留 options 中实际存在的默认技能
        default_skills = [s for s in ["Python", "SQL"] if s in skills]
        selected_skills = st.multiselect("🛠️ 掌握技能", skills,
                                         default=default_skills,
                                         key="eval_skills",
                                         placeholder="搜索或选择技能...")

        st.markdown("<br>", unsafe_allow_html=True)
        evaluate = st.button("🚀 开始评估", use_container_width=True, type="primary")
        st.markdown('</div>', unsafe_allow_html=True)

    # ── 右侧结果 ──
    with col2:
        if not evaluate and "eval_result" not in st.session_state:
            st.markdown('<div class="card" style="text-align:center;padding:4rem;">'
                        '<p style="color:#8D99AE;font-size:1.2rem;">👈 填写左侧信息后点击评估</p>'
                        '</div>', unsafe_allow_html=True)

        if evaluate:
            try:
                r = requests.post(f"{API}/evaluate", json={
                    "city": city,
                    "title": title,
                    "experience_years": exp_years,
                    "education_level": edu_level,
                    "skills": selected_skills,
                }, timeout=15)
                if r.status_code == 200:
                    st.session_state.eval_result = r.json()
                else:
                    st.error(f"评估失败: {r.text}")
                    st.session_state.eval_result = None
            except Exception as e:
                st.error(f"评估服务异常: {e}")
                st.session_state.eval_result = None

        result = st.session_state.get("eval_result")
        if result:
            prediction = result.get("prediction", {})
            market = result.get("market_position", {})
            shap_data = result.get("shap_data", {})
            similar = result.get("similar_jobs", [])

            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.markdown("### 🎯 预测结果")

            # 预测区间
            col_a, col_b, col_c = st.columns(3)
            with col_a:
                st.markdown(
                    f'<div class="metric-card">'
                    f'<div class="label">下限 (P20)</div>'
                    f'<div class="value">{prediction.get("p20", 0):.1f}<span style="font-size:0.9rem;color:#8D99AE;"> K</span></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col_b:
                st.markdown(
                    f'<div class="metric-card" style="border-top-color:#4361EE;">'
                    f'<div class="label">预测月薪中位数</div>'
                    f'<div class="value" style="color:#4361EE;">{prediction.get("median", 0):.1f}<span style="font-size:0.9rem;color:#8D99AE;"> K</span></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col_c:
                st.markdown(
                    f'<div class="metric-card">'
                    f'<div class="label">上限 (P80)</div>'
                    f'<div class="value">{prediction.get("p80", 0):.1f}<span style="font-size:0.9rem;color:#8D99AE;"> K</span></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            st.markdown(
                f'<p style="color:#8D99AE;font-size:0.85rem;text-align:center;margin-top:0.5rem;">'
                f'模型: {result.get("model", "statistical")}</p>',
                unsafe_allow_html=True,
            )
            st.markdown('</div>', unsafe_allow_html=True)

            # 市场定位条
            st.markdown('<div class="card">', unsafe_allow_html=True)
            fig = market_position_bar(
                market.get("percentile", 50),
                prediction.get("median", 0),
                market.get("city_avg_salary", 0),
            )
            st.plotly_chart(fig, width='stretch')

            col_a, col_b, col_c = st.columns(3)
            with col_a:
                st.metric("📊 市场百分位", f'{market.get("percentile", 0):.0f}%')
            with col_b:
                st.metric("🏙️ 同城均值", f'{market.get("city_avg_salary", 0):.1f}K')
            with col_c:
                index_val = market.get("competitiveness_index", 0)
                level = market.get("level", "")
                st.metric("⚡ 竞争力指数", f"{index_val:.0f}", delta=level)
            st.markdown('</div>', unsafe_allow_html=True)

            # SHAP 瀑布图
            if shap_data and shap_data.get("features"):
                st.markdown('<div class="card">', unsafe_allow_html=True)
                fig = shap_waterfall(shap_data)
                st.plotly_chart(fig, width='stretch')
                st.markdown('</div>', unsafe_allow_html=True)

            # 相似职位
            if similar:
                st.markdown('<div class="card">', unsafe_allow_html=True)
                st.markdown("### 📋 相似真实职位")
                sdf = pd.DataFrame(similar)
                col_map = {
                    "title": "职位", "company": "公司",
                    "salary_min_k": "月薪下限(K)", "salary_max_k": "月薪上限(K)",
                    "experience_years": "经验(年)", "education": "学历",
                }
                sdf = sdf.rename(columns=col_map)
                sdf = sdf[[c for c in col_map.values() if c in sdf.columns]]
                st.dataframe(sdf, width='stretch', hide_index=True)
                st.markdown('</div>', unsafe_allow_html=True)
