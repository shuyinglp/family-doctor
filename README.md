# Family Doctor（家庭医生智能体）

本目录是「家庭医生智能体」项目的根目录，后续所有代码、配置与文档都放在这里。

## 项目状态

需求、原型与详细设计已完成：[docs/PRD.md](docs/PRD.md)（产品需求）、[docs/design.md](docs/design.md)（系统详细设计）、[docs/requirements.md](docs/requirements.md)（需求基线）、`prototype/index.html`（九页原型）。当前阶段：P0–P3 全部完成并验证。

## 本地运行

```bash
# 后端（首次需创建虚拟环境并安装依赖）
python -m venv .venv
.venv/Scripts/python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt -r requirements-p1.txt
cp .env.example .env   # 然后填写 DEEPSEEK_API_KEY
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 前端开发模式（另一个终端）
cd frontend && npm install && npm run dev
```

前端开发模式访问 `http://127.0.0.1:5173`，API 代理到 8000 端口。构建后 `npm run build` 生成 `frontend/dist`，由 FastAPI 直接托管，访问 `http://127.0.0.1:8000`。

若从 `pypi.org` 安装失败，使用上面的清华镜像；npm 已配置 npmmirror 镜像。

## Docker 部署

```bash
docker compose up --build -d
```

数据卷挂载到 `./data`，环境变量见 `.env.example`（复制为 `.env` 后填写 DeepSeek Key）。

## P0 已实现

- 成员档案：新增、查询、编辑、删除（级联清理关联数据）
- 指标录入：原值/数值双存、参考区间判定、人工修订与版本链
- 时间线：指标入库自动生成事件；趋势图；数据导出与全量删除
- 参考区间种子数据（含儿科区间）、Alembic 初始迁移、Docker Compose

## P1 已实现

- 报告上传后自动解析：PDF 文字层提取，扫描页/图片走 RapidOCR
- 调用 DeepSeek 前自动去标识化（姓名、证件号、电话、地址、医院）
- LLM 按 JSON Schema 抽取指标，服务端解析数值/单位/参考区间并计算置信度
- 待校对字段入库，前端校对页支持逐行编辑、勾选与确认入库
- 确认后生成正式指标、时间线事件；低置信度字段高亮提示
- 解析状态轮询、失败原因展示；未配置 API Key 时给出明确提示

## P2 已实现

- AI 健康摘要：选择成员与时间范围生成趋势/异常/关注项，每条结论带编号来源；未配置 API Key 时用本地规则兜底
- AI 问答：聊天式提问，回答引用可悬停查看来源指标；调用前对问题与数据去标识化
- 就诊准备：生成需携带报告清单、可编辑的建议问题、近期异常指标变化，支持打印导出
- 所有 AI 功能常驻免责声明，不提供诊断或治疗方案

## 模型配置

- 「工具 → 模型配置」页面可自行添加、编辑、启用模型，无需改 `.env` 或改代码
- 支持任意 OpenAI 兼容服务：内置 DeepSeek / OpenAI / 通义千问 / Kimi / 智谱 / 本地 Ollama 预设，也可自定义 `base_url` 与模型名
- 每个配置可设温度、测试连接、设为默认；密钥只存本机 SQLite，接口返回脱敏，编辑时留空即不修改
- AI 摘要、问答、就诊准备统一读取当前默认模型；未设密钥或连接失败回退本地规则
- 旧的 `DEEPSEEK_API_KEY` 环境变量会在首次启动自动迁移为一条默认配置（兼容旧部署）
- 模型配置属于设置项，不随「删除全部健康数据」清除，也不出现在数据导出中

## P3 已实现

- 提醒随访：手动新增提醒、按异常指标自动生成复查提醒、完成/重启/删除
- 儿童生长曲线：身高/体重/头围月龄百分位趋势与数据表，成人自动拦截并提示
- 可穿戴导入：批量导入设备读数，按项目/月龄/性别匹配参考区间
- 儿科安全：12 岁以下仅匹配儿科区间，无对应儿科区间时一律不套用成人阈值，判定为“无法判定”
- 参考区间作为系统基础数据，全量删除后自动恢复，不随健康档案一起清除

## 约定

- 项目根目录：`family-doctor/`
- 所有开发内容均在此目录内进行
- 本地私有部署，健康数据不离开本机；调用 DeepSeek 前需做去标识化处理
- `data/`、`*.sqlite3`、`*.db` 不入库
