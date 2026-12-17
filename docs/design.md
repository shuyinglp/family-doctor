# 家庭医生 Agent — 系统详细设计 v1.0

日期：2026-12-15
状态：P0 开发基线
依据：[PRD.md](PRD.md)、[requirements.md](requirements.md)、`prototype/index.html`

## 1. 范围与原则

本文档只定义后端与数据层的关键设计，界面见 PRD 与原型。四条不可妥协的原则：

1. **本地优先**：原始数据、结构化数据、密钥都留在本机；只有去标识化后的文本允许发往 DeepSeek。
2. **可追溯**：任何指标与 AI 结论都能回到具体报告的页码与字段。
3. **可纠错**：识别结果默认不直接生效，人工确认后才入库；纠错保留历史。
4. **儿童安全**：参考区间按测量时年龄与性别选择，无可靠区间时标记"无法判定"，禁止套用成人值。

## 2. 技术栈与部署结构

- 前端：React + TypeScript + Vite，构建产物由后端托管。
- 后端：Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / SQLite。
- 解析：PyMuPDF 提取文字层；扫描 PDF 与图片用 RapidOCR（中文）；DeepSeek `deepseek-chat` 做字段抽取与分析。
- 异步：P0/P1 用 FastAPI `BackgroundTasks` 单任务队列，量增大后再换任务队列。
- 部署：Docker Compose 单服务 + 数据卷，当前部署到本机，后续可迁 NAS。

目录结构：

```
family-doctor/
├── app/
│   ├── main.py                 # 应用入口，托管静态资源
│   ├── api/                    # members/reports/observations/timeline/insights/chat/settings
│   ├── services/               # parser/ocr/llm/deident/reference_range/insight
│   ├── models/                 # SQLAlchemy 模型
│   ├── schemas/                # Pydantic 请求/响应
│   ├── db.py                   # 数据库会话与初始化
│   └── config.py               # 读取 .env
├── frontend/                   # Vite 工程
├── migrations/                 # Alembic
├── data/                       # 本地数据，不入库
│   ├── uploads/                # 原始报告
│   └── db.sqlite3
├── docs/
└── prototype/
```

API Key 在「设置」页维护，存本机 SQLite `model_configs`（明文仅落盘本地，接口脱敏返回、不回传完整值）；`.env` 中的 `DEEPSEEK_API_KEY` 仅作为首次启动时兼容旧配置的迁入来源，禁止提交；`data/` 加入 `.gitignore`。

## 3. 数据模型

### 3.1 member — 家庭成员

`id`、`name`、`relation`、`gender`、`birth_date`、`blood_type`、`allergies`、`chronic_conditions`、`past_surgeries`、`note`、`archived`、`created_at`、`updated_at`。

年龄由 `birth_date` 计算，不存固定年龄。2 岁成员在界面上标注"儿科区间"。

### 3.2 report — 报告

`id`、`member_id`、`report_type`、`hospital`、`report_date`、`source_file`（相对 `data/uploads/` 的路径）、`file_hash`（SHA-256）、`page_count`、`parse_status`、`parse_error`、`created_at`、`updated_at`。

去重规则：`file_hash` 唯一；另有"同医院 + 同报告日期"的软提示，不强制拦截。

### 3.3 parse_job — 解析任务

`id`、`report_id`、`stage`、`status`、`error`、`retry_count`、`started_at`、`finished_at`。

阶段：`queued → extracting_text → ocr → extracting_fields → awaiting_review → confirmed → indexed`，失败进入 `failed`。任务失败只影响该报告。

### 3.4 extracted_field — 待校对字段

`id`、`job_id`、`item_name`、`value_raw`、`unit`、`ref_text`、`flag`、`confidence`、`page_no`、`region`、`confirmed`（布尔）。

识别结果先写这里，**不进入正式指标表**。用户确认或修订后才生成 `observation`。

### 3.5 observation — 正式指标

`id`、`member_id`、`report_id`、`item_code`、`item_name`、`category`、`value_raw`、`value_num`、`unit`、`ref_low`、`ref_high`、`ref_text`、`ref_source`、`flag`、`confidence`、`page_no`、`region`、`measured_at`、`created_at`、`updated_at`、`superseded_by_id`。

关键设计：

- `value_raw` 保留原文（如 `<0.01`、`阴性`），`value_num` 供趋势图计算；无法数值化时为空。
- 参考区间**随指标快照存储**：报告上印的区间优先；报告没印时按测量日期时的年龄与性别查 `reference_range`。区间标准以后会变，快照保证历史结论不被追溯改写。
- `ref_source` 取值 `report` / `reference_table` / `none`；为 `none` 时 `flag` 只能是 `unknown`。
- `flag`：`normal` / `high` / `low` / `unknown`；用户可覆盖系统判定。
- 纠错不覆盖原值：`superseded_by_id` 指向新记录，形成版本链，并写 `observation_edit_log`（旧值、新值、时间、原因）。

### 3.6 reference_range — 参考区间库

`id`、`item_code`、`category`、`age_min_month`、`age_max_month`、`gender`（`any/male/female`）、`low`、`high`、`text`、`source`、`created_at`。

查询条件：项目 + 性别 + 测量时月龄落在区间内。儿科区间必须独立于成人区间维护。2 岁儿童若查不到，则 `ref_source=none`、`flag=unknown`。

### 3.7 timeline_event — 时间线事件

`id`、`member_id`、`event_type`、`event_date`、`title`、`summary`、`report_id`、`created_at`。

事件类型：`checkup / visit / lab / imaging / medication / vaccine / hospitalization / surgery`。报告确认入库时自动生成 `lab` 或 `checkup` 事件。

