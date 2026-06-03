"""去重模块：基于职位标题 + 公司名 + 城市 三元组去重，保留最新发布的一条"""

from typing import List, Dict, Any
from datetime import datetime


def deduplicate(jobs: List[Any]) -> List[Any]:
    """
    基于 (title, company, city) 三元组去重，保留 publish_date 最新的记录。
    支持 StandardJob dataclass 和 dict 两种输入。
    """
    seen: Dict[tuple, Any] = {}

    for job in jobs:
        if hasattr(job, "title"):
            key = (job.title, job.company, job.city)
            date_str = job.publish_date or ""
        elif isinstance(job, dict):
            key = (job.get("title", ""), job.get("company", ""), job.get("city", ""))
            date_str = job.get("publish_date", "") or ""
        else:
            continue

        # 将日期转为可比较对象
        date_val = _parse_date(date_str)

        if key in seen:
            existing_date = _parse_date(seen[key][0])
            if date_val > existing_date:
                seen[key] = (date_str, job)
        else:
            seen[key] = (date_str, job)

    # 提取去重后的记录
    result = [item[1] for item in seen.values()]
    removed = len(jobs) - len(result)
    if removed > 0:
        print(f"去重完成: 移除 {removed} 条重复记录，剩余 {len(result)} 条")
    return result


def _parse_date(date_str: str) -> datetime:
    """尝试多种格式解析日期"""
    if not date_str:
        return datetime.min
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(date_str, fmt)
        except (ValueError, TypeError):
            continue
    return datetime.min
