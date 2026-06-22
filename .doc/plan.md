# 职镜（JobMirror）开发计划

## 设计决策（已确认）

| 决策项 | 结论 |
|--------|------|
| StandardJob 字段 | 由开发者基于常见字段补全至近20个 |
| 爬虫策略 | 前程无忧 + BOSS 直聘并行开发 |
| 技能词库 | 三阶段：① 手动整理 ~300 核心词 + 同义词映射，JSON 持久化 + Git 版本管理；② 爬取后 jieba + TF-IDF 提取未登录词，人工补充；③ 保留频次 >30 的有效词，低频丢弃 |
| 前端风格 | 美观优先，接近产品级视觉 |
| 城市范围 | 一线 + 新一线（~15 个城市） |
| 模拟数据行业 | 集中在互联网/IT |
| 数据目录 | 增加 `data/skill_vocab.json`（技能词库持久化） |

## 一、项目结构总览

```
JobMirror/
├── .doc/                        # 文档与计划
├── data/
│   ├── raw/                     # 原始爬取数据
│   ├── cleaned/                 # 清洗后 Parquet 数据
│   ├── mock/                    # 模拟数据集（500条）
│   ├── models/                  # XGBoost 模型 pickle 文件
│   └── skill_vocab.json         # 技能词库（JSON 持久化，Git 版本管理）
├── src/
│   ├── crawler/                 # 爬取层
│   │   ├── __init__.py
│   │   ├── base.py              # BaseCrawler 抽象基类
│   │   ├── wuyou.py             # WuyouCrawler（requests+BeautifulSoup）
│   │   ├── zhipin.py            # ZhipinCrawler（Selenium/Playwright）
│   │   └── utils.py             # User-Agent、代理、重试工具
│   ├── adapter/                 # 适配层
│   │   ├── __init__.py
│   │   ├── models.py            # StandardJob 数据类
│   │   ├── base.py              # BaseAdapter 抽象基类
│   │   ├── wuyou_adapter.py     # WuyouAdapter
│   │   ├── zhipin_adapter.py    # ZhipinAdapter
│   │   └── mock_generator.py    # 模拟数据生成器
│   ├── cleaning/                # 清洗与预处理层
│   │   ├── __init__.py
│   │   ├── pipeline.py          # 清洗管道主流程
│   │   ├── salary_parser.py     # 薪资解析（万/年→K/月）
│   │   ├── mapper.py            # 经验/学历/行业映射
│   │   ├── skill_extractor.py   # 技能提取（jieba + 词库）
│   │   ├── deduplicator.py      # 去重逻辑
│   │   └── outlier_filter.py    # 异常值过滤
│   ├── storage/                 # 数据存储层
│   │   ├── __init__.py
│   │   ├── engine.py            # DuckDB 引擎封装
│   │   └── cache.py             # 内存缓存（5min TTL）
│   ├── analytics/               # 统计与分析层
│   │   ├── __init__.py
│   │   ├── base.py              # BaseAnalyzer 抽象基类
│   │   ├── registry.py          # AnalyzerRegistry 注册中心
│   │   ├── city_salary.py       # 城市薪资梯度模块
│   │   ├── industry_premium.py  # 行业与公司属性溢价模块
│   │   ├── experience_value.py  # 经验与学历边际价值模块
│   │   ├── skill_network.py     # 技能需求网络与溢价模块
│   │   └── competition.py       # 岗位竞争度指数模块
│   ├── model/                   # 薪资预测模型
│   │   ├── __init__.py
│   │   ├── trainer.py           # XGBoost 训练 + 5折交叉验证
│   │   ├── predictor.py         # 预测 + 分位数区间
│   │   ├── explainer.py         # SHAP 解释器
│   │   └── loader.py            # ModelLoader 模型加载
│   ├── api/                     # API 层
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI 应用入口
│   │   ├── dashboard.py         # 驾驶舱路由
│   │   ├── analysis.py          # 多维分析路由
│   │   ├── skills.py            # 技能网络路由
│   │   └── evaluate.py          # 评估器路由
│   └── frontend/                # 前端展示层
│       ├── __init__.py
│       ├── app.py               # Streamlit 主入口
│       ├── pages/
│       │   ├── dashboard.py     # 驾驶舱页面
│       │   ├── analysis.py      # 多维分析页面
│       │   ├── skill_network.py # 技能网络页面
│       │   └── evaluator.py     # 薪资评估器页面
│       └── components/
│           └── charts.py        # Plotly 图表封装
├── tests/                       # 测试
│   ├── test_crawler.py
│   ├── test_adapter.py
│   ├── test_cleaning.py
│   ├── test_analytics.py
│   └── test_api.py
├── scripts/
│   ├── run_crawler.py           # 爬虫运行脚本
│   ├── run_cleaning.py          # 清洗运行脚本
│   ├── train_model.py           # 模型训练脚本
│   └── start_api.py             # API 启动脚本
├── requirements.txt
└── README.md
```

