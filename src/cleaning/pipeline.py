"""清洗管道主流程：组装所有清洗步骤，输入 JSON/CSV 输出 Parquet"""

import os
import json
import pandas as pd
from typing import List

from src.adapter.models import StandardJob
from src.cleaning.salary_parser import parse_salary
from src.cleaning.mapper import map_experience, map_education, map_industry
from src.cleaning.skill_extractor import SkillExtractor
from src.cleaning.deduplicator import deduplicate
from src.cleaning.outlier_filter import filter_by_hard_limit
from src.cleaning.city_normalizer import normalize_city


class CleaningPipeline:
    """数据清洗管道"""

    def __init__(self, vocab_path: str = "data/skill_vocab.json"):
        self.skill_extractor = SkillExtractor(vocab_path)

    def run(self,
            jobs: List[StandardJob],
            output_dir: str = "data/cleaned",
            apply_iqr: bool = False) -> pd.DataFrame:
        """
        执行完整清洗流程

        Args:
            jobs: StandardJob 列表
            output_dir: Parquet 输出目录
            apply_iqr: 是否应用 IQR 过滤（默认只用硬限制）

        Returns:
            清洗后的 DataFrame
        """
        initial_count = len(jobs)
        print(f"=== 清洗管道启动 === 输入: {initial_count} 条")

        # ── 步骤1: 薪资解析 ──
        print("[1/6] 解析薪资...")
        for job in jobs:
            min_k, max_k = parse_salary(job.salary_raw)
            job.salary_min_k = min_k
            job.salary_max_k = max_k
        # 剔除薪资无法解析的
        jobs = [j for j in jobs if j.salary_min_k is not None and j.salary_max_k is not None]
        print(f"  → 薪资解析后: {len(jobs)} 条（移除 {initial_count - len(jobs)} 条无法解析的）")

        # ── 步骤2: 城市标准化 ──
        print("[2/7] 城市字段标准化...")
        before = len(set(j.city for j in jobs))
        for job in jobs:
            job.city = normalize_city(job.city)
        after = len(set(j.city for j in jobs))
        print(f"  → 城市从 {before} 种标准化为 {after} 种")

        # ── 步骤3: 经验 & 学历映射 ──
        print("[3/7] 映射经验与学历...")
        for job in jobs:
            job.experience_years = map_experience(job.experience)
            job.education_level = map_education(job.education)
            job.industry = map_industry(job.industry_raw)

        # ── 步骤4: 技能提取 ──
        print("[4/7] 提取技能标签...")
        for job in jobs:
            job.skills = self.skill_extractor.extract_from_job(
                job.title, job.job_description
            )

        # ── 步骤5: 去重 ──
        print("[5/7] 去重...")
        pre_dedup = len(jobs)
        jobs = deduplicate(jobs)
        print(f"  → 去重后: {len(jobs)} 条（移除 {pre_dedup - len(jobs)} 条）")

        # ── 步骤6: 异常值过滤 ──
        print("[6/7] 异常值过滤...")
        jobs, hard_removed = filter_by_hard_limit(jobs)
        print(f"  → 硬限制过滤后: {len(jobs)} 条（移除 {hard_removed} 条）")

        if apply_iqr:
            from src.cleaning.outlier_filter import filter_by_iqr
            jobs, iqr_removed = filter_by_iqr(jobs)
            print(f"  → IQR 过滤后: {len(jobs)} 条（移除 {iqr_removed} 条）")

        # ── 步骤7: 转为 DataFrame 并输出 ──
        print("[7/7] 导出 Parquet...")
        df = self._to_dataframe(jobs)

        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, "cleaned_data.parquet")
        df.to_parquet(output_path, index=False)

        if not df.empty:
            partitioned_dir = os.path.join(output_dir, "partitioned")
            df.to_parquet(partitioned_dir, partition_cols=["city", "industry"])

        print(f"\n=== 清洗完成 ===")
        print(f"  输入: {initial_count} 条")
        print(f"  输出: {len(df)} 条（移除 {initial_count - len(df)} 条）")
        print(f"  Parquet: {output_path}")
        if not df.empty:
            print(f"  分区存储: {partitioned_dir}")
        print(f"  缺失率: {self._missing_rate(df):.2f}%")

        return df

    def _to_dataframe(self, jobs: List[StandardJob]) -> pd.DataFrame:
        """将 StandardJob 列表转换为 DataFrame"""
        records = []
        for job in jobs:
            d = job.to_dict()
            d["skills"] = ";".join(d["skills"]) if d["skills"] else ""
            # 元字段空值填充
            if pd.isna(d.get("source_url")) or not d.get("source_url"):
                d["source_url"] = ""
            records.append(d)
        df = pd.DataFrame(records)
        # source_url 和 district 空串不视为缺失
        for col in ["source_url", "district"]:
            if col in df.columns:
                df[col] = df[col].fillna("")
        return df

    @staticmethod
    def _missing_rate(df: pd.DataFrame) -> float:
        """计算字段缺失率（排除全部为空的 sku 字段）"""
        total_cells = df.size
        missing = df.isnull().sum().sum()
        return round(missing / total_cells * 100, 2)


