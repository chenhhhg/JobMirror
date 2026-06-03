"""爬虫运行脚本 — 城市级并发 + 细粒度写入 + 完整日志

用法:
  python scripts/run_crawler.py                         # 默认：爬 BOSS + 合并
  python scripts/run_crawler.py --source all             # 爬全部来源
  python scripts/run_crawler.py --workers 5              # 5 个城市并发
  python scripts/run_crawler.py --cities 北京 上海 深圳   # 仅指定城市
  python scripts/run_crawler.py --merge-only             # 仅合并已有碎片文件
  python scripts/run_crawler.py --no-merge               # 只爬不合并
"""

import os
import sys
import json
import time
import logging
import argparse
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional

# 确保能找到 src 模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.adapter.models import StandardJob

# ═══════════════════════════════════════
# 全局配置
# ═══════════════════════════════════════

KEYWORDS = [
    "Python", "Java", "前端", "后端", "算法",
    "产品经理", "数据分析", "运维", "测试", "UI设计",
]

CITIES = [
    "北京", "上海", "广州", "深圳",
    "杭州", "成都", "武汉", "南京", "西安",
    "长沙", "天津", "重庆", "苏州", "郑州", "东莞",
]

PAGES_PER_KEYWORD = 5          # 每个关键词每城市爬取页数
INTER_CITY_DELAY = 10          # 切换城市等待（秒，仅串行模式生效）

RAW_BASE = os.path.join("data", "raw")   # data/raw/{source}/{city}/
MERGED_DIR = os.path.join("data", "adapted")


# ═══════════════════════════════════════
# 日志系统
# ═══════════════════════════════════════

class TqdmLoggingHandler(logging.Handler):
    """兼容 tqdm 进度条的日志处理器：日志输出到 tqdm.write 避免破坏进度条"""

    def __init__(self, level=logging.NOTSET):
        super().__init__(level)
        # 延迟导入，避免 tqdm 成为硬依赖
        self._tqdm_write = None

    def emit(self, record):
        try:
            from tqdm import tqdm
            msg = self.format(record)
            tqdm.write(msg)
        except ImportError:
            # 无 tqdm 时回退 stderr
            print(self.format(record), file=sys.stderr)


def setup_logging(source: str, log_level: str = "INFO") -> logging.Logger:
    """配置双通道日志：文件（完整 DEBUG）+ 控制台（INFO + tqdm 兼容）

    Returns:
        日志文件路径
    """
    logger = logging.getLogger("crawler")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    # ── 文件日志（全量 DEBUG） ──
    log_dir = os.path.join("data", "logs")
    os.makedirs(log_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(log_dir, f"crawl_{source}_{timestamp}.log")
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-5s | %(threadName)-12s | %(message)s",
        datefmt="%H:%M:%S",
    ))
    logger.addHandler(fh)

    # ── 控制台日志（INFO 以上，兼容 tqdm） ──
    ch = TqdmLoggingHandler()
    ch.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    ch.setFormatter(logging.Formatter(
        "%(asctime)s | %(message)s",
        datefmt="%H:%M:%S",
    ))
    logger.addHandler(ch)

    logger.info("=" * 60)
    logger.info(f"日志文件: {log_file}")
    logger.info("=" * 60)

    return logger, log_file


# ═══════════════════════════════════════
# 文件 IO
# ═══════════════════════════════════════

