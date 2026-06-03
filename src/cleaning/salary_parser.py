"""薪资解析模块：将薪资原文统一转换为月薪下限/上限（K）"""

import re
from typing import Tuple, Optional


# ── 正则模式 ───────────────────
# 模式1: "15K-25K" / "15k-25k" / "15K-25K·14薪"
PATTERN_K_K = re.compile(r"(\d+\.?\d*)\s*[kK]\s*[-–—至到]\s*(\d+\.?\d*)\s*[kK]")

# 模式2: "10K" 单值
PATTERN_K_SINGLE = re.compile(r"(\d+\.?\d*)\s*[kK]")

# 模式3: "1.5万-2.5万/月"
PATTERN_W_MONTH = re.compile(r"(\d+\.?\d*)\s*万\s*[-–—至到]\s*(\d+\.?\d*)\s*万.*月")

# 模式4: "15万-25万/年"
PATTERN_W_YEAR = re.compile(r"(\d+\.?\d*)\s*万\s*[-–—至到]\s*(\d+\.?\d*)\s*万.*年")

# 模式5: "面议"
PATTERN_NEGOTIABLE = re.compile(r"面议|面谈|薪资面议")

# 模式6: "15000-25000元/月"
PATTERN_YUAN_MONTH = re.compile(r"(\d+)\s*[-–—至到]\s*(\d+)\s*元.*月")

# 模式7: "15-25万"
PATTERN_W_RANGE = re.compile(r"(\d+\.?\d*)\s*[-–—至到]\s*(\d+\.?\d*)\s*万")

# 模式8: "千/月" 单值类型
PATTERN_QIAN_MONTH = re.compile(r"(\d+\.?\d*)\s*千.*月")


def parse_salary(salary_raw: str) -> Tuple[Optional[float], Optional[float]]:
    """
    解析薪资原文，返回 (月薪下限K, 月薪上限K)
    无法解析返回 (None, None)
    """
    if not salary_raw or not isinstance(salary_raw, str):
        return None, None

    salary_raw = salary_raw.strip()

    # 面议
    if PATTERN_NEGOTIABLE.search(salary_raw):
        return None, None

    # "15K-25K"
    m = PATTERN_K_K.search(salary_raw)
    if m:
        return float(m.group(1)), float(m.group(2))

    # "1.5万-2.5万/月"
    m = PATTERN_W_MONTH.search(salary_raw)
    if m:
        return float(m.group(1)) * 10, float(m.group(2)) * 10

    # "15万-25万/年"
    m = PATTERN_W_YEAR.search(salary_raw)
    if m:
        return round(float(m.group(1)) * 10 / 12, 1), round(float(m.group(2)) * 10 / 12, 1)

    # "15000-25000元/月"
    m = PATTERN_YUAN_MONTH.search(salary_raw)
    if m:
        return round(float(m.group(1)) / 1000, 1), round(float(m.group(2)) / 1000, 1)

    # "15-25万"
    m = PATTERN_W_RANGE.search(salary_raw)
    if m:
        return round(float(m.group(1)) * 10 / 12, 1), round(float(m.group(2)) * 10 / 12, 1)

    # "10K" 单值
    m = PATTERN_K_SINGLE.search(salary_raw)
    if m:
        val = float(m.group(1))
        return val, val

    # "5千/月"
    m = PATTERN_QIAN_MONTH.search(salary_raw)
    if m:
        val = float(m.group(1))
        return val, val

    return None, None


def batch_parse(jobs: list) -> list:
    """批量解析，返回 (salary_min_k, salary_max_k) 列表"""
    results = []
    for job in jobs:
        raw = ""
        if hasattr(job, "salary_raw"):
            raw = job.salary_raw
        elif isinstance(job, dict):
            raw = job.get("salary_raw", "")
        results.append(parse_salary(raw))
    return results
