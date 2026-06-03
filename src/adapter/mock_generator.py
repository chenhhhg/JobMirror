"""生成高仿真互联网/IT 行业模拟职位数据"""

import random
import csv
import os
from typing import List
from datetime import datetime, timedelta

from src.adapter.models import StandardJob

# ── 城市池（一线+新一线，~15城） ───────────────────
CITIES = [
    "北京", "上海", "广州", "深圳",
    "杭州", "成都", "重庆", "武汉", "南京", "苏州",
    "西安", "长沙", "天津", "郑州", "东莞",
]

DISTRICTS = {
    "北京": ["海淀区", "朝阳区", "西城区", "东城区", "昌平区", "大兴区"],
    "上海": ["浦东新区", "徐汇区", "静安区", "长宁区", "闵行区", "杨浦区"],
    "广州": ["天河区", "越秀区", "海珠区", "白云区", "番禺区"],
    "深圳": ["南山区", "福田区", "罗湖区", "宝安区", "龙华区"],
    "杭州": ["西湖区", "滨江区", "余杭区", "上城区", "拱墅区"],
    "成都": ["高新区", "武侯区", "锦江区", "青羊区", "天府新区"],
    "重庆": ["渝北区", "江北区", "渝中区", "沙坪坝区", "南岸区"],
    "武汉": ["东湖高新区", "洪山区", "武昌区", "江汉区", "汉阳区"],
    "南京": ["江宁区", "鼓楼区", "玄武区", "建邺区", "栖霞区"],
    "苏州": ["工业园区", "虎丘区", "吴中区", "相城区", "姑苏区"],
    "西安": ["高新区", "雁塔区", "未央区", "碑林区", "长安区"],
    "长沙": ["岳麓区", "雨花区", "天心区", "开福区", "芙蓉区"],
    "天津": ["滨海新区", "南开区", "河西区", "和平区", "西青区"],
    "郑州": ["金水区", "郑东新区", "中原区", "二七区", "高新区"],
    "东莞": ["南城街道", "松山湖", "长安镇", "虎门镇", "东城街道"],
}

# ── 公司名称池 ───────────────────
IT_COMPANIES = [
    "字节跳动", "阿里巴巴", "腾讯", "百度", "美团", "京东", "拼多多",
    "网易", "小米", "快手", "滴滴", "小红书", "哔哩哔哩", "得物",
    "蔚来汽车", "理想汽车", "小鹏汽车", "华为", "中兴", "OPPO", "vivo",
    "米哈游", "莉莉丝", "三七互娱", "完美世界", "用友网络", "金蝶",
    "商汤科技", "旷视科技", "科大讯飞", "深信服", "广联达", "贝壳找房",
    "58同城", "瓜子二手车", "转转", "汽车之家", "知乎", "虎牙", "斗鱼",
    # 中小型科技公司
    "星辰科技", "云帆信息", "智联未来", "极光数据", "天演科技",
    "蓝鲸网络", "鼎源科技", "华创云信", "锐思软件", "博思智能",
]

# ── 职位标题池（按方向分组） ───────────────────
JOB_TITLES = [
    # 后端开发
    "Java开发工程师", "Python开发工程师", "Go开发工程师",
    "C++开发工程师", "后端开发工程师", "PHP开发工程师",
    # 前端/客户端
    "前端开发工程师", "React前端工程师", "Vue前端工程师",
    "iOS开发工程师", "Android开发工程师", "小程序开发工程师",
    # 数据/AI
    "数据分析师", "数据开发工程师", "算法工程师", "AI工程师",
    "机器学习工程师", "深度学习工程师", "NLP工程师", "大数据开发工程师",
    # DevOps/基础设施
    "运维工程师", "SRE工程师", "DevOps工程师", "测试开发工程师",
    "后端架构师", "系统架构师", "云原生工程师",
    # 产品/设计/运营
    "产品经理", "产品运营", "项目经理", "UI设计师", "UX设计师",
    "交互设计师", "商业分析师", "策略运营",
    # 安全/网络
    "安全工程师", "网络安全工程师", "渗透测试工程师",
    "数据库管理员", "网络工程师",
]

