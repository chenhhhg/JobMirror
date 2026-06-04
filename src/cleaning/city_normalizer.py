"""城市字段标准化 — 将 '西安·长安区' 标准化为 '西安'"""

# 目标城市白名单（15 城市 + 额外省会/直辖市）
TARGET_CITIES = {
    "北京", "上海", "广州", "深圳",
    "杭州", "成都", "武汉", "南京", "西安",
    "长沙", "天津", "重庆", "苏州", "郑州", "东莞",
}

# 额外省会/计划单列市（用于泛化城市识别）
KNOWN_CITIES = TARGET_CITIES | {
    "合肥", "昆明", "太原", "石家庄", "福州",
    "南昌", "济南", "哈尔滨", "长春", "沈阳",
    "呼和浩特", "乌鲁木齐", "兰州", "西宁", "银川",
    "拉萨", "南宁", "海口", "贵阳",
    "宁波", "厦门", "青岛", "大连",
}


def normalize_city(city_raw: str) -> str:
    """将城市字段标准化

    - '西安·长安区' → '西安'
    - '西安' → '西安'
    - '' → '未知'
    - 不在白名单的城市 → 城市名（取前缀）, 目标城市外保留原样
    """
    if not city_raw or not city_raw.strip():
        return "未知"

    city = city_raw.strip()
    # 去掉 · 或 - 后的区/县后缀
    for sep in ("·", "-"):
        if sep in city:
            city = city.split(sep)[0].strip()

    # 如果结果在白名单中，直接返回
    if city in TARGET_CITIES:
        return city

    # 已知城市（但非目标15城）→ 归为"其他"
    if city in KNOWN_CITIES:
        return "其他"

    # 未知城市名 → 归为"其他"
    return "其他"