def run_pipeline_from_csv(csv_path: str = "data/mock/mock_data.csv",
                           output_dir: str = "data/cleaned",
                           vocab_path: str = "data/skill_vocab.json",
                           apply_iqr: bool = False) -> pd.DataFrame:
    """从 CSV 读取模拟数据并执行清洗"""
    df = pd.read_csv(csv_path)
    jobs = []
    for _, row in df.iterrows():
        skills = row.get("skills", "")
        if isinstance(skills, str) and skills.strip():
            skill_list = [s.strip() for s in skills.split(";") if s.strip()]
        else:
            skill_list = []

        job = StandardJob(
            title=row.get("title", ""),
            company=row.get("company", ""),
            city=row.get("city", ""),
            district=row.get("district", ""),
            source=row.get("source", ""),
            source_url=row.get("source_url", ""),
            salary_raw=row.get("salary_raw", ""),
            salary_min_k=row.get("salary_min_k"),
            salary_max_k=row.get("salary_max_k"),
            industry=row.get("industry", ""),
            industry_raw=row.get("industry_raw", ""),
            company_size=row.get("company_size", ""),
            funding_stage=row.get("funding_stage", ""),
            experience=row.get("experience", ""),
            experience_years=row.get("experience_years"),
            education=row.get("education", ""),
            education_level=row.get("education_level"),
            job_description=row.get("job_description", ""),
            skills=skill_list,
            publish_date=row.get("publish_date", ""),
        )
        jobs.append(job)

    pipeline = CleaningPipeline(vocab_path)
    return pipeline.run(jobs, output_dir, apply_iqr)


def run_pipeline_from_adapted(adapted_dir: str = "data/adapted",
                                output_dir: str = "data/cleaned",
                                vocab_path: str = "data/skill_vocab.json",
                                apply_iqr: bool = False) -> pd.DataFrame:
    """从合并后的 adapted JSON 文件读取并执行清洗

    读取 data/adapted/*.json，反序列化为 StandardJob 后执行完整清洗管道。
    """
    if not os.path.isdir(adapted_dir):
        raise FileNotFoundError(f"adapted 目录不存在: {adapted_dir}")

    json_files = sorted([
        f for f in os.listdir(adapted_dir)
        if f.endswith(".json")
    ])

    if not json_files:
        raise FileNotFoundError(f"adapted 目录下没有 JSON 文件: {adapted_dir}")

    all_jobs: List[StandardJob] = []
    for fname in json_files:
        fpath = os.path.join(adapted_dir, fname)
        print(f"加载合并数据: {fname}...")
        with open(fpath, "r", encoding="utf-8") as f:
            raw_list = json.load(f)
        jobs = [StandardJob.from_dict(item) for item in raw_list]
        all_jobs.extend(jobs)
        print(f"  → {fname}: {len(jobs)} 条 (累计 {len(all_jobs)} 条)")

    print(f"\n共加载 {len(all_jobs)} 条数据，来源: {len(json_files)} 个文件")

    pipeline = CleaningPipeline(vocab_path)
    return pipeline.run(all_jobs, output_dir, apply_iqr)


if __name__ == "__main__":
    output_dir = os.environ.get("OUTPUT_DIR", "data/cleaned")
    adapted_dir = os.environ.get("ADAPTED_DIR", "data/adapted")
    
    # 如果有 adapted JSON 则使用，否则 fallback 到 CSV mock
    if os.path.isdir(adapted_dir) and any(f.endswith(".json") for f in os.listdir(adapted_dir)):
        run_pipeline_from_adapted(adapted_dir, output_dir)
    else:
        csv_path = os.environ.get("CSV_PATH", "data/mock/mock_data.csv")
        run_pipeline_from_csv(csv_path, output_dir)