def save_keyword_result(jobs: List[dict], source: str, city: str, keyword: str):
    """以城市/关键词为粒度保存原始数据 → data/raw/{source}/{city}/{keyword}.json"""
    city_dir = os.path.join(RAW_BASE, source, _safe_filename(city))
    os.makedirs(city_dir, exist_ok=True)
    filepath = os.path.join(city_dir, f"{_safe_filename(keyword)}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)
    return filepath


def _safe_filename(s: str) -> str:
    """将字符串转为安全的文件名"""
    unsafe = r'<>:"/\|?*'
    for c in unsafe:
        s = s.replace(c, "_")
    return s.strip().replace(" ", "_")


def load_all_fragments(source: str) -> List[dict]:
    """加载某个来源的所有碎片文件，返回合并后的原始数据列表"""
    source_dir = os.path.join(RAW_BASE, source)
    if not os.path.isdir(source_dir):
        return []
    all_jobs = []
    for city_name in os.listdir(source_dir):
        city_dir = os.path.join(source_dir, city_name)
        if not os.path.isdir(city_dir):
            continue
        for fname in sorted(os.listdir(city_dir)):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(city_dir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    jobs = json.load(f)
                if isinstance(jobs, list):
                    all_jobs.extend(jobs)
            except Exception as e:
                logger = logging.getLogger("crawler")
                logger.warning(f"读取碎片文件失败 {fpath}: {e}")
    return all_jobs


def run_merge(source: str, logger: logging.Logger, adapter) -> Optional[str]:
    """合并某个来源所有碎片文件，去重后输出 merged JSON"""
    logger.info(f"🔄 开始合并 {source} 碎片文件...")

    raw_jobs = load_all_fragments(source)
    if not raw_jobs:
        logger.warning(f"⚠ 没有找到 {source} 的碎片文件，跳过合并")
        return None

    logger.info(f"  加载碎片: {len(raw_jobs)} 条原始数据")

    # 适配为 StandardJob
    adapted = []
    failed = 0
    for item in raw_jobs:
        try:
            adapted.append(adapter.adapt(item))
        except Exception as e:
            failed += 1
            logger.debug(f"  适配失败: {e}")

    if failed:
        logger.info(f"  适配失败 {failed} 条（已记录到 DEBUG 日志）")

    # 全局去重（基于 title + company + city + salary_raw）
    seen = set()
    unique = []
    for j in adapted:
        key = (j.title, j.company, j.city, j.salary_raw)
        if key not in seen:
            seen.add(key)
            unique.append(j)

    logger.info(f"  适配成功: {len(adapted)}, 去重后: {len(unique)} 条")

    # 输出合并文件
    os.makedirs(MERGED_DIR, exist_ok=True)
    output_path = os.path.join(MERGED_DIR, f"{source}_adapted.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            [j.to_dict() for j in unique],
            f, ensure_ascii=False, indent=2,
        )

    logger.info(f"✅ 合并完成: {output_path} ({len(unique)} 条)")
    return output_path


# ═══════════════════════════════════════
# 城市级爬虫工作函数
# ═══════════════════════════════════════

def crawl_city(source: str, city: str, keywords: List[str],
               pages: int, delay: float, logger: logging.Logger) -> dict:
    """单个城市所有关键词的爬取任务（跑在同一线程）

    Returns:
        {keyword: count} 统计字典
    """
    logger.info(f"📍 [{source}] [{city}] 开始爬取 {len(keywords)} 个关键词")

    if source == "wuyou":
        from src.crawler.wuyou import WuyouCrawler
        from src.adapter.wuyou_adapter import WuyouAdapter
        crawler = WuyouCrawler(delay=delay)
        adapter = WuyouAdapter()
    elif source == "zhipin":
        from src.crawler.zhipin import ZhipinCrawler
        from src.adapter.zhipin_adapter import ZhipinAdapter
        crawler = ZhipinCrawler(delay=delay)
        adapter = ZhipinAdapter()
    else:
        logger.error(f"未知来源: {source}")
        return {}

    stats = {}
    for keyword in keywords:
        kw_start = time.time()
        logger.info(f"  🔍 [{city}] 搜索 '{keyword}'...")
        try:
            raw_jobs = crawler.crawl(keyword, city, max_pages=pages)
            if not raw_jobs:
                logger.info(f"  ⏭️ [{city}] '{keyword}' 无数据")
                stats[keyword] = 0
                continue

            # 适配
            adapted = []
            for j in raw_jobs:
                try:
                    adapted.append(adapter.adapt(j))
                except Exception as e:
                    logger.debug(f"  [{city}] '{keyword}' 适配单条失败: {e}")

            if not adapted:
                logger.info(f"  ⏭️ [{city}] '{keyword}' 适配后为空")
                stats[keyword] = 0
                continue

            # 关键词级去重
            seen = set()
            unique = []
            for a in adapted:
                key = (a.title, a.company, a.salary_raw)
                if key not in seen:
                    seen.add(key)
                    unique.append(a)

            # 写碎片文件
            dict_list = [j.to_dict() for j in unique]
            filepath = save_keyword_result(dict_list, source, city, keyword)
            elapsed = time.time() - kw_start
            logger.info(f"  ✅ [{city}] '{keyword}' → {len(unique)} 条 ({elapsed:.0f}s) → {filepath}")
            stats[keyword] = len(unique)

            # 来源内部防反爬间隔
            time.sleep(delay)

        except Exception as e:
            logger.error(f"  ❌ [{city}] '{keyword}' 异常: {e}", exc_info=True)
            stats[keyword] = -1
            continue

    total = sum(v for v in stats.values() if v > 0)
    logger.info(f"📍 [{source}] [{city}] 完成, 总计 {total} 条")
    return stats


# ═══════════════════════════════════════
# CLI
# ═══════════════════════════════════════

def parse_args():
    parser = argparse.ArgumentParser(
        description="职镜 - 数据采集系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  %(prog)s                              # 默认：爬 BOSS + 合并\n"
            "  %(prog)s --source all                 # 爬全部来源\n"
            "  %(prog)s --source wuyou --workers 5   # 爬前程无忧，5并发\n"
            "  %(prog)s --cities 北京 上海 深圳       # 仅指定城市\n"
            "  %(prog)s --merge-only                 # 仅合并已有碎片\n"
            "  %(prog)s --no-merge                   # 只爬不合并\n"
        ),
    )
    parser.add_argument(
        "--source", choices=["wuyou", "zhipin", "all"], default="zhipin",
        help="爬虫来源 (默认: zhipin, 因 wuyou 反爬严格)",
    )
    parser.add_argument(
        "--workers", type=int, default=3, choices=range(1, 6),
        help="城市级并发数 (1-5, 默认 3)",
    )
    parser.add_argument(
        "--cities", nargs="*",
        help="指定城市列表，不传则爬所有城市",
    )
    parser.add_argument(
        "--keywords", nargs="*",
        help="指定关键词列表，不传则爬所有关键词",
    )
    parser.add_argument(
        "--pages", type=int, default=5,
        help="每个关键词每城市爬取页数 (默认 5)",
    )
    parser.add_argument(
        "--delay", type=float, default=5.0,
        help="请求间隔秒数 (默认 5.0)",
    )
    parser.add_argument(
        "--no-merge", action="store_true",
        help="爬取后不合并碎片文件",
    )
    parser.add_argument(
        "--merge-only", action="store_true",
        help="仅合并已有碎片文件，不爬取",
    )
    parser.add_argument(
        "--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING"],
        help="控制台日志级别 (默认 INFO)",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    # ── 日志 ──
    sources = ["wuyou", "zhipin"] if args.source == "all" else [args.source]

    # 合并模式用第一个来源名打日志
    log_source = "+".join(sources) if args.source == "all" else args.source
    logger, log_file = setup_logging(log_source, args.log_level)

    # ── 日志中记录启动信息 ──
    logger.info("职镜 - 数据采集系统")
    logger.info(f"来源: {args.source} | 并发数: {args.workers} | 页数: {args.pages} | 间隔: {args.delay}s")
    logger.info(f"城市: {args.cities or '(全部)'} | 关键词: {args.keywords or '(全部)'}")

    # ── 仅合并模式 ──
    if args.merge_only:
        logger.info(">>> 仅合并模式 <<<")
        for source in sources:
            adapter = _get_adapter(source)
            if adapter:
                run_merge(source, logger, adapter)
        logger.info("合并完成")
        return

    # ── 准备城市和关键词列表 ──
    cities_to_crawl = args.cities or CITIES
    keywords_to_crawl = args.keywords or KEYWORDS

    # ── 阶段一：并发爬取 ──
    for source in sources:
        logger.info(f"\n{'='*60}")
        logger.info(f"阶段一: 爬取 {source}")
        logger.info(f"{'='*60}")

        # BOSS 限制更严，自动降低参数
        if source == "zhipin":
            actual_pages = min(args.pages, 2)
            actual_delay = max(args.delay, 8.0)
            zhipin_kw = keywords_to_crawl[:5] if len(keywords_to_crawl) > 5 else keywords_to_crawl
            logger.info(f"BOSS直聘使用保守配置: 页数={actual_pages}, 间隔={actual_delay}s, 关键词={len(zhipin_kw)}个")
        else:
            actual_pages = args.pages
            actual_delay = args.delay
            zhipin_kw = keywords_to_crawl

        actual_kw = zhipin_kw if source == "zhipin" else keywords_to_crawl

        all_stats = {}
        failed_cities = 0

        with ThreadPoolExecutor(
            max_workers=args.workers,
            thread_name_prefix=f"city_{source}",
        ) as executor:
            future_map = {
                executor.submit(
                    crawl_city, source, city, actual_kw,
                    actual_pages, actual_delay, logger,
                ): city
                for city in cities_to_crawl
            }

            # 通过 as_completed 配合 tqdm 显示进度
            from tqdm import tqdm
            for future in tqdm(
                as_completed(future_map),
                total=len(future_map),
                desc=f"{source} 城市进度",
                unit="城",
                ncols=80,
                leave=True,
            ):
                city = future_map[future]
                try:
                    stats = future.result()
                    all_stats[city] = stats
                    city_total = sum(v for v in stats.values() if v > 0)
                    if city_total == 0:
                        failed_cities += 1
                except Exception as e:
                    logger.error(f"❌ [{source}] [{city}] 任务异常: {e}", exc_info=True)
                    all_stats[city] = {}
                    failed_cities += 1

        # 汇总
        grand_total = sum(
            v for s in all_stats.values() for v in s.values() if v > 0
        )
        logger.info(f"\n{'='*60}")
        logger.info(f"爬取完成: {source}")
        logger.info(f"  城市: {len(cities_to_crawl)}, 失败: {failed_cities}")
        logger.info(f"  总计: {grand_total} 条")
        logger.info(f"  碎片目录: {os.path.join(RAW_BASE, source)}")
        logger.info(f"{'='*60}")

    # ── 阶段二：合并 ──
    if not args.no_merge:
        logger.info(f"\n{'='*60}")
        logger.info("阶段二: 合并碎片文件")
        logger.info(f"{'='*60}")

        for source in sources:
            adapter = _get_adapter(source)
            if adapter:
                run_merge(source, logger, adapter)

        logger.info("\n所有任务完成")
    else:
        logger.info("\n爬取完成（已跳过合并）")

    logger.info(f"完整日志: {log_file}")


def _get_adapter(source: str):
    """延迟导入适配器"""
    if source == "wuyou":
        from src.adapter.wuyou_adapter import WuyouAdapter
        return WuyouAdapter()
    elif source == "zhipin":
        from src.adapter.zhipin_adapter import ZhipinAdapter
        return ZhipinAdapter()
    return None


if __name__ == "__main__":
    main()
