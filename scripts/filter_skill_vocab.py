"""技能词库阶段三：基于真实数据频次过滤 >30"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import json
import pandas as pd
from collections import Counter

df = pd.read_parquet("data/cleaned/cleaned_data.parquet")

c = Counter()
for s in df["skills"]:
    if isinstance(s, str) and s:
        for sk in s.split(";"):
            sk = sk.strip()
            if sk:
                c[sk] += 1

freq_gt_30 = {sk for sk, cnt in c.items() if cnt > 30}
print(f"技能总数: {len(c)}")
print(f"频次>30: {len(freq_gt_30)}")

# 加载原词库
with open("data/skill_vocab.json", "r", encoding="utf-8") as f:
    vocab = json.load(f)

orig_skills = vocab["skills"]
print(f"词库原技能数: {len(orig_skills)}")

# 只保留频次>30 的技能
new_skills = {}
removed = []
for name, info in orig_skills.items():
    if name in freq_gt_30:
        new_skills[name] = info
    else:
        removed.append(name)

vocab["skills"] = new_skills
vocab["version"] = 3

with open("data/skill_vocab.json", "w", encoding="utf-8") as f:
    json.dump(vocab, f, ensure_ascii=False, indent=2)

print(f"保留: {len(new_skills)} 技能")
print(f"移除: {len(removed)} 技能 (频次≤30)")
print(f"移除示例: {removed[:10]}")
print("✅ 词库已更新")
