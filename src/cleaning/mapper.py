"""经验年限、学历等级、行业标准化映射模块"""

import re
from typing import Optional


# ═══════════════════════════════════════
# 经验映射
# ═══════════════════════════════════════

EXPERIENCE_MAP = [
    (r"应届|在校生|实习", 0),
    (r"1年以下", 0.5),
    (r"1[~-–—]3年|1-3年", 2),
    (r"1[~-–—]5年|1-5年", 3),
    (r"3[~-–—]5年|3-5年", 4),
    (r"3[~-–—]7年|3-7年", 5),
    (r"5[~-–—]10年|5-10年", 7.5),
    (r"10年以上|10年及以上|10年+", 10),
    (r"5年以上|5年及以上|5年+", 6),
    (r"3年以上|3年及以上|3年+", 4),
    (r"1年以上|1年及以上|1年+", 1.5),
    (r"经验不限|无经验|无需经验", 0),
]


def map_experience(exp_text: str) -> Optional[float]:
    """将经验要求原文映射为中值年数"""
    if not exp_text or not isinstance(exp_text, str):
        return None
    for pattern, value in EXPERIENCE_MAP:
        if re.search(pattern, exp_text):
            return value
    return None


# ═══════════════════════════════════════
# 学历映射
# ═══════════════════════════════════════

EDUCATION_MAP = [
    (r"博士", 5),
    (r"硕士|研究生", 4),
    (r"本科|学士", 3),
    (r"大专|专科", 2),
    (r"高中|中专|中技", 1),
    (r"学历不限|不限", None),
]


def map_education(edu_text: str) -> Optional[int]:
    """将学历要求映射为 1-5 等级"""
    if not edu_text or not isinstance(edu_text, str):
        return None
    for pattern, level in EDUCATION_MAP:
        if re.search(pattern, edu_text):
            return level
    return None


# ═══════════════════════════════════════
# 行业标准化
# ═══════════════════════════════════════

INDUSTRY_CATEGORIES = {
    "互联网/IT": [
        "互联网", "IT", "软件", "计算机", "科技", "信息", "数据", "人工智能",
        "云计算", "电商", "网络", "游戏", "通信", "物联网", "区块链",
        "信息技术", "软件开发", "互联网+",
    ],
    "金融": [
        "金融", "银行", "证券", "保险", "基金", "投资", "支付", "理财",
        "信托", "期货", "互联网金融",
    ],
    "教育/培训": [
        "教育", "培训", "学校", "学院", "大学", "留学", "幼教", "职业教育",
    ],
    "医疗/健康": [
        "医疗", "医药", "制药", "生物", "健康", "医院", "医疗器械", "卫生",
        "基因", "生物技术",
    ],
    "制造业": [
        "制造", "生产", "工业", "机械", "自动化", "电子", "半导体", "芯片",
        "汽车", "新能源", "工厂",
    ],
    "房地产/建筑": [
        "房地产", "建筑", "物业", "装修", "建材", "工程", "土木", "设计院",
    ],
    "传媒/广告": [
        "传媒", "广告", "媒体", "出版", "公关", "营销", "文化", "娱乐",
        "短视频", "直播", "影视",
    ],
    "消费/生活服务": [
        "零售", "消费", "餐饮", "酒店", "旅游", "物流", "交通", "贸易",
        "家政", "美业", "运动",
    ],
}


def map_industry(industry_raw: str) -> str:
    """将行业原文映射到 8 大标准类别，未覆盖返回 '其他'"""
    if not industry_raw or not isinstance(industry_raw, str):
        return "其他"
    text = industry_raw.lower()
    for category, keywords in INDUSTRY_CATEGORIES.items():
        for kw in keywords:
            if kw.lower() in text:
                return category
    if '已上市' in industry_raw:
        return "民营"
    return industry_raw
