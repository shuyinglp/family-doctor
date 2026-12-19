# Family Doctor（家庭医生智能体）

> 当前版本：**v0.1.1**（2026-12-19）

本地私有部署的家庭健康档案与报告解析工具：把家庭成员的体检/就诊报告导入本机，自动提取指标，沉淀为可追溯的健康时间线，并在此基础上提供 AI 摘要、问答与就诊准备。**健康数据不离开本机**；调用云端模型前会自动去标识化。

## 项目状态

需求、原型与详细设计已完成，P0–P3 全部实现并验证。开发与验收的**唯一依据**是 [`docs/REQUIREMENTS-v4.1.md`](docs/REQUIREMENTS-v4.1.md)（v4.1 开发执行版，已并入 P0 两项：报告类型自动识别 + 单位归一化）；v4.0 原文保留供追溯；`docs/ROADMAP-v3.md` 已归档，仅在追溯决策背景时参考，与 v4.1 冲突时一律以 v4.1 为准。

主要文档：

- [`docs/REQUIREMENTS-v4.1.md`](docs/REQUIREMENTS-v4.1.md) — 开发执行版需求（唯一依据，含 P0 两项）
- [`docs/RELEASE-PLAN-v4.1.md`](docs/RELEASE-PLAN-v4.1.md) — P0 两项上线方案（步骤 / 验收 / 回滚）
- [`docs/COMPETITIVE-ANALYSIS.md`](docs/COMPETITIVE-ANALYSIS.md) — 竞品调研与差距分析
- [`docs/BORROWINGS.md`](docs/BORROWINGS.md) — 竞品可借鉴功能清单
- [`docs/PRD.md`](docs/PRD.md) — 产品需求
- [`docs/design.md`](docs/design.md) / [`docs/design-v2.md`](docs/design-v2.md) — 系统详细设计（含时间线 v2）
- [`docs/requirements.md`](docs/requirements.md) — 需求基线
- [`prototype/index.html`](prototype/index.html) — 交互原型

## 目录结构

```text
family-doctor/
├── app/                  # FastAPI 后端（api / models / schemas / services）
├── frontend/             # React + TypeScript + Vite 前端
├── migrations/           # Alembic 迁移脚本
├── docs/                 # 需求、设计、决策文档
├── prototype/            # 静态交互原型
├── data/                 # 本地健康数据（SQLite + 上传报告，不入库）
├── requirements*.txt     # Python 依赖
├── Dockerfile            # 多阶段构建（前端编译 + 后端运行）
└── docker-compose.yml    # 一键部署
```

## 安装步骤

### 前置条件

- **Python 3.11+**（含 `venv`、`pip`）
- **Node.js 20+** 与 npm（仅前端开发/本地构建需要）
- 可选：Docker 与 Docker Compose（用于容器化部署）
- 可选：云端模型的 API Key（如 DeepSeek；不填也能用本地规则兜底，但无 AI 语义提取能力）

### 本地开发安装

在 `family-doctor/` 目录下执行：

```bash
# 1. 创建并启用虚拟环境
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux：source .venv/bin/activate

# 2. 安装后端依赖（国内网络可用清华镜像）
python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple \
  -r requirements.txt -r requirements-p1.txt

# 3. 配置环境变量
cp .env.example .env       # Windows 用 copy .env.example .env
# 编辑 .env，至少填写 DEEPSEEK_API_KEY（可留空，稍后在应用内配置模型）
```

`.env` 可用配置项：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 空 | 旧版兼容入口；首次启动会自动迁移为一条默认模型配置 |
| `HOST` | `127.0.0.1` | 后端监听地址 |
| `PORT` | `8000` | 后端监听端口 |

> 更推荐在应用内「工具 → 模型配置」添加/启用模型（支持 DeepSeek、OpenAI、通义千问、Kimi、智谱、本地 Ollama 及任意 OpenAI 兼容服务），密钥只存本机 SQLite。`.env` 中的 `DEEPSEEK_API_KEY` 仅为兼容旧部署保留。

```bash
# 4. 启动后端（首次启动会自动建表并写入参考区间种子数据，无需手动迁移）
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 5. 启动前端开发服务器（另开一个终端，仍在 family-doctor/ 下）
cd frontend
npm install
npm run dev
```

- 前端开发模式访问 `http://127.0.0.1:5173`，API 自动代理到 `8000` 端口。
- 若需由后端统一托管前端：先 `npm run build` 生成 `frontend/dist`，然后只启动后端，访问 `http://127.0.0.1:8000`。

npm 已配置 npmmirror 镜像；pip 若从 `pypi.org` 安装失败，使用上面命令中的清华镜像。

### Docker 部署

```bash
# 复制并填写配置（DEEPSEEK_API_KEY 可留空）
cp .env.example .env
docker compose up --build -d
```

镜像由 `Dockerfile` 多阶段构建（Node 20 编译前端 + Python 3.11 运行后端），服务监听 `8000` 端口，挂载 `./data` 作为数据卷。访问 `http://127.0.0.1:8000`。