---

## 二、逐条开发计划

### 阶段〇：环境搭建与基础设施（第1周前半）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 0.1 | 创建项目仓库与目录结构 | 按上述结构建好所有空目录和 `__init__.py` | 目录骨架 |
| 0.2 | 初始化依赖清单 | 编写 `requirements.txt`，包含 FastAPI、Streamlit、Pandas、DuckDB、XGBoost、SHAP、Plotly、BeautifulSoup、Selenium、jieba 等 | `requirements.txt` |
| 0.3 | 配置开发环境 | 创建虚拟环境并安装所有依赖 | 可运行的 Python 环境 |
| 0.4 | 创建 `.gitignore` | 忽略 `__pycache__/`、`.venv/`、`data/raw/`、`*.pickle`、`*.parquet`；保留 `data/skill_vocab.json` 在版本管理中 | `.gitignore` |

### 阶段一：数据模型与模拟数据（第1周后半）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 1.1 | 定义 `StandardJob` 数据类 | 在 `src/adapter/models.py` 中定义，包含标题、薪资原文、城市、区、行业、公司规模、融资阶段、经验、学历、职位描述、技能标签、发布日期等近20个字段 | `models.py` |
| 1.2 | 实现模拟数据生成器 | 在 `src/adapter/mock_generator.py` 中实现，生成 500 条符合 `StandardJob` 结构的高仿真数据，行业集中在互联网/IT，城市覆盖一线+新一线（北京、上海、广州、深圳、杭州、成都、重庆、武汉、南京、苏州、西安、长沙、天津、郑州、东莞等 ~15 城） | `mock_generator.py` + `data/mock/mock_data.csv` |

### 阶段二：数据清洗与预处理（第2周）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 2.1 | 实现薪资解析模块 | 正则提取数字，识别"万/年""千/月""面议"等，统一转为月薪下限/上限（K），无法解析的标记 NaN | `salary_parser.py` |
| 2.2 | 实现经验与学历映射模块 | 经验：应届→0，1-3年→2，3-5年→4 等中值映射；学历：高中→1 至 博士→5 | `mapper.py` |
| 2.3 | 实现行业标准化模块 | 关键词匹配归入互联网、金融等8大类，未覆盖归为"其他" | `mapper.py` |
| 2.4 | 实现技能词库（阶段一） | 手动整理 ~300 核心技能词（参考 Boss/前程无忧筛选标签、国家职业分类大典、GitHub 技术栈列表），建立同义词映射（如 K8s→Kubernetes），以 JSON 格式持久化到 `data/skill_vocab.json`，随 Git 版本管理 | `data/skill_vocab.json` |
| 2.5 | 实现技能提取模块 | 基于 skill_vocab.json 词库 + jieba 分词，从职位描述中抽取技能标签并去重。后续阶段二用 TF-IDF 提取未登录词人工补充，阶段三设频次门槛 >30 保留 | `skill_extractor.py` |
| 2.6 | 实现去重模块 | 基于职位标题+公司名+城市三元组去重，保留最新一条 | `deduplicator.py` |
| 2.7 | 实现异常值过滤模块 | 月薪限制 2K-80K，可选 IQR 方法剔除极端值 | `outlier_filter.py` |
| 2.8 | 实现清洗管道主流程 | 组装上述各步骤，输入 `StandardJob` 列表，输出 Parquet 文件，分区存储（按城市+行业） | `pipeline.py` |
| 2.9 | 对 500 条模拟数据执行清洗 | 运行管道，输出到 `data/cleaned/`，验证字段缺失率 < 1% | 清洗后的 Parquet 文件 |

### 阶段三：数据存储与查询引擎（第2周末）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 3.1 | 封装 DuckDB 引擎 | 实现 `src/storage/engine.py`，支持 SQL 下推聚合查询和 DataFrame 视图 | `engine.py` |
| 3.2 | 实现内存缓存 | 5分钟 TTL 的 LRU 缓存，装饰器方式用于 API 层 | `cache.py` |

