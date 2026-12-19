# 智能家庭健康管理 Agent

> 当前版本：**v0.2.0**（2026-12-19）· 家庭健康档案 + 智能家庭医生

一个**本地优先**的家庭健康管理应用：把家庭成员的体检报告、就诊资料与日常测量收进同一份可追溯的健康档案，再让「智能家庭医生」在这个档案之上回答问题、执行操作（录入、提醒、改成员、改机构、生成就诊摘要），并为儿童提供 WHO 生长曲线。

**所有健康数据只存在本机**；调用云端大模型前会自动剥离姓名、证件号、电话、地址、医院等敏感信息。

---

## 一、这是一个什么产品

整个应用 = **一个智能家庭健康管理 Agent**。它由三层组成：

1. **档案层**：成员档案、体检报告（PDF / 图片）上传与解析、指标入库、健康时间线；
2. **理解层**：综合健康报告（异常提醒 / 关键指标变化 / 人体健康画像）、单项趋势、儿童 WHO 生长曲线；
3. **Agent 层**：智能家庭医生 —— 多轮对话 + 附件解读 + 可执行动作（录入测量、改成员信息、加/完成复查提醒、改体检机构、改参考区间、生成就诊摘要）+ 依据溯源 + 动态推荐问题。

**一句话定位**：一份不会丢的家庭健康档案 + 一个随时能问、还能替你改档案的家庭医生。

### 核心原则

1. **报告 = 唯一事实源**：报告导入的指标是权威数据；手动录入（对话口述）只作为补充（儿童儿保测量、日常自测等），且在修改同成员+同日期+同指标时按「修订」处理（旧值被标记取代，不产生重复点）。
2. **健康时间线 = 档案主轴**：所有体检事件（导入报告 / 手动录入的测量）都沉淀为时间线节点；成员主页给出概览，健康时间线给出全量。
3. **AI 结论可溯源**：智能医生的每条回答都附带「依据」（命中的指标 / 报告 / 日期），并常驻「不提供诊断、不开药」免责声明。
4. **原件系统内查看**：报告原件在应用内嵌查看（PDF 翻页 / 缩放、图片 lightbox），**不跳出浏览器、不下载**。
5. **AI 医生默认掌握全家**：不按成员下拉过滤，能按姓名 / 关系理解「张三的尿酸」「孩子最近怎么样」；问某位成员时聚焦加载该成员上下文（详情见设计文档）。
6. **类型不编造**：事件/数据类型只按用户明确说的来；不确定时先反问确认。

---

## 二、功能总览

| 模块 | 能力 |
| --- | --- |
| 家庭总览 | 4 个关键数字（成员 / 已归档报告 / 待校对报告 / 需关注指标）；「需要关注」与「待办」两栏等高并排；家庭成员卡片；全家健康时间线最近 4 条；页头快捷入口「问医生」「导入报告」 |
| 成员主页 | 健康历程（概览最近 4 条，共 N 条可跳时间线）；健康摘要（默认展开，AI 生成，含趋势 / 异常项 / 需关注）；需关注；复查提醒（按异常生成、完成 / 删除）；关键指标表 |
| 健康时间线 | 全量节点按月份分组；筛选（事件类型 / 节点类型）× 视图（聚合 / 平铺）；节点展开看指标数、异常数、报告摘要与原件；侧栏「事件分布」「报告原件」 |
| 综合报告 | 异常指标提醒（带历史趋势小图）→ 关键指标变化（每项一条迷你曲线）→ 人体健康画像（人体图 + 健康警示灯）；儿童成员首页直接展示 WHO 生长曲线 |
| 单项趋势 | 同一指标历次结果折线、参考区间色带、升降着色（红升绿降，非好坏判断）；儿童使用儿科独立区间 |
| 上传报告 | PDF / 图片导入；PDF 文字层提取 + 扫描页 RapidOCR；后台解析；未确认字段不进入时间线 |
| 报告与校对 | 报告列表（类型 / 日期 / 指标数 / 状态）；校对页逐行编辑、置信度标注、确认入库；报告总结（主检建议 / 异常解读 / 复查建议）可编辑可追溯 |
| 问医生 | 多任务并发对话（思考中可切会话 / 新对话）；历史会话检索；附件解读与导入；回答下方「依据」「复查提醒一键转」「导入到档案」；推荐问题按档案动态生成 |
| 就诊准备 | 生成携带报告清单、建议问题、近期异常指标变化（可导出 / 打印）；可从推荐问题进入 |
| 生长曲线（儿童） | WHO 0–5 岁 LMS 标准（身高 / 体重 / 头围三图并排），标准曲线常显；测量点悬停显示日期 / 数值 / 月龄 / 百分位 / Z 评分 |
| 设置 | 成员管理、参考区间管理、模型配置（OpenAI 兼容：DeepSeek / OpenAI / 通义 / Kimi / 智谱 / Ollama / 自定义）、数据导出与清空 |

### 智能医生能做什么（对话即操作）

