"""技能提取模块：基于 skill_vocab.json 词库 + jieba 分词提取技能标签"""

import json
import os
import re
from typing import Set, List, Optional

import jieba


def _load_vocab(vocab_path: str = "data/skill_vocab.json") -> dict:
    """加载技能词库"""
    # 尝试多个路径
    candidates = [
        vocab_path,
        os.path.join(os.path.dirname(__file__), "..", "..", "data", "skill_vocab.json"),
        os.path.join(os.getcwd(), "data", "skill_vocab.json"),
    ]
    for path in candidates:
        norm = os.path.normpath(path)
        if os.path.exists(norm):
            with open(norm, "r", encoding="utf-8") as f:
                return json.load(f)
    return {"skills": {}}


class SkillExtractor:
    """技能提取器"""

    def __init__(self, vocab_path: str = "data/skill_vocab.json"):
        self.vocab = _load_vocab(vocab_path)
        self.skills_data = self.vocab.get("skills", {})

        # 构建查找表：技能名 -> 标准名，同义词 -> 标准名
        self.name_to_standard = {}
        for standard_name, info in self.skills_data.items():
            self.name_to_standard[standard_name.lower()] = standard_name
            for syn in info.get("synonyms", []):
                self.name_to_standard[syn.lower()] = standard_name

        # 将技能词加入 jieba 词典以提高分词准确率
        for name in self.skills_data:
            jieba.add_word(name, freq=10, tag="sk")
            for syn in self.skills_data[name].get("synonyms", []):
                jieba.add_word(syn, freq=8, tag="sk")

    def extract(self, text: str) -> List[str]:
        """从文本中提取技能标签，返回标准化后的技能名列表（去重）"""
        if not text or not isinstance(text, str):
            return []

        found: Set[str] = set()
        text_lower = text.lower()

        # 方法1：直接匹配（优先，因为技能名可能含空格/特殊字符）
        for raw_name, standard_name in self.name_to_standard.items():
            if raw_name in text_lower:
                found.add(standard_name)

        # 方法2：jieba 分词后匹配
        words = jieba.lcut(text)
        for word in words:
            wl = word.lower().strip()
            if wl in self.name_to_standard:
                found.add(self.name_to_standard[wl])

        return sorted(found)

    def extract_from_job(self, title: str, description: str) -> List[str]:
        """从职位标题+描述中提取技能"""
        combined = f"{title} {description}" if description else title
        return self.extract(combined)

    def get_skill_count(self) -> int:
        """返回词库中技能词总数"""
        return len(self.skills_data)


if __name__ == "__main__":
    extractor = SkillExtractor()
    print(f"词库技能数: {extractor.get_skill_count()}")
    test = "Java开发工程师，熟悉Spring Boot、MySQL、Redis、Kubernetes"
    print(f"提取结果: {extractor.extract(test)}")