### 3.8 insight 与 citation

`insight`：`id`、`member_id`、`scope_start`、`scope_end`、`content`、`evidence_json`、`model`、`created_at`、`invalidated_at`。

`evidence_json` 保存引用列表 `[{type: observation|report, id, label}]`，前端据此渲染「查看来源」。当被引用的指标被纠错时，对应 `insight` 置 `invalidated_at`，避免旧结论继续展示。

### 3.9 reminder

`id`、`member_id`、`type`、`due_date`、`content`、`status`。

## 4. 报告解析流水线

1. **上传**：写 `data/uploads/<uuid>.<ext>`，计算 SHA-256，创建 `report`（`parse_status=uploaded`）与 `parse_job`。
2. **文本提取**：PDF 用 PyMuPDF 逐页取文字层；若某页有效字符低于阈值，该页转图片走 OCR；纯图片直接 OCR。
3. **去标识化**：送入模型前剥离姓名、证件号、电话、住址、医院名称，只保留项目、数值、单位、参考区间、日期、年龄月龄、性别。
4. **字段抽取**：DeepSeek 按固定 JSON Schema 输出字段数组；服务端做数值解析、单位归一（`mmol/L`、`mg/dL`、`μmol/L` 等）、参考区间解析、异常标记推导，并计算置信度。
5. **待校对**：置信度 < 0.85 的字段标"需确认"；所有字段写入 `extracted_field`，状态 `awaiting_review`。
6. **人工确认**：用户逐行确认/修改后，生成 `observation`、更新 `report.parse_status=indexed`、生成时间线事件、标记相关 `insight` 失效。
7. **失败与重试**：解析失败保留原文与错误信息，最多重试 3 次；不影响其他报告。

状态转换必须由服务端驱动，前端只展示状态，不允许直接改库。

## 5. 去标识化与 AI 安全边界

**允许发往 DeepSeek**：项目名、结果值、单位、参考区间、检查日期、月龄、性别、脱敏后的报告文本。
**禁止外发**：姓名、身份证号、手机号、住址、医院名称、原始文件、成员关系、任何可识别个人身份的文本。

代称方案：一次请求内按成员 ID 顺序生成"成员 A/B/C/D/E"，映射只存在请求内存中，**不落库**、不写日志。返回给前端时保持代称，前端按同一顺序映射回姓名；回答中的引用标记只指向 ID，不携带身份信息。

Prompt 必须包含约束：只做健康信息整理，不给出诊断、处方或治疗方案；结论须附带可核对的指标依据。所有返回内容追加免责声明。

API Key 从本机 SQLite `model_configs` 读取，仅服务端使用；接口只返回脱敏值与是否已配置，不回传完整值、不写日志。

## 6. 模块与 API

后端按职责分层：`api/` 只做请求校验与响应，`services/` 承载业务规则，`models/` 只定义表结构。前端按原型九页组织，公共组件包括成员头像、状态徽标、指标表格、参考区间标尺、时间线卡片、引用标记。

主要接口：

| 方法 | 路径 | 用途 |
|---|---|---|
| GET/POST/PATCH | `/api/members` | 成员列表、建档、编辑、归档 |
| POST | `/api/reports` | 上传报告，触发解析 |
| GET | `/api/reports` | 报告列表与筛选 |
| GET | `/api/reports/{id}/fields` | 待校对字段 |
| POST | `/api/reports/{id}/confirm` | 确认入库 |
| GET | `/api/observations` | 按成员/指标查询结果 |
| GET | `/api/timeline` | 时间线事件 |
| GET | `/api/trends/{item_code}` | 单指标趋势数据 |
| POST | `/api/insights` | 生成健康摘要 |
| POST | `/api/chat` | 问答，返回带引用的回答 |
| GET/DELETE | `/api/data` | 导出/删除全部数据 |

## 7. 关键时序

**导入到入库**：上传 → 创建 job → 文本/OCR → 去标识化 → LLM 抽取 → 校验与置信度 → `awaiting_review` → 用户确认 → `observation` + 时间线事件 → `indexed`。

**AI 摘要**：选择成员与时间范围 → 读取已确认 `observation` → 去标识化 → DeepSeek → 解析结论与引用 → 写 `insight` → 前端按 `evidence_json` 渲染来源链接。

## 8. 错误与边界

- OCR 失败：保留原图，任务标记失败，可重试；不写入任何指标。
- LLM 返回非合法 JSON：重试一次；再失败则任务失败并提示人工录入。
- 单位无法归一：保留 `value_raw`，`value_num` 为空，趋势图跳过该点并标注。
- 儿童无匹配区间：`flag=unknown`，界面显示"无法判定"。
- 用户纠错：旧指标进版本链，相关 `insight` 失效并在界面提示重新生成。
- 日期精度：报告只有年月时，日期存当月 1 日，并标记精度不足；时间线按月聚合展示。

## 9. P0 实施清单

1. `app/db.py`、`models/`、`schemas/`、`config.py`，Alembic 初始迁移。
2. 成员 CRUD 接口与前端页面。
3. 报告上传接口、文件存储、去重、解析任务骨架（P0 先手动录入指标，解析留到 P1）。
4. 指标录入与查询、时间线、趋势图接口。
5. 数据导出/删除。
6. FastAPI 托管前端构建产物，Docker Compose 与本地运行脚本。

## 10. 待确认

1. 儿童生长曲线参考标准：WHO 或国内标准。
2. 常见体检机构的报告模板是否需要定制解析器；首版按通用 OCR + LLM。
3. 单位归一表需要覆盖的实际单位清单，待拿到真实报告后补充。
4. NAS 部署的访问范围，建议仅内网。