| 你说 | 系统做的（actions 回执） |
| --- | --- |
| 「录入 2024.8.31 体重 4.1 身高 53 头围 34」 | `save_measurements` → 写入观察值、同步时间线体检节点；缺日期会反问，不编造 |
| 「把 2025.4.2 头围改成 43」 | 同成员+同日期+同指标按修订处理（旧值 superseded），不产生重复点 |
| 「这几次体检是在示例社区医院」/「把 11-14 报告的机构改成 XX 医院」 | `set_location` → 写入手动测量节点 `location` 或报告 `Report.hospital` |
| 「3 个月后复查血常规」 | `add_reminder` → 生成复查提醒 |
| 「血常规复查完成了」 | `reminder_status` → 完成 / 重新打开提醒 |
| 「把张三的血型改成 O」 | `update_member` |
| 「加一个成员：小明，子女，男，2024-08-01」 | `add_member` |
| 「把尿酸的参考区间改成 210–430」 | `set_reference_range` |
| 「给张三生成一份就诊摘要」 | `visit_digest` |

所有动作都会在执行后返回 `ok` / `message` 回执并显示在回答下方；未知类型、缺字段、找不到对象一律返回失败原因，不静默吞掉。

---

## 三、快速开始

### 前置条件

- Python 3.11+（含 venv / pip）
- Node.js 20+ 与 npm（仅前端开发 / 本地构建需要）
- 可选：Docker + Docker Compose
- 可选：云端模型 API Key（不填也可用本地规则兜底，或在应用内「设置 → 模型配置」里配）

### 本地开发

```bash
# 1. 虚拟环境
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate

# 2. 依赖（国内可加 -i https://pypi.tuna.tsinghua.edu.cn/simple）
python -m pip install -r requirements.txt -r requirements-p1.txt

# 3. 环境变量
cp .env.example .env      # Windows: copy .env.example .env
# 编辑 .env（DEEPSEEK_API_KEY 可留空，稍后在应用内配置模型）

# 4. 数据库迁移
python -m alembic upgrade head

# 5. 启动后端
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 6. 另开终端启动前端
cd frontend && npm install && npm run dev
```

- 前端开发模式：`http://127.0.0.1:5173`（API 代理到 8000）
- 后端统一托管前端：`cd frontend && npm run build` 后只启动后端，访问 `http://127.0.0.1:8000`
- 健康检查：`curl http://127.0.0.1:8000/api/health` → `{"status":"ok","version":"0.2.0"}`

`.env` 配置项：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 空 | 旧版兼容入口；首次启动自动迁移为一条默认模型配置 |
| `HOST` | `127.0.0.1` | 后端监听地址 |
| `PORT` | `8000` | 后端监听端口 |

> 更推荐在应用内「设置 → 模型配置」添加 / 启用模型：内置 DeepSeek、OpenAI、通义千问、Kimi、智谱、Ollama 预设，也可自定义 OpenAI 兼容服务；密钥只存本机 SQLite，接口返回脱敏；可设温度、推理强度、测试连接、设为默认。

### Docker 部署

```bash
cp .env.example .env
docker compose up --build -d      # 多阶段构建：Node 20 编译前端 + Python 3.11 运行后端
```

服务监听 `8000`，挂载 `./data` 作为数据卷；访问 `http://127.0.0.1:8000`。

### 验证

```bash
# 后端单元测试（无 pytest 依赖）
.venv/Scripts/python tests/run_tests.py        # Windows
python tests/run_tests.py                       # macOS / Linux

# 前端类型检查 + 构建
cd frontend && npm run build

# L0 回归基线（v4 §5）：需人工字段数 ≤ 10、OTHER 占比 < 20% 等
python -m app.services.regression_l0
```

---

## 四、使用流程

1. **添加成员**：设置 → 成员（姓名、关系、性别、出生日期、血型、过敏史、慢性病、手术史、备注）。
2. **导入报告**：上传 PDF / 照片 → 后台解析 → 在「报告与校对」逐行核对 → 确认入库，生成指标与时间线节点。
3. **对话录入**：直接对智能医生说「录入 2024.8.31 体重 4.1kg、身高 53cm、头围 34cm」；缺日期会反问；说「是在示例社区医院体检的」会写入体检机构。
4. **看档案**：家庭总览（全家速览）→ 成员主页（概览）→ 健康时间线（全量）→ 综合报告（异常 / 指标变化 / 健康画像，儿童额外展示生长曲线）。
5. **问医生**：任何页面可进「问医生」；可上传截图 / 报告让医生解读；回答下方可一键转复查提醒、导入到档案、查看依据。
6. **就诊准备**：生成一页「携带报告 + 建议问题 + 近期指标变化」，可打印 / 导出。

---

## 五、仓库结构