### 阶段四：爬虫开发（第1-4周，两项并行，与阶段二~六并行）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 4.1 | 实现 `BaseCrawler` 抽象基类 | 定义 `fetch_list` 接口、随机 User-Agent、请求间隔 ≥5s、自动重试 | `base.py` |
| 4.2 | 实现爬虫工具模块 | User-Agent 池、代理池、重试装饰器 | `utils.py` |
| 4.3 | 实现 `WuyouCrawler` | requests + BeautifulSoup，处理静态页与 API 签名 | `wuyou.py` |
| 4.4 | 实现 `WuyouAdapter` | 将前程无忧原始数据映射为 `StandardJob` | `wuyou_adapter.py` |
| 4.5 | 实现 `ZhipinCrawler` | Selenium/Playwright 处理动态渲染与 Cookie 加密 | `zhipin.py` |
| 4.6 | 实现 `ZhipinAdapter` | 将 BOSS 直聘原始数据映射为 `StandardJob` | `zhipin_adapter.py` |
| 4.7 | 爬虫可行性验证 | 至少 20 条真实数据成功入库并经过适配层输出 | 日志 + 入库记录 |
| 4.8 | 技能词库阶段二：TF-IDF 提取 | 用爬取到的职位描述做 jieba 分词，提取 TF-IDF 权重最高的前 500 个未登录词，人工判断是否为技能，补充进 `data/skill_vocab.json`。每次爬取完一批数据后迭代一次 | `data/skill_vocab.json` 更新 |
| 4.9 | 后台持续采集 | 长周期运行，目标原始记录 ≥12000 条 | `data/raw/` 数据文件 |

### 阶段五：核心分析模块开发（第3-5周，基于模拟数据）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 5.1 | 实现 `BaseAnalyzer` 抽象基类 | 定义 `analyze`、`required_fields`、`output_schema` 三个方法 | `base.py` |
| 5.2 | 实现 `AnalyzerRegistry` | 启动时自动扫描 `analytics` 包，注册所有 BaseAnalyzer 子类 | `registry.py` |
| 5.3 | 城市薪资梯度模块 | 薪资中位数/均值/四分位数，Mann-Whitney U 检验 + FDR 校正，输出带显著性标注的城市排序 | `city_salary.py` |
| 5.4 | 行业与公司属性溢价模块 | 按行业/公司规模/融资阶段分组，均值与分布，箱线图数据 | `industry_premium.py` |
| 5.5 | 经验与学历边际价值模块 | 多项式回归/Lowess 拟合经验-薪资曲线，学历等级边际效应 | `experience_value.py` |
| 5.6 | 技能需求网络与溢价模块 | 技能共现矩阵、力导向网络数据、线性回归技能溢价系数（控制城市/行业/经验/学历） | `skill_network.py` |
| 5.7 | 岗位竞争度指数模块 | 供给集中度比值 R，五级分类（极度稀缺/供不应求/均衡/供给充足），输出分级描述 | `competition.py` |
| 5.8 | 全部模块用模拟数据跑通验证 | 每个模块输出符合 `output_schema` 的 JSON 数据 | 验证日志 |

### 阶段六：薪资预测模型 + 技能词库阶段三（第6周）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 6.1 | 技能词库阶段三：频次过滤 | 基于真实数据集，仅保留出现频次 >30 的技能词，低频词丢弃，更新 `data/skill_vocab.json` | 精简后的 skill_vocab.json |
| 6.2 | 特征工程 | 城市/行业/公司规模/融资阶段/经验/学历编码，技能 one-hot（基于阶段三过滤后的词库） | `trainer.py` |
| 6.3 | XGBoost 模型训练 | 5 折交叉验证调参，目标 MAE < 6K | `data/models/xgboost.pkl` |
| 6.4 | 预测区间实现 | 输出 20th/80th 分位数，构建预测区间 | `predictor.py` |
| 6.5 | SHAP 解释器 | 计算 SHAP 值，生成瀑布图数据 | `explainer.py` |
| 6.6 | ModelLoader | 服务启动时加载模型 pickle 文件 | `loader.py` |

### 阶段七：后端 API 开发（第4-6周，与阶段五/六并行）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 7.1 | FastAPI 应用入口 | 创建 `src/api/main.py`，注册所有路由，配置 CORS + OpenAPI | `main.py` |
| 7.2 | 驾驶舱路由组 | `GET /dashboard/kpi`、`/city-heatmap`、`/industry-top`、`/experience-salary`、`/skill-wordcloud`、`/job-trend` | `dashboard.py` |
| 7.3 | 多维分析路由 | `GET /analysis/overview`，支持 city/industry/exp_min/exp_max/education 筛选参数 | `analysis.py` |
| 7.4 | 技能网络路由 | `GET /skills/network`、`/skills/{skill_name}`、`/skills/hotness`、`/skills/list` | `skills.py` |
| 7.5 | 评估器路由 | `POST /evaluate`，接收用户条件，返回预测区间、市场百分位、竞争力指数、SHAP 数据、相似职位 | `evaluate.py` |
| 7.6 | 模块发现路由 | `GET /analysis/modules` 和 `GET /analysis/{module_name}`，动态路由到 AnalyzerRegistry | `analysis.py` |
| 7.7 | API 联调测试 | 使用模拟数据验证所有接口的正确性 | 测试报告 |

