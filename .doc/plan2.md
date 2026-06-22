# 职镜（JobMirror）第二阶段计划 — 数据驱动全链路打通

> 状态：2026-06-04 | Step 1~3 ✅ 已完成

---

## 一、当前状态总览

```
爬虫(wuyou) → 10,262 条 → data/adapted/wuyou_adapted.json (24MB)
                                                      ↓
                                   清洗管道 pipeline.py
                                   ✅ 薪资解析修复（千/万/天单位）
                                   ✅ 城市标准化 city_normalizer（276种→16种）
                                   ✅ 技能提取 / 去重 / 异常过滤
                                                      ↓
                                          data/cleaned/cleaned_data.parquet ✅
                                          9,528 条真实 wuyou 数据
                                                      ↓
                                          QueryEngine (DuckDB)
                                          ✅ 9528 条，16 城市
                                                      ↓
                                          API / Frontend
                                          ✅ 所有路由返回真实数据
                                          ✅ Evaluate 统计降级方案
                                          ✅ Streamlit 4 页面正常运行
```

### 已完成的 Step 1~3

| 任务 | 状态 | 变更文件 |
|------|------|---------|
| `StandardJob.from_dict()` | ✅ | `src/adapter/models.py` |
| 搬迁数据到 `data/adapted/` | ✅ | `cp scripts/data/adapted/wuyou_adapted.json data/adapted/` |
| `run_pipeline_from_adapted()` | ✅ | `src/cleaning/pipeline.py` |
| 薪资解析修复（千/万/天模式） | ✅ | `src/cleaning/salary_parser.py` — 新增 5 个正则模式 |
| 城市标准化 `city_normalizer` | ✅ | `src/cleaning/city_normalizer.py` |
| 清洗管道加入城市标准化步骤 | ✅ | `src/cleaning/pipeline.py` — 步骤 2/7 |
| API 验证所有路由 | ✅ | 16 城市薪资排行、技能网络、竞争度等全部正常 |
| Evaluate NaN 降级修复 | ✅ | `src/api/evaluate.py` — 统计降级 + `_safe_round` + JSON 安全 |
| 创建 API 启动脚本 | ✅ | `scripts/run_api.py` |
| Streamlit 前端验证 | ✅ | 4 页面全部有数据、无白屏/500 |

### 实际结果

| 指标 | 实际值 |
|------|--------|
| 爬取原始记录 | 10,262 条（wuyou 单来源） |
| 清洗后有效记录 | **9,528 条**（去重+过滤保留 92.8%） |
| 目标城市数 | 16 种（15 目标 + 其他） |
| top 城市 | 深圳 1,610 / 北京 1,500 / 广州 1,204 / 上海 832 / 东莞 621 |
| 薪资范围 | 5K ~ 30K（中位数 10K） |
| 技能覆盖率 | **100%** |
| 薪资预测示例 | 北京 Python 3年 → 15K（10K-20K），竞争力中等偏上 |
| 总数据量 (parquet) | ~3MB |

---

## 二、剩余步骤

### Step 4：模型分位数预测修复 🟡

**当前**：XGBoost 模型在 mock 数据（497 条）上训练，当前用统计降级方案。

**方案**：基于真实 9,528 条数据训练分位数模型。

1. 特征工程：city（编码）、education_level、experience_years、industry → OneHot + 数值归一化
2. 训练 3 个 XGBoost 分位数模型：
   ```python
   model_p20 = xgb.XGBRegressor(objective='reg:quantileerror', quantile_alpha=0.2)
   model_p50 = xgb.XGBRegressor(objective='reg:quantileerror', quantile_alpha=0.5)
   model_p80 = xgb.XGBRegressor(objective='reg:quantileerror', quantile_alpha=0.8)
   ```
3. 更新 Predictor 加载 3 个模型 → 返回 `(p20, p50, p80)`

**验收**：薪资预测区间由分位数回归直接学习，不依赖正态假设。

---

### Step 5：技能词库阶段二 — TF-IDF 提取未登录词 🟡

**当前**：静态 skill_vocab.json，新技能无法发现。

**方案**：对新爬取数据的 `job_description` 做 TF-IDF，提取 top-100 候选新词。

1. 新增 `src/cleaning/vocab_candidate.py`
2. 清洗管道末尾追加候选词输出到 `data/vocab_candidates.json`
3. 人工评审后合并入 `data/skill_vocab.json`

---

### Step 6：工程化与稳定性 🟢

| 任务 | 工作量 | 说明 |
|------|--------|------|
| 模型重训练脚本 `scripts/retrain_model.py` | 2h | 读取 parquet → 特征工程 → 训练分位数模型 → 保存 |
| `start_all.py` 适配 | 1h | 一键启动：爬虫→清洗→API→前端 |
| 路由命名统一 | 0.5h | `skill.py` vs `skills.py` 对齐 |
| API 空数据降级 | 0.5h | 所有路由返回 `{"data":[], "message":"..."}` 而非 500 |

---

## 三、优先级

```
优先级
 ├── 🔴 Step 4: 分位数模型重训练（需要真实数据，已有 9528 条） 
 ├── 🟡 Step 5: 技能词库 TF-IDF（后续可迭代）
 └── 🟢 Step 6: 工程化（随时可做）
```

---

## 四、验收标准

- [x] `data/cleaned/cleaned_data.parquet` 包含 **9,528 条真实 wuyou 数据**
- [x] 城市字段正确标准化（16 城市）
- [x] API 所有路由返回真实数据
- [x] Streamlit 4 页面全部有数据、无白屏/500
- [x] 薪资预测给出合理 p20/p80 区间（统计降级）
- [ ] 技能词库候选词列表首次生成（Step 5）
- [ ] 模型基于真实数据重新训练（Step 4）