```text
family-doctor/
├── app/                         # FastAPI 后端
│   ├── main.py                  # 入口：路由挂载 / 静态前端 / 健康检查
│   ├── config.py                # 配置（DATA_DIR / DATABASE_URL / app_version…）
│   ├── db.py / models/          # SQLAlchemy 模型（Member / Report / Observation / TimelineNode / ChatMessage / Reminder / ModelConfig …）
│   ├── api/                     # 路由：members / reports / observations / timeline / trends / growth / health_profile /
│   │                            #       chat / reminders / insights / visit / wearable / models_config / reference_ranges / data
│   ├── services/                # 业务：parser / ai / assistant_actions / chat_meta / chat_suggestions / llm /
│   │                            #       timeline / growth / health_profile / knowledge / deident / units / values / report_type…
│   └── services/data/           # WHO 0–5 岁 LMS 数据（who_growth_lms.json）
├── frontend/                    # React 18 + TypeScript + Vite 单页应用（frontend/src/App.tsx + styles.css + api.ts）
├── migrations/                  # Alembic 迁移（0001 → 0013）
├── tests/                       # 单元测试（run_tests.py 自研运行器，23 个用例）
├── docs/                        # 需求文档 + 系统设计文档（唯一两份）+ CHANGELOG
├── prototype/                   # 静态交互原型（历史参考）
├── data/                        # 本机健康数据（SQLite、上传原件、对话附件），不入库
├── requirements.txt / requirements-p1.txt
├── Dockerfile / docker-compose.yml
└── README.md
```

---

## 六、文档

| 文档 | 说明 |
| --- | --- |
| [`docs/需求文档.md`](docs/需求文档.md) | **唯一需求文档**：产品定位、用户与场景、功能需求（含编号）、非功能与隐私约束、验收标准 |
| [`docs/系统设计文档.md`](docs/系统设计文档.md) | **唯一系统设计文档**：架构、数据模型、API、关键流程（Agent / 时间线 / 生长曲线 / 健康画像）、前端信息架构、部署与演进 |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | 版本变更记录（精简） |

> 从 v0.2.0 起，后续需求与设计变更**只在上面两份文档上持续更新**，不再新增 `REQUIREMENTS-vX` / `design-vX` / `PRD` 等版本化文档。旧的 v4.x / PRD / UX 评审等文档已删除（追溯历史见 CHANGELOG）。

---

## 七、API 速览

完整接口见运行后的 `/docs`（FastAPI 自动生成）。常用：

```bash
BASE=http://127.0.0.1:8000/api

GET   /health                          # {"status":"ok","version":"0.2.0"}
GET   /members | POST /members | PATCH /members/{id}
POST  /reports                         # multipart 上传（member_id / file），后台解析
GET   /reports/{id}/fields             # 校对字段
POST  /reports/{id}/confirm            # 确认入库
GET   /timeline?member_id=             # 时间线（event_type / node_kind / date 筛选）
GET   /growth/curve?member_id=         # 儿童 WHO 生长曲线整包
GET   /health-profile/{id}             # 综合报告：organs / findings / diff / numeric_changes / key_metrics
GET   /trends/{item_code}?member_id=
POST  /chat                            # 对话（后台生成；GET /chat/messages?session_id= 轮询）
GET   /chat/sessions                   # 会话列表
GET   /chat/suggestions                # 动态推荐问题（按当前档案实时生成）
POST  /reminders | POST /reminders/auto | PATCH /reminders/{id}
POST  /visit/prepare | POST /visit/digest
GET   /models | POST /models | POST /models/{id}/activate
GET   /data/export | DELETE /data?confirm=true
```

---

## 八、开发约定

### 分支与提交

- 默认分支 `main`，远端 `https://github.com/shuyinglp/family-doctor.git`（私有）。
- 提交信息用中文祈使句 + 版本号前缀，例如 `v5.31 家庭总览「需要关注/待办」两栏完全等高`。
- 不提交 `.env`、`data/`、`*.sqlite3`、`*.db` 及任何真实健康数据（已在 `.gitignore` 排除）。

### 验证清单

1. 后端：`python tests/run_tests.py`（当前 23/23 通过）；
2. 前端：`cd frontend && npm run build`（含 tsc 类型检查）；
3. 涉及迁移：`alembic revision --autogenerate -m "..."` + `alembic upgrade head`，并在迁移里写清不可逆的数据修正；
4. 涉及界面：用系统 Chrome 实测截图确认（不凭想象交付）；
5. 涉及 AI 行为：用真实模型跑一遍对话（动作回执 / 缺日期反问 / 代称还原）。

### 版本号

`app/config.py` 的 `app_version`、`frontend/package.json` 与 `package-lock.json` 三处保持一致；`/api/health` 返回当前版本。

---

## 九、已知边界

- 单家庭单机使用，无登录 / 权限体系（数据不出本机）；
- 智能医生依赖已配置的模型；未配置时回退本地规则兜底（无 AI 语义提取能力）；
- 回答采用「后台生成 + 轮询」，暂未实现 SSE 逐字流式输出；
- 儿童生长曲线只覆盖 0–5 岁（WHO LMS 0–60 月龄）；超出范围的测量仍列出数值但不给百分位；
- 育儿 / 营养等通用建议仅供参考，不构成诊断。

---

## 十、变更记录入口

- 版本变更：见 [`docs/CHANGELOG.md`](docs/CHANGELOG.md)
