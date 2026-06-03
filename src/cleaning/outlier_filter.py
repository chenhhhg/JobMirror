"""异常值过滤模块：薪资范围校检 + 可选 IQR 方法"""

from typing import List, Any, Tuple
import numpy as np


# ── 硬限制 ───────────────────
MIN_SALARY_K = 2     # 月薪下限 2K
MAX_SALARY_K = 80    # 月薪上限 80K


def filter_by_hard_limit(jobs: List[Any]) -> Tuple[List[Any], int]:
    """
    基于月薪硬限制过滤：salary_min_k 和 salary_max_k 都在 [2K, 80K] 区间内。
    返回 (过滤后的列表, 移除数量)
    """
    filtered = []
    removed = 0

    for job in jobs:
        if hasattr(job, "salary_min_k"):
            min_k = job.salary_min_k
            max_k = job.salary_max_k
        elif isinstance(job, dict):
            min_k = job.get("salary_min_k")
            max_k = job.get("salary_max_k")
        else:
            filtered.append(job)
            continue

        # 薪资为 None 的不参与硬限制过滤（后面会被清洗管道剔除）
        if min_k is None or max_k is None:
            filtered.append(job)
            continue

        if (MIN_SALARY_K <= min_k <= MAX_SALARY_K and
                MIN_SALARY_K <= max_k <= MAX_SALARY_K and
                min_k <= max_k):
            filtered.append(job)
        else:
            removed += 1

    return filtered, removed


def filter_by_iqr(jobs: List[Any], field: str = "salary_min_k",
                  multiplier: float = 1.5) -> Tuple[List[Any], int]:
    """
    使用 IQR 方法剔除极端值。
    只对 salary_min_k 非空的记录过滤。
    """
    values = []
    for job in jobs:
        if hasattr(job, field):
            v = getattr(job, field)
        elif isinstance(job, dict):
            v = job.get(field)
        else:
            v = None
        if v is not None:
            values.append(v)

    if not values:
        return jobs, 0

    arr = np.array(values)
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = q3 - q1
    lower = q1 - multiplier * iqr
    upper = q3 + multiplier * iqr

    filtered = []
    removed = 0
    for job in jobs:
        if hasattr(job, field):
            v = getattr(job, field)
        elif isinstance(job, dict):
            v = job.get(field)
        else:
            v = None

        if v is not None and (v < lower or v > upper):
            removed += 1
        else:
            filtered.append(job)

    print(f"IQR 过滤 ({field}): lower={lower:.1f}, upper={upper:.1f}, 移除 {removed} 条")
    return filtered, removed