# ── 技能词池 ───────────────────
SKILL_POOL = {
    "Java开发工程师": {"Java", "Spring", "Spring Boot", "MyBatis", "MySQL", "Redis", "Kafka", "Docker"},
    "Python开发工程师": {"Python", "Django", "Flask", "FastAPI", "PostgreSQL", "Redis", "Docker"},
    "Go开发工程师": {"Go", "Gin", "Kubernetes", "Docker", "gRPC", "Redis", "Microservices"},
    "C++开发工程师": {"C++", "STL", "Linux", "Multithreading", "Network Programming", "CMake"},
    "后端开发工程师": {"Java", "Spring", "MySQL", "Redis", "Docker", "Kubernetes", "Microservices"},
    "PHP开发工程师": {"PHP", "Laravel", "MySQL", "Redis", "Nginx", "Composer", "JavaScript"},
    "前端开发工程师": {"JavaScript", "TypeScript", "React", "Vue", "HTML5", "CSS3", "Webpack"},
    "React前端工程师": {"React", "TypeScript", "Redux", "Next.js", "Webpack", "Node.js", "GraphQL"},
    "Vue前端工程师": {"Vue", "Vuex", "Pinia", "TypeScript", "Vite", "Element UI", "Webpack"},
    "iOS开发工程师": {"Swift", "Objective-C", "UIKit", "Core Data", "Xcode", "Combine"},
    "Android开发工程师": {"Kotlin", "Java", "Jetpack Compose", "Android SDK", "Gradle", "RxJava"},
    "小程序开发工程师": {"WeChat Mini Program", "JavaScript", "WXML", "WXSS", "Taro", "uni-app"},
    "数据分析师": {"Python", "SQL", "Tableau", "Power BI", "Excel", "Pandas", "NumPy", "Statistics"},
    "数据开发工程师": {"Spark", "Flink", "Hadoop", "Kafka", "Hive", "SQL", "Data Pipeline"},
    "算法工程师": {"Python", "PyTorch", "TensorFlow", "Deep Learning", "NLP", "Computer Vision"},
    "AI工程师": {"Python", "PyTorch", "LLM", "RAG", "Prompt Engineering", "Vector Database"},
    "机器学习工程师": {"Python", "Scikit-learn", "XGBoost", "PyTorch", "Feature Engineering", "MLflow"},
    "深度学习工程师": {"PyTorch", "TensorFlow", "CUDA", "CNN", "RNN", "Transformer", "Deep Learning"},
    "NLP工程师": {"Python", "BERT", "GPT", "Transformer", "NLP", "Hugging Face", "Tokenization"},
    "大数据开发工程师": {"Spark", "Flink", "Hadoop", "Kafka", "Hive", "HBase", "SQL", "Scala"},
    "运维工程师": {"Linux", "Shell", "Ansible", "Prometheus", "Grafana", "Docker", "Kubernetes"},
    "SRE工程师": {"Kubernetes", "Docker", "Prometheus", "Terraform", "CI/CD", "SLA", "Incident Response"},
    "DevOps工程师": {"Docker", "Kubernetes", "Jenkins", "GitLab CI", "Terraform", "Ansible", "Helm"},
    "测试开发工程师": {"Python", "Selenium", "Appium", "Pytest", "Automation", "CI/CD", "API Testing"},
    "后端架构师": {"Java", "Spring Cloud", "Microservices", "Distributed Systems", "Kubernetes", "Design Patterns"},
    "系统架构师": {"System Design", "Microservices", "Cloud Native", "Kubernetes", "High Availability", "Scalability"},
    "云原生工程师": {"Kubernetes", "Docker", "Helm", "Istio", "Prometheus", "CNCF", "Cloud Native"},
    "产品经理": {"Product Strategy", "User Research", "Data Analysis", "A/B Testing", "PRD", "Agile"},
    "产品运营": {"Data Analysis", "User Growth", "Content Operation", "Community Management", "KOL"},
    "项目经理": {"Project Management", "Agile", "Scrum", "Jira", "Risk Management", "Stakeholder"},
    "UI设计师": {"Figma", "Sketch", "UI Design", "Design System", "Typography", "Prototyping"},
    "UX设计师": {"User Research", "Wireframe", "Prototype", "Figma", "Usability Testing", "Interaction Design"},
    "交互设计师": {"Figma", "Axure", "Interaction Design", "User Flow", "Prototype", "Design Thinking"},
    "商业分析师": {"SQL", "Excel", "Data Analysis", "Requirement Analysis", "Business Modeling", "Tableau"},
    "策略运营": {"Data Analysis", "Growth Strategy", "A/B Testing", "SQL", "User Segmentation"},
    "安全工程师": {"Penetration Testing", "Vulnerability Assessment", "Python", "Linux", "Web Security"},
    "网络安全工程师": {"Network Security", "Firewall", "IDS/IPS", "VPN", "Zero Trust", "SIEM"},
    "渗透测试工程师": {"Penetration Testing", "Burp Suite", "Metasploit", "OWASP", "Web Security", "Python"},
    "数据库管理员": {"MySQL", "PostgreSQL", "Redis", "MongoDB", "Database Optimization", "Backup & Recovery"},
    "网络工程师": {"CCNA", "CCNP", "Network Protocol", "TCP/IP", "VLAN", "BGP", "OSPF"},
}

# ── 公司规模池 ───────────────────
COMPANY_SIZES = ["0-20人", "20-99人", "100-499人", "500-999人", "1000-4999人", "10000人以上"]

# ── 融资阶段池 ───────────────────
FUNDING_STAGES = ["未融资", "天使轮", "A轮", "B轮", "C轮", "D轮及以上", "已上市"]