### 阶段八：前端展示层开发（第6-8周，美观优先）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 8.1 | Streamlit 主入口 | 多页面导航框架，配置页面标题为"职镜"，全局主题配色（品牌色、字体、间距），接近产品级视觉 | `app.py` |
| 8.2 | Plotly 图表封装组件 | KPI 卡片、热力图、柱状图、散点图、箱线图、饼图、词云、力导向网络图、瀑布图，统一样式主题 | `charts.py` |
| 8.3 | 驾驶舱页面 | 4 个 KPI 卡片 + 城市热力图 + 行业 TOP8 + 经验薪资曲线 + 技能词云，精心排布布局 | `pages/dashboard.py` |
| 8.4 | 多维分析页面 | 左侧筛选面板（城市/行业/经验/学历），右侧联动展示薪资直方图、散点图、饼图、箱线图，筛选即时响应 | `pages/analysis.py` |
| 8.5 | 技能网络页面 | 力导向网络图 + 节点点击详情卡片 + 技能溢价排行，交互式探索体验 | `pages/skill_network.py` |
| 8.6 | 薪资评估器页面 | 左侧表单输入，右侧预测区间条 + 市场定位 + 竞争力指标 + SHAP 瀑布图 + 相似职位列表，卡片式布局 | `pages/evaluator.py` |
| 8.7 | 前后端联调 | requests 调用 FastAPI，st.cache_data 缓存不变数据，全部页面可交互 | 完整运行页面 |

### 阶段九：真实数据合并与全量训练（第7-8周）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 9.1 | 真实数据清洗 | 将爬取到的 ≥12000 条原始数据通过清洗管道，输出 ≥10000 条有效样本 | 正式 Parquet 数据集 |
| 9.2 | 用真实数据重新训练模型 | 全量数据训练 XGBoost，验证 MAE < 6K | 更新后的模型 pickle |
| 9.3 | 用真实数据重新生成分析结果 | 替换模拟数据，重新运行所有分析模块 | 更新的分析结果 |

### 阶段十：测试、文档与交付（第9-10周）

| 序号 | 任务 | 说明 | 产出物 |
|------|------|------|--------|
| 10.1 | 单元测试 | `pytest` 覆盖清洗、分析、模型各核心函数 | `tests/` 测试文件 |
| 10.2 | API 集成测试 | 使用 `TestClient` 覆盖所有端点 | 测试报告 |
| 10.3 | 异常路径处理 | 空数据、参数缺失、模型加载失败的降级处理 | 代码健壮性增强 |
| 10.4 | 合规处理 | 公司名脱敏、页面标注"学习研究目的"、不公开原始数据 | 合规声明 |
| 10.5 | 用户手册 | 页面操作指南、API 文档链接 | `用户手册.md` |
| 10.6 | 延期吸收与最终演示 | 处理剩余问题，录制演示视频 | 可演示交付版本 |

---

## 三、里程碑检查点

| 里程碑 | 截止时间 | 验收标准 |
|--------|----------|----------|
| M1：模拟数据就绪 | 第2周结束 | 500条模拟数据通过清洗管道输出 Parquet，字段缺失率 < 1% |
| M2：爬虫可行 | 第2周结束 | 至少 20 条真实数据成功入库并通过适配层 |
| M3：分析模块跑通 | 第5周结束 | 全部 5 个分析模块在模拟数据上输出符合 Schema 的结果 |
| M4：API 可调用 | 第6周结束 | 全部 API 端点返回正确 JSON，可通过 Swagger 文档调试 |
| M5：MVP 可运行 | 第8周结束 | Streamlit 4 个页面完整联调，评估器可返回预测结果 |
| M6：项目可交付 | 第10周结束 | 真实数据全量跑通，测试通过，文档完备，可演示 |

---

## 四、并行策略

```
第1周  第2周  第3周  第4周  第5周  第6周  第7周  第8周  第9周  第10周
├──────────┤
│ 阶段〇    │
│ 阶段一    │
├──────────┤
│ 阶段二    │
│ 阶段三    │
├──────────────────────────────────────┤
│ 阶段四 (爬虫，后台持续)              │
├──────────────────────────┤
│ 阶段五 (分析模块，模拟数据)         │
├───────────────────┤
│ 阶段七 (API)                          ├──────────┤
│                                       │ 阶段六   │
│                                       │ (模型)   │
├──────────────────────────────────┤
│ 阶段八 (前端)                                  │
├──────────┤
│ 阶段九 (真实数据合并)                         │
├──────────────────────┤
│ 阶段十 (测试文档)                              │
```
