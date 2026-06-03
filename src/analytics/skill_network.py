"""技能需求网络与溢价模块

1. 技能共现矩阵 → 力导向网络数据
2. 技能溢价：线性回归（控制城市、行业、经验、学历）
"""

import pandas as pd
import numpy as np
from typing import Any, Dict, List
from collections import defaultdict

from .base import BaseAnalyzer

# 技能出现的最低频次（低于此值的技能不参与分析）
MIN_SKILL_FREQ = 5


class SkillNetworkAnalyzer(BaseAnalyzer):
    """技能需求网络与溢价分析"""

    @property
    def name(self) -> str:
        return "skill_network"

    def required_fields(self) -> List[str]:
        return ["skills", "salary_min_k", "city", "industry", "experience_years", "education_level"]

    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "premiums": {"type": "array"},
            }
        }

    def analyze(self, df: pd.DataFrame, **params) -> Dict[str, Any]:
        df = df.dropna(subset=["salary_min_k"]).copy()

        # ── 构建技能数据集 ──
        skill_rows = []
        for _, row in df.iterrows():
            skills_str = row.get("skills", "")
            if isinstance(skills_str, str) and skills_str:
                for s in skills_str.split(";"):
                    s = s.strip()
                    if s:
                        skill_rows.append({"id": row.name, "skill": s, **row.to_dict()})

        if not skill_rows:
            return {"nodes": [], "edges": [], "premiums": []}

        skill_df = pd.DataFrame(skill_rows)

        # 技能频次统计
        skill_counts = skill_df["skill"].value_counts()
        valid_skills = set(skill_counts[skill_counts >= MIN_SKILL_FREQ].index)

        # 过滤低频技能
        skill_df = skill_df[skill_df["skill"].isin(valid_skills)]
        if skill_df.empty:
            return {"nodes": [], "edges": [], "premiums": []}

        # ── 节点数据 ──
        skill_avg_salary = skill_df.groupby("skill")["salary_min_k"].mean().round(1).to_dict()
        skill_freq = skill_df["skill"].value_counts().to_dict()

        nodes = []
        for skill in sorted(valid_skills):
            nodes.append({
                "name": skill,
                "frequency": int(skill_freq.get(skill, 0)),
                "avg_salary": skill_avg_salary.get(skill, 0),
                "category": _guess_category(skill),
                "size": int(skill_freq.get(skill, 0)),
            })

        # ── 共现边 ──
        # 每个职位内的技能两两组合
        cooccur = defaultdict(int)
        for _, row in df.iterrows():
            skills_str = row.get("skills", "")
            if not isinstance(skills_str, str) or not skills_str:
                continue
            job_skills = [s.strip() for s in skills_str.split(";") if s.strip()]
            job_skills = [s for s in job_skills if s in valid_skills]
            if len(job_skills) < 2:
                continue
            for i in range(len(job_skills)):
                for j in range(i + 1, len(job_skills)):
                    pair = tuple(sorted([job_skills[i], job_skills[j]]))
                    cooccur[pair] += 1

        edges = []
        min_co = max(2, int(len(df) * 0.01))  # 至少出现 1% 的记录
        for (a, b), weight in sorted(cooccur.items(), key=lambda x: -x[1]):
            if weight >= min_co:
                edges.append({
                    "source": a,
                    "target": b,
                    "weight": weight,
                })

        # ── 技能溢价（线性回归） ──
        premiums = self._calculate_premiums(df, valid_skills)

        return {"nodes": nodes, "edges": edges, "premiums": premiums}

    def _calculate_premiums(self, df: pd.DataFrame, valid_skills: set) -> List[dict]:
        """用线性回归计算各技能边际薪资贡献（控制城市、行业、经验、学历）"""
        try:
            from sklearn.linear_model import Ridge

            df = df.dropna(subset=["salary_min_k", "city"]).copy()

            # 构建技能 one-hot 矩阵
            skill_list = sorted(valid_skills)
            skill_matrix = np.zeros((len(df), len(skill_list)), dtype=float)
            for i, (_, row) in enumerate(df.iterrows()):
                skills_str = row.get("skills", "")
                if isinstance(skills_str, str) and skills_str:
                    for s in skills_str.split(";"):
                        s = s.strip()
                        if s in valid_skills:
                            idx = skill_list.index(s)
                            skill_matrix[i, idx] = 1.0

            # 控制变量：经验 + 学历（数值型）+ 城市 one-hot
            controls = pd.DataFrame({
                "experience_years": df["experience_years"].fillna(df["experience_years"].median()),
                "education_level": df["education_level"].fillna(df["education_level"].median()),
            })
            city_dummies = pd.get_dummies(df["city"], drop_first=True, prefix="city")
            industry_dummies = pd.get_dummies(df["industry"], drop_first=True, prefix="ind")

            X_controls = np.hstack([controls.values, city_dummies.values, industry_dummies.values])
            X = np.hstack([X_controls, skill_matrix])
            y = df["salary_min_k"].values

            # Ridge 回归（L2 正则化解决共线性）
            model = Ridge(alpha=1.0, random_state=42)
            model.fit(X, y)

            coef_start = X.shape[1] - len(skill_list)
            skill_coefs = model.coef_[coef_start:]
            base_salary = round(model.intercept_, 1)

            results = []
            for i, skill in enumerate(skill_list):
                results.append({
                    "skill": skill,
                    "coef": round(skill_coefs[i], 2),
                    "coef_pct": round(skill_coefs[i] / base_salary * 100, 1) if base_salary else 0,
                    "frequency": int(skill_matrix[:, i].sum()),
                })

            results.sort(key=lambda x: -x["coef"])
            return results

        except ImportError:
            return []
        except Exception as e:
            print(f"  ⚠ 技能溢价计算失败: {e}")
            return []


# 辅助：根据技能名猜测类别
_CATEGORY_MAP: dict = {}


def _guess_category(skill: str) -> str:
    """猜测技能所属类别（用于前端节点颜色分组）"""
    categories = {
        "编程语言": ["Python", "Java", "Go", "Rust", "C++", "Kotlin", "Swift", "TypeScript", "JavaScript", "PHP", "Ruby", "Scala", "Shell"],
        "前端": ["React", "Vue", "Angular", "HTML", "CSS", "Webpack", "Vite", "Node", "TypeScript"],
        "后端框架": ["Spring", "Django", "Flask", "FastAPI", "Express", "Gin", "Laravel"],
        "数据库": ["MySQL", "PostgreSQL", "Redis", "MongoDB", "Elasticsearch", "SQL"],
        "云原生": ["Docker", "Kubernetes", "K8s", "Helm", "Istio", "Terraform", "Ansible", "Prometheus", "Grafana"],
        "大数据": ["Spark", "Flink", "Hadoop", "Kafka", "Hive", "Airflow"],
        "AI/ML": ["PyTorch", "TensorFlow", "Scikit-learn", "XGBoost", "BERT", "GPT", "LLM", "NLP", "Computer Vision", "Deep Learning", "Machine Learning"],
        "DevOps": ["Jenkins", "GitLab CI", "GitHub Actions", "CI/CD", "DevOps"],
        "移动开发": ["iOS", "Android", "Flutter", "React Native"],
        "产品设计": ["Figma", "Sketch", "UI", "UX", "Product", "User Research"],
    }

    for cat, skills in categories.items():
        if any(s.lower() in skill.lower() for s in skills):
            return cat
    return "其他"
