# JobMirror（职镜）

JobMirror 是一个基于公开招聘数据的薪资分析与职业评估平台。项目围绕招聘数据采集、标准化清洗、OLAP 分析、薪资预测模型和交互式前端展示构建，适合用于学习研究、数据分析实验和求职决策辅助。

## 功能概览

- 招聘数据采集：支持 BOSS 直聘、前程无忧等来源的数据抓取与合并。
- 数据清洗管道：解析薪资、标准化城市、映射经验和学历、提取技能、去重并过滤异常值。
- 分析 API：基于 FastAPI 提供驾驶舱、多维分析、技能网络和薪资评估接口。
- 交互式前端：基于 Streamlit 展示驾驶舱、多维分析、技能网络、薪资评估器、职业画像报告和 Offer 对比器。
- 薪资预测模型：使用 XGBoost 训练薪资预测模型，并输出训练报告和预处理元数据。

## 技术栈

- 后端：FastAPI、Uvicorn
- 前端：Streamlit、Plotly
- 数据处理：Pandas、NumPy、DuckDB、PyArrow
- 机器学习：XGBoost、scikit-learn、SHAP
- 文本处理：jieba
- 爬虫：requests、Playwright
- 测试：pytest、httpx

## 快速开始

### 1. 创建环境

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install
```

### 2. 准备数据

项目默认读取以下数据文件：

- 清洗后分析数据：`data/cleaned/cleaned_data.parquet`
- 技能词表：`data/skill_vocab.json`
- 模型文件：`data/models/xgboost.pkl`
- 模型预处理器：`data/models/preprocessor.pkl`

如果已有适配后的招聘数据 JSON，可放入 `data/adapted/` 后运行清洗管道：

```bash
python -m src.cleaning.pipeline
```

如果没有 `data/adapted/*.json`，清洗管道会尝试从 `data/mock/mock_data.csv` 读取模拟数据。

### 3. 启动服务

同时启动 FastAPI 后端和 Streamlit 前端：

```bash
python scripts/start_all.py
```

启动后访问：

- 前端页面：`http://localhost:8501`
- API 服务：`http://localhost:8000`
- API 文档：`http://localhost:8000/docs`

也可以单独启动后端：

```bash
python scripts/run_api.py
```

或单独启动前端：

```bash
PYTHONPATH=. streamlit run src/frontend/app.py --server.port 8501
```

## 数据流程

典型数据链路如下：

1. 运行爬虫采集原始招聘数据，输出到 `data/raw/`。
2. 合并并适配不同来源的数据，输出到 `data/adapted/`。
3. 执行清洗管道，输出 `data/cleaned/cleaned_data.parquet`。
4. 基于清洗后的 Parquet 数据进行分析查询、前端展示和模型训练。
5. 训练模型后，将模型与预处理器保存到 `data/models/`。

常用命令：

```bash
# 采集并合并默认来源数据
python scripts/run_crawler.py

# 采集全部来源
python scripts/run_crawler.py --source all

# 仅合并已有碎片文件
python scripts/run_crawler.py --merge-only

# 执行清洗管道
python -m src.cleaning.pipeline

# 训练薪资预测模型
python scripts/train_model.py
```

## 测试

运行全部测试：

```bash
pytest
```

运行项目内置测试报告工具：

```bash
python tools/test_report.py
```

生成覆盖率报告：

```bash
python tools/test_report.py --coverage
```

## 项目结构

```text
JobMirror/
├── scripts/              # 启动、爬虫、模型训练等脚本
├── src/
│   ├── adapter/          # 不同招聘来源的数据适配层
│   ├── analytics/        # 分析指标与统计计算
│   ├── api/              # FastAPI 接口
│   ├── cleaning/         # 数据清洗管道
│   ├── crawler/          # 招聘数据采集
│   ├── frontend/         # Streamlit 前端
│   ├── model/            # 模型加载、预测与解释
│   └── storage/          # DuckDB 查询封装与缓存
├── tests/                # 单元测试与前端测试
├── tools/                # 辅助工具
└── requirements.txt      # Python 依赖
```

## 注意事项

- `data/` 目录包含原始数据、清洗数据、模型和日志，通常不提交到版本库。
- 爬虫相关功能依赖目标网站页面结构和访问策略，运行前请确认本地网络环境与合规要求。
- 前端和 API 默认使用本地数据文件，首次运行前需要先准备 `data/cleaned/cleaned_data.parquet`。