### 验证安装

```bash
# 后端健康检查
curl http://127.0.0.1:8000/api/health
# 期望：{"status":"ok"}

# 交互式 API 文档（FastAPI 自带）
# 浏览器打开 http://127.0.0.1:8000/docs
```

## 使用示例

### 界面操作流程

1. **配置模型**：进入「工具 → 模型配置」，选择预设或自定义 OpenAI 兼容服务，填入密钥，测试连接并设为默认。未配置时 AI 功能会退回本地规则并在界面标注来源。
2. **建立成员档案**：在成员管理中添加家庭成员（姓名、关系、性别、出生日期等）。2 岁儿童等 12 岁以下成员只会匹配儿科参考区间，无对应儿科区间时判定为“无法判定”，不套用成人阈值。
3. **导入报告**：上传 PDF 或拍照图片。系统提取文字层，扫描页走 RapidOCR；调用模型前自动脱敏（姓名、证件号、电话、地址、医院）。报告日期优先取正文识别出的 `report_date`，缺失时临时用导入当天并标注“日期待确认”。
4. **校对入库**：在解析结果的校对页逐行核对字段，低置信字段高亮；报告总结类叙述内容作为一等结构化内容自动入档、可编辑、可追溯，校对页确认后生成正式指标与时间线节点。
5. **查看档案**：成员主页/家庭总览以健康时间线为主轴，可查看趋势图、指标来源与原件（内嵌 PDF 翻页/缩放，禁止下载与新窗口打开）。
6. **智能分析**：AI 健康摘要、问答、就诊准备均基于时间线历史数据，每条结论带可溯源引用，常驻“不提供诊断或治疗方案”免责声明。

### API 示例

以下示例基于本地后端 `http://127.0.0.1:8000`，完整接口见 `/docs`。

```bash
BASE=http://127.0.0.1:8000/api

# 健康检查
curl http://127.0.0.1:8000/api/health

# 创建成员
curl -X POST "$BASE/members" -H "Content-Type: application/json" \
  -d '{"name":"张三","relation":"本人","gender":"男","birth_date":"1990-01-01"}'

# 上传报告（解析在后台执行，返回 report id；同一文件重复导入会返回 409）
curl -X POST "$BASE/reports" \
  -F "member_id=1" \
  -F "report_type=体检报告" \
  -F "hospital=示例医院" \
  -F "report_date=2026-12-01" \
  -F "file=@/path/to/report.pdf"

# 轮询解析状态与查看提取字段
curl "$BASE/reports/1/job"
curl "$BASE/reports/1/fields"

# 校对确认入库：把 fields 返回的字段按需修改后回填，可同时修正报告日期
curl -X POST "$BASE/reports/1/confirm" -H "Content-Type: application/json" \
  -d '{"report_date":"2026-12-01","fields":[{"id":1,"item_name":"总胆固醇","value_raw":"5.6","unit":"mmol/L","flag":"high"}]}'
# 返回 {"report_id":1,"inserted":1,"abnormal":1,"measured_at":"2026-12-01"}

# 查看健康时间线与单项趋势
curl "$BASE/timeline?member_id=1"
curl "$BASE/trends/TCHOL?member_id=1"

# 生成 AI 摘要并提问（回答带指标来源引用）
curl -X POST "$BASE/insights" -H "Content-Type: application/json" \
  -d '{"member_ids":[1],"start":"2025-01-01","end":"2026-12-31"}'
curl -X POST "$BASE/chat" -H "Content-Type: application/json" \
  -d '{"question":"今年总胆固醇有什么变化？","member_ids":[1]}'
```

## 已实现功能

### P0

- 成员档案：新增、查询、编辑、删除（级联清理关联数据）
- 指标录入：原值/数值双存、参考区间判定、人工修订与版本链
- 时间线：指标入库自动生成事件；趋势图；数据导出与全量删除
- 参考区间种子数据（含儿科区间）、Alembic 初始迁移、Docker Compose

### P1

- 报告上传后自动解析：PDF 文字层提取，扫描页/图片走 RapidOCR
- 调用模型前自动去标识化（姓名、证件号、电话、地址、医院）
- 模型按 JSON Schema 抽取指标，服务端解析数值/单位/参考区间并计算置信度
- 待校对字段入库，前端校对页支持逐行编辑、勾选与确认入库
- 确认后生成正式指标、时间线事件；低置信度字段高亮提示
- 解析状态轮询、失败原因展示；未配置 API Key 时给出明确提示

### P2

- AI 健康摘要：选择成员与时间范围生成趋势/异常/关注项，每条结论带编号来源；未配置 API Key 时用本地规则兜底
- AI 问答：聊天式提问，回答引用可悬停查看来源指标；调用前对问题与数据去标识化
- 就诊准备：生成需携带报告清单、可编辑的建议问题、近期异常指标变化，支持打印导出
- 所有 AI 功能常驻免责声明，不提供诊断或治疗方案