# ── 经验要求池 ───────────────────
EXPERIENCE_OPTIONS = [
    ("应届", 0),
    ("1年以下", 0.5),
    ("1-3年", 2),
    ("1-5年", 3),
    ("3-5年", 4),
    ("3-7年", 5),
    ("5-10年", 7.5),
    ("10年以上", 10),
]

# ── 学历要求池 ───────────────────
EDUCATION_OPTIONS = [
    ("高中", 1),
    ("大专", 2),
    ("本科", 3),
    ("硕士", 4),
    ("博士", 5),
]

# ── 薪资生成逻辑（按经验+城市调整） ───────────────────
def _gen_salary(exp_years: float, city: str) -> tuple:
    """返回 (salary_min_k, salary_max_k, salary_raw)"""
    # 基薪：按经验年数
    base = 6 + exp_years * 1.5

    # 一线城市溢价
    tier1 = {"北京", "上海", "广州", "深圳"}
    tier1_5 = {"杭州", "成都", "南京"}
    if city in tier1:
        base *= 1.3
    elif city in tier1_5:
        base *= 1.1

    # 加随机抖动
    min_k = round(base * random.uniform(0.8, 1.1), 1)
    max_k = round(min_k * random.uniform(1.1, 1.8), 1)

    min_k = max(3, min_k)
    max_k = max(min_k + 1, max_k)

    raw = f"{int(min_k) if min_k == int(min_k) else min_k}K-{int(max_k) if max_k == int(max_k) else max_k}K"
    return min_k, max_k, raw


def generate_mock_jobs(count: int = 500, seed: int = 42) -> List[StandardJob]:
    """生成 count 条模拟职位数据"""
    random.seed(seed)
    jobs: List[StandardJob] = []

    # 确定每个城市的配额
    city_weights = [3, 3, 2, 3, 2, 1.5, 1, 1.5, 1.5, 1, 1, 1, 1, 0.8, 0.7]
    total_weight = sum(city_weights)
    raw_counts = {city: max(10, int(count * w / total_weight)) for city, w in zip(CITIES, city_weights)}
    # 补齐剩余到 exact count
    diff = count - sum(raw_counts.values())
    for i, city in enumerate(CITIES):
        if diff <= 0:
            break
        raw_counts[city] += 1
        diff -= 1
    city_counts = raw_counts

    start_date = datetime(2026, 1, 1)

    for city, target_count in city_counts.items():
        for _ in range(target_count):
            title = random.choice(JOB_TITLES)
            exp_text, exp_years = random.choice(EXPERIENCE_OPTIONS)
            edu_text, edu_level = random.choice(EDUCATION_OPTIONS)
            salary_min_k, salary_max_k, salary_raw = _gen_salary(exp_years, city)

            # 技能：根据职位取对应技能池，再加随机补充
            skills = list(SKILL_POOL.get(title, set()))
            if len(skills) < 2:
                skills = list(random.choice(list(SKILL_POOL.values())))
            random.shuffle(skills)
            skills = skills[:random.randint(3, min(8, len(skills)))]

            company = random.choice(IT_COMPANIES)
            district = random.choice(DISTRICTS.get(city, [""]))
            company_size = random.choice(COMPANY_SIZES)
            funding = random.choice(FUNDING_STAGES)
            days_ago = random.randint(0, 60)
            pub_date = (start_date + timedelta(days=days_ago)).strftime("%Y-%m-%d")

            # 职位描述摘要
            desc = (
                f"职位描述：负责{title}相关工作。"
                f"参与公司核心业务系统的设计、开发与维护。"
                f"与产品、测试等团队紧密协作，确保项目高质量交付。"
                f"技能要求：{'、'.join(skills)}。"
                f"具有{exp_text}工作经验者优先，{edu_text}及以上学历。"
            )

            job = StandardJob(
                title=title,
                company=company,
                city=city,
                district=district,
                source="mock",
                salary_raw=salary_raw,
                salary_min_k=salary_min_k,
                salary_max_k=salary_max_k,
                industry="互联网/IT",
                industry_raw="互联网",
                company_size=company_size,
                funding_stage=funding,
                experience=exp_text,
                experience_years=exp_years,
                education=edu_text,
                education_level=edu_level,
                job_description=desc,
                skills=skills,
                publish_date=pub_date,
            )
            jobs.append(job)

    return jobs[:count]


def save_mock_to_csv(jobs: List[StandardJob], filepath: str = "data/mock/mock_data.csv"):
    """将模拟数据保存为 CSV"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    if not jobs:
        return
    fields = list(jobs[0].to_dict().keys())
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for job in jobs:
            row = job.to_dict()
            row["skills"] = ";".join(row["skills"]) if row["skills"] else ""
            writer.writerow(row)
    print(f"已保存 {len(jobs)} 条模拟数据到 {filepath}")


if __name__ == "__main__":
    jobs = generate_mock_jobs(500)
    save_mock_to_csv(jobs)
