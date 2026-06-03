"""爬虫运行脚本：驱动双数据源并行采集"""

import os
import sys
import json
import time
from datetime import datetime
from typing import List

# 确保能找到 src 模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.crawler.wuyou import WuyouCrawler
from src.crawler.zhipin import ZhipinCrawler
from src.adapter.wuyou_adapter import WuyouAdapter
from src.adapter.zhipin_adapter import ZhipinAdapter
from src.adapter.models import StandardJob


# ── 搜索配置 ───────────────────
KEYWORDS = [
    "Python", "Java", "前端", "后端", "算法",
    "产品经理", "数据分析", "运维", "测试", "UI设计",
]

# 15个目标城市（一线+新一线）
CITIES = [
    "北京", "上海", "广州", "深圳",
    "杭州", "成都", "武汉", "南京", "西安",
    "长沙", "天津", "重庆", "苏州", "郑州", "东莞",
]

PAGES_PER_KEYWORD = 5       # 每个关键词每城市爬取页数
INTER_CITY_DELAY = 10        # 切换城市等待（秒）


def save_raw_data(jobs: List[dict], source: str):
    """保存原始数据为 JSON"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = os.path.join("data", "raw")
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, f"{source}_{timestamp}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)
    print(f"  💾 原始数据已保存: {filepath} ({len(jobs)} 条)")
    return filepath


def load_and_adapt(filepath: str, adapter) -> List[StandardJob]:
    """加载原始数据并适配为 StandardJob"""
    with open(filepath, "r", encoding="utf-8") as f:
        raw_list = json.load(f)
    return [adapter.adapt(item) for item in raw_list]


def run_wuyou():
    """运行前程无忧爬虫"""
    print("\n" + "=" * 60)
    print("  前程无忧爬虫启动")
    print("=" * 60)

    crawler = WuyouCrawler(delay=1)
    adapter = WuyouAdapter()
    all_adapted = []

    try:
        for city in CITIES:
            for keyword in KEYWORDS:
                print(f"\n📍 [{city}] 搜索 '{keyword}'...")
                try:
                    jobs = crawler.crawl(keyword, city, max_pages=PAGES_PER_KEYWORD)
                    if jobs:
                        adapted = [adapter.adapt(j) for j in jobs]
                        all_adapted.extend(adapted)
                        print(f"  ✅ 适配完成: {len(adapted)} 条")
                    # 切换关键词的间隔
                    time.sleep(5)
                except Exception as e:
                    print(f"  ❌ 抓取失败: {e}")
                    continue

            # 切换城市间隔
            time.sleep(INTER_CITY_DELAY)

        # 保存适配后数据
        if all_adapted:
            save_path = save_raw_data(
                [j.to_dict() for j in all_adapted], "wuyou_adapted"
            )
            print(f"\n🎯 前程无忧总计适配: {len(all_adapted)} 条")
            return save_path
    except Exception as e:
        print(f"\n❌ 前程无忧爬虫异常: {e}")

    return None


def run_zhipin():
    """运行 BOSS 直聘爬虫"""
    print("\n" + "=" * 60)
    print("  BOSS直聘爬虫启动")
    print("=" * 60)

    crawler = ZhipinCrawler(delay=6)
    adapter = ZhipinAdapter()
    all_adapted = []

    try:
        for city in CITIES:
            # BOSS 限制较严，每城市只抓取少量
            keywords_sample = KEYWORDS[:3]
            for keyword in keywords_sample:
                print(f"\n📍 [{city}] 搜索 '{keyword}'...")
                try:
                    jobs = crawler.crawl(keyword, city, max_pages=2)
                    if jobs:
                        adapted = [adapter.adapt(j) for j in jobs]
                        all_adapted.extend(adapted)
                        print(f"  ✅ 适配完成: {len(adapted)} 条")
                    time.sleep(8)  # BOSS 请求间隔更长
                except Exception as e:
                    print(f"  ❌ 抓取失败: {e}")
                    continue

            time.sleep(INTER_CITY_DELAY)

        if all_adapted:
            save_path = save_raw_data(
                [j.to_dict() for j in all_adapted], "zhipin_adapted"
            )
            print(f"\n🎯 BOSS直聘总计适配: {len(all_adapted)} 条")
            return save_path
    except Exception as e:
        print(f"\n❌ BOSS直聘爬虫异常: {e}")

    return None


def main():
    """主入口：顺序执行两个爬虫"""
    print("=" * 60)
    print("  职镜 - 数据采集系统")
    print(f"  启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    # 先跑前程无忧（主入口，数据量大）
    wuyou_path = run_wuyou()
    # wuyou_path = []

    # 再跑 BOSS 直聘（备选，补充数据）
    zhipin_path = run_zhipin()

    print("\n" + "=" * 60)
    print("  采集完成")
    if wuyou_path:
        print(f"  ✅ 前程无忧: {wuyou_path}")
    if zhipin_path:
        print(f"  ✅ BOSS直聘: {zhipin_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
