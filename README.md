# 企业风险评估系统

基于 Django 4.2 + MySQL 8.0 + ECharts + 大模型的企业风险量化与可视化平台，对应课程项目 7~17。

[![CI](https://github.com/wansiiming/enterprise-risk-system/actions/workflows/ci.yml/badge.svg)](https://github.com/wansiiming/enterprise-risk-system/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-4.2-092E20?logo=django&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

![首页看板](docs/home.png)

## 快速开始（Docker，一条命令）

```bash
git clone https://github.com/wansiiming/enterprise-risk-system.git
cd enterprise-risk-system
docker compose up -d --build     # 启动 MySQL + Django + NLP 服务
```

打开 http://127.0.0.1:8001 ，演示账号 `admin / admin123456`、`demo / demo123456`。
首次启动会自动建表并生成 200 家随机演示企业（`init_schema` + `seed_demo` 两个管理命令）。

## 功能

- 登录注册与三级权限：游客、普通用户、管理员
- 首页看板：统计卡、风险等级分布、行业分布、综合得分 TOP10
- 数据总表：企业 + 风险多条件组合查询、分页
- 企业信息：名称/代码/法人/状态/资本区间等组合筛选、详情页
- 风险指标：等级/类型/得分区间/裁判与执行阈值筛选、四维雷达图
- 四维评分：财务、经营、法律、关联各 25 分，12 项指标，累计口径修正
- 风险报告：浏览器打印 + 中文 PDF 导出
- 企业/风险可视化、最多 100 家企业指标对比
- 管理后台：企业 CRUD、用户与权限管理
- 云端 DeepSeek / 本地 Qwen 解释，失败降级本地规则引擎
- 本地 NLP：Docker + Flask + jieba，支持否定语义识别
- 我的足迹：查询、对比、AI 评价留痕与回放

## 技术栈

- 后端：Python 3.10、Django 4.2、MySQL 8.0
- 前端：Django 模板、Bootstrap 风格样式、ECharts
- AI：DeepSeek `deepseek-chat`、Ollama `qwen2.5:0.5b`
- NLP：Flask、jieba、Docker
- 报表：fpdf2 + 中文字体

## 架构

```text
浏览器
  └─ Django 8001
       ├─ MySQL 3308（企业表、风险表、用户与足迹）
       ├─ DeepSeek API（云端解释，超时降级）
       ├─ Ollama 11434（本地 Qwen）
       └─ NLP 容器 5001（Flask + jieba）
```

## 数据与评分口径

- 企业 10000 条，风险记录 10000 条，平均综合得分 61.39
- 等级分布：高风险 2503、中风险 3497、低风险 4000
- 单维得分：`25 - min(int(近三年平均值), 25)`，空值按 0，结果不小于 0
- 累计口径：近 2 年不小于近 1 年，近 3 年不小于近 2 年
- 综合得分：四维相加，满分 100；`>=80` 低风险、`>=50` 中风险、其余高风险

## 本地开发

```bash
pip install -r requirements.txt
# 建库 risk_assessment（端口 3308），或直接用 docker compose up -d db
# 数据库连接可用环境变量覆盖：DB_HOST / DB_PORT / DB_NAME / DB_USER / DB_PASSWORD
cd risk_project
python manage.py init_schema        # 按模型建业务表
python manage.py seed_demo          # 生成演示数据与演示账号
python manage.py runserver 127.0.0.1:8001
```

演示账号：`admin / admin123456`、`demo / demo123456`。

## AI 与 NLP

- 云端：在 `risk_project/llm_config.json` 填入自己的 DeepSeek Key，或设置环境变量 `LLM_API_KEY`
- 本地：`docker compose --profile llm up -d local-llm`，地址 `http://127.0.0.1:11434/v1`
- NLP：

```bash
cd risk_project/nlp_service
docker build -t risk-nlp:2.0 .
docker run -d -p 5001:5001 risk-nlp:2.0
```

## 测试

```bash
pytest -q tests          # 评分算法纯逻辑测试，不依赖数据库
cd risk_project && python manage.py test    # 含数据库的集成测试
```

- `tests/test_risk_calc.py`：16 个用例，覆盖累计口径修正、单维得分边界（0~25）、
  等级阈值（80/50）、综合分等于四维之和、写回字段格式、备注指向最弱维度
- `risk_app/tests.py`：7 个 Django 用例，覆盖权限、否定语义等需要数据库或服务的场景
- GitHub Actions 在每次 push 时跑 ruff + pytest，右上角徽章即为当前状态

## 难点与解决

- **累计口径不成立**：原始数据里约 43% 的记录“近 3 年”次数小于“近 2 年”。直接在评分时
  取最大值修正（`normalize_cumulative`），不改动原始库表，保证可回溯。
- **1 万条数据下跨表查询**：企业表与风险表按企业 ID 关联，列表页用 `select_related`
  一次取回企业信息，避免 N+1；`sql/indexes.sql` 里对名称、状态、得分建了索引。
- **PDF 中文乱码**：fpdf2 默认字体不含中文字形，改为注册思源黑体后再输出，
  同时把输出流包成 `application/pdf` 附件响应。
- **NLP 否定语义误判**：“未发现诉讼、处罚”里的“处罚”不应计为风险。识别时回看
  前 16 个字、最长间隔 12 字，并排除“无证经营”这类固定搭配。
- **大模型不可用**：选中的模型请求失败时，不阻塞页面，直接降级到本地规则引擎，
  并把降级原因写进 `fallback_reason` 显示在页面上。
- **单文件视图过长**：`views.py` 原本 1057 行、38 个函数，按业务拆成 8 个模块，
  公共常量和查询辅助函数收进 `common.py`，`urls.py` 与模板零改动；
  拆分前后用 `manage.py test` 和 test client 请求 5 个主要页面做回归。

## 目录

```text
Dockerfile              Web 镜像
docker-compose.yml      全栈编排（db / web / nlp / 可选本地大模型）
risk_project/           Django 工程
risk_project/risk_app/views/   视图层按业务拆分：dashboard / data / risk / charts / footprints / ai / backend
risk_project/entrypoint.sh  容器启动：等库 → 建表 → 灌数据 → 起 gunicorn
risk_project/nlp_service NLP 微服务
risk_project/local_llm  本地大模型容器
tests/                  纯逻辑单元测试（CI 使用）
sql/                    表结构与索引脚本
docs/                   README 截图
```

## 说明

- 原始业务数据未随仓库上传；`python manage.py init_schema` 会按模型建表，
  `seed_demo` 生成随机演示数据，真实数据可按 `sql/` 的字段说明自行导入
- `llm_config.json` 中的 API Key 已清空，请使用环境变量或自己的配置文件
- 本项目为课程实训作品，重点在 Django 工程化、ORM 查询和 AI 集成