### P3

- 提醒随访：手动新增提醒、按异常指标自动生成复查提醒、完成/重启/删除
- 儿童生长曲线：身高/体重/头围月龄百分位趋势与数据表，成人自动拦截并提示
- 可穿戴导入：批量导入设备读数，按项目/月龄/性别匹配参考区间
- 儿科安全：12 岁以下仅匹配儿科区间，无对应儿科区间时一律不套用成人阈值
- 参考区间作为系统基础数据，全量删除后自动恢复，不随健康档案一起清除

### 模型配置

- 「工具 → 模型配置」页面可自行添加、编辑、启用模型，无需改 `.env` 或改代码
- 支持任意 OpenAI 兼容服务：内置 DeepSeek / OpenAI / 通义千问 / Kimi / 智谱 / 本地 Ollama 预设，也可自定义 `base_url` 与模型名
- 每个配置可设温度、测试连接、设为默认；密钥只存本机 SQLite，接口返回脱敏，编辑时留空即不修改
- AI 摘要、问答、就诊准备统一读取当前默认模型；未设密钥或连接失败回退本地规则
- 旧的 `DEEPSEEK_API_KEY` 环境变量会在首次启动自动迁移为一条默认配置（兼容旧部署）
- 模型配置属于设置项，不随「删除全部健康数据」清除，也不出现在数据导出中

## 核心原则

开发执行只认 v4.1，以下为最高约束（详见 [`docs/REQUIREMENTS-v4.1.md`](docs/REQUIREMENTS-v4.1.md) §0）：

1. **报告 = 唯一事实源**：手动录入不作为常规数据来源，仅用于校对修正。
2. **健康时间线 = 产品主轴 = 档案本体**：成员主页即该成员时间线档案，家庭总览即全家时间线流。
3. **分析建立在时间线历史数据上**：主打跨历史对比，不脱离历史数据凭空生成结论。

两条硬要求：

- **HR-1**：报告原件必须在系统内内嵌查看（PDF 翻页/缩放、图片 lightbox），禁止下载、禁止新窗口打开。
- **HR-2**：主导航 13 项、4 分组的名称/顺序/分组不变，仅弱化录入入口；未获认可的“导航收敛”方案禁止执行。

## 贡献指南

### 开发流程

1. **先产品，后代码**：任何新需求或问题，先用产品经理视角确认方案（数据血缘、校对策略、展示位置、兜底与隐私边界），再产出原型与交互；原型确认无误后才开始编码。不要在想法提出时直接改代码。
2. **以 v4 为准**：排期按 v4 §8 的 L0 → L1 → L2 → L3 推进；需求解释冲突时以 v4 为准，`ROADMAP-v3.md` 仅作追溯。
3. **安全门槛**：L0 数据地基必须通过 v4 §5 的回归基线后才能进入 L1。

### 分支与提交

- 默认分支为 `main`，上游为 `https://github.com/shuyinglp/family-doctor.git`（私有仓库）。
- 建议基于 `main` 新建特性分支，改动聚焦单一主题；提交信息用简短英文祈使句说明意图，例如 `Add local rule-based report extraction as no-model fallback`。
- 不要提交 `.env`、`data/`、`*.sqlite3`、`*.db` 及任何真实健康数据（已在 `.gitignore` 中排除）。

### 本地开发

```bash
# 后端热重载
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 前端开发（代理到 8000）
cd frontend && npm run dev

# 前端类型检查与构建
cd frontend && npm run build
```

后端/schema 变更后如需更新迁移：

```bash
alembic revision --autogenerate -m "描述本次变更"
alembic upgrade head
```

### 验证

```bash
# L0 回归基线（v4 §5）：全部达标退出码 0，否则退出码 1
python -m app.services.regression_l0
```

五项基线目标：需人工逐行判断字段数 ≤ 10、OTHER 占比 < 20%、指标日期正确率 100%、非数值记录 0 条、报告 `report_date` 无缺失。项目目前没有 pytest 单元测试套件，改动后端逻辑后请至少运行上述回归脚本并手动验证受影响界面。

### 提交 Pull Request

1. 说明改动的动机、对应的 v4 需求条目，以及是否影响数据血缘/时间线/隐私边界。
2. 附上验证结果（回归脚本输出、截图或录屏），并说明真实模型调用是否经过端到端验证。
3. 涉及界面改动时遵循现有视觉方向：精确、安静、带一点温度；纸感中性色 + 病历墨绿单一强调色；参考区间标尺作为签名细节。
4. 确认未包含真实健康数据、密钥或 `.env`。

## 约定

- 项目根目录：`family-doctor/`（`e:\AI\dev` 是各项目父目录，所有开发内容都在本项目目录内进行）
- 本地私有部署，健康数据不离开本机；调用云端模型前必须去标识化
- `data/`、`*.sqlite3`、`*.db`、`.env` 不入库
