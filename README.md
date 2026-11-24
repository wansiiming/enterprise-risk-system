# 企业风险评估系统

基于 Django 4.2 + MySQL 8.0 + ECharts + 大模型的企业风险量化与可视化平台，对应课程项目 7~17。

![首页看板](docs/home.png)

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

## 运行

```bash
pip install -r requirements.txt
# 建库 risk_assessment（端口 3308），执行 sql/ 下脚本
# 修改 risk_project/risk_project/settings.py 的数据库连接
cd risk_project
python manage.py runserver 127.0.0.1:8001
```

演示账号：`admin / admin123456`、`demo / demo123456`。

## AI 与 NLP

- 云端：在 `risk_project/llm_config.json` 填入自己的 DeepSeek Key，或设置环境变量 `LLM_API_KEY`
- 本地：`docker compose up -d local-llm`，地址 `http://127.0.0.1:11434/v1`
- NLP：

```bash
cd risk_project/nlp_service
docker build -t risk-nlp:2.0 .
docker run -d -p 5001:5001 risk-nlp:2.0
```

## 测试

```bash
cd risk_project
python manage.py test
```

7 个单元测试覆盖四维评分边界、等级阈值、累计口径修正、否定语义和权限。

## 目录

```text
risk_project/           Django 工程
risk_project/nlp_service NLP 微服务
risk_project/local_llm  本地大模型容器
sql/                    建表与索引脚本
docs/                   README 截图
```

## 说明

- 原始业务数据未随仓库上传，`sql/` 提供表结构，可按字段说明准备数据
- `llm_config.json` 中的 API Key 已清空，请使用环境变量或自己的配置文件
- 本项目为课程实训作品，重点在 Django 工程化、ORM 查询和 AI 集成
