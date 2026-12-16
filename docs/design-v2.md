# 家庭医生 Agent — 健康时间线重构 系统详细设计 v2.0

| 项目 | 内容 |
|---|---|
| 版本 | v2.0（对应 PRD-v2.1 定稿） |
| 日期 | 2026-12-16 |
| 状态 | 交工程实现 |
| 唯一产品依据 | `docs/PRD-v2.md`（v2.1） |
| 基线参考 | `docs/design.md`（v1）、`docs/requirements.md`（v1）、`docs/DECISIONS-pending.md` |
| 配套文件 | `docs/TASKS-v2.md`（任务分解）、`docs/class-diagram.mermaid`、`docs/sequence-diagram.mermaid` |
| 变更性质 | 数据模型与信息架构重构；**不改技术栈、不改隐私约束** |

> 本文只定义"怎么做"。产品语义以 PRD-v2.1 为准；凡本文与 v1 design 冲突，以本文为准，未提及部分沿用 v1。

---

## 1. 实现方案与选型

### 1.1 核心技术难点

| # | 难点 | 应对 |
|---|---|---|
| N1 | 两类节点（点/段）既要统一查询，又要形态清晰 | 一张 `timeline_nodes` 表 + `node_kind` 鉴别列 + SQLAlchemy single-table inheritance；详见 §3.1 |
| N2 | 报告 1:1 绑定节点 + 单一归属，且双视图不能重复计数 | `report_id` 部分唯一索引；`parent_episode_id` 单值自引用外键；双视图纯前端展示，API 只给一份数据 |
| N3 | `end_status` 三态与 `end_date` 的合法组合 | 服务层校验 + 数据库 `CHECK` 双层兜底（SQLite 建表时一次性带齐） |
| N4 | 三级精度且不得显示虚假"1日" | 存 `YYYY-MM-01` / `YYYY-01-01` + 精度标记（D9）；API 返回原值+精度，格式化全部在前端 `formatDate` |
| N5 | 存量 `TimelineEvent` 无损迁移、外观零回归 | 新增表 + 回填 + **保留旧表作回滚备份**；代码同批次切换；`date_precision='day'` |
| N6 | 段内反向聚合 + 报告摘要 + 原件 URL 一次返回 | 服务层 2~3 条 SQL 在内存拼装，避免 N+1；`file_url` 由服务端拼好 |

### 1.2 技术栈（沿用，零新增依赖）

| 层 | 现状 | 本次决策 |
|---|---|---|
| 前端 | React + TS + Vite，无 UI 框架，手写 CSS | **沿用**。不引入 MUI/Antd，时间线卡片按原型手写组件 |
| 后端 | Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / SQLite | **沿用** |
| ORM 映射 | Declarative + `Mapped[]` | **沿用**，新增类用 single-table inheritance |
| PDF/图片原件预览 | 无 | **不新增依赖**：PDF 用 `<iframe src="/api/reports/{id}/file#page=N">`（浏览器原生翻页/缩放/`#page` 跳页），图片用 `<img>`；后端 `GET /api/reports/{id}/file` 已存在，无需改动 |
| 异步 | BackgroundTasks | **沿用**（报告解析流水线不改） |

> **结论：无需新增任何三方包、无需改技术栈。** 原件跳页依赖主流浏览器原生 PDF 查看器对 `#page=N` 的支持（Chrome/Edge/Firefox 均支持）。若日后需要抽屉内定制缩放/缩略图，再评估引入 `pdfjs-dist`（非本次范围）。

### 1.3 架构模式与分层

沿用 v1 分层并强化 services 层，避免 `api/` 直接写业务：

```
api/timeline.py       请求校验、路由、响应（薄）
   ↓
services/timeline.py  节点生成/查询聚合/归段推荐/校验留痕（厚，新增）
   ↓
models/entities.py    表结构 + 约束（薄）
```

- `observations.py` / `reports.py` 的 `_sync_timeline` 逻辑抽到 `services/timeline.py`，消除 `reports.py → observations.py` 的跨模块 import，避免循环依赖。
- 前端按"容器组件 + 展示组件"拆分：`TimelineBoard`（数据/筛选/视图状态）→ `EpisodeCard` / `PointNodeCard` / `ReportPreviewDrawer`。

### 1.4 关键方案抉择一览

| 决策 | 结论 | 主要理由 |
|---|---|---|
| TimelineNode 物理落地 | **单表 + 可空字段 + `node_kind` 判别** | 迁移最省事、列表一次查询、SQLite 友好；详见 §3.1 |
| ORM 表达 | SQLAlchemy single-table inheritance（`TimelineNode` 基类 + `PointEvent`/`Episode` 子类） | 一张表但类型清晰、多态友好 |
| 双视图 | **纯前端展示层**，API 数据结构不因视图改变 | 数据唯一、不重复计数（FR-T06/D2 硬约束） |
| 旧 `timeline_events` 表 | **保留为备份，不 drop** | 回滚零风险；代码冻结不再写入 |
| 原件跳页 | iframe `#page=N`，零依赖 | 最小改动、本地私有部署合规 |

---

## 2. 文件清单

> 性质：**新增** / **重写** / **小改** / **文档**

### 2.1 后端

| 文件（相对项目根） | 性质 | 改动要点 |
|---|---|---|
| `app/models/entities.py` | 小改 | 新增 `TimelineNode`/`PointEvent`/`Episode`；`TimelineEvent` 标记 deprecated 但**保留**（供 0001 建旧表与回滚） |
| `app/models/__init__.py` | 小改 | 导出 3 个新模型，保留 `TimelineEvent` 导出 |
| `app/schemas/__init__.py` | 小改 | 新增 `TimelineNodeOut`/`ReportBriefOut`/`TimelineListOut`/`TimelineNodeCreate`/`TimelineNodeUpdate`/`EpisodeCandidateOut`；`TimelineEventOut` 保留兼容 |
| `app/services/timeline.py` | **新增** | `ensure_report_node` / `query_nodes` / `create_node` / `update_node` / `delete_node` / `episode_candidates` / `validate_node` |
| `app/api/timeline.py` | **重写** | 列表接口扩展筛选；新增节点 CRUD、归段候选、单节点详情 |
| `app/api/observations.py` | 小改 | `_sync_timeline` 改为委托 `services.timeline.ensure_report_node`；移除本地实现 |
| `app/api/reports.py` | 小改 | 调整 import；确认入库/导入完成后调用报告节点生成 |
| `app/services/purge.py` | 小改 | 清理 `TimelineNode` 替代/补充 `TimelineEvent` |
| `app/api/data.py` | 小改 | 导出增加 `timeline_nodes`（数据管理完整性，FR-T14 前置） |
| `migrations/versions/0006_timeline_nodes.py` | **新增** | 建表 + 回填 + 索引 + 幂等守卫（详见 §4） |

### 2.2 前端

| 文件 | 性质 | 改动要点 |
|---|---|---|
| `frontend/src/api.ts` | 小改 | 新增 `TimelineNodeOut`/`ReportBriefOut`/`TimelineListOut`/`TimelineQuery`/`EpisodeCandidateOut` 类型与 5 个请求函数 |
| `frontend/src/App.tsx` | 小改 | 一级导航新增「健康时间线」；成员页 Tab 复用 `TimelineBoard`；总览"最近动态"接跨成员时间线 |
| `frontend/src/components/timeline/types.ts` | **新增** | 前端类型与枚举常量（与后端对齐） |
| `frontend/src/components/timeline/TimelineBoard.tsx` | **新增** | 容器：筛选栏 + 年月分组 + 跨度带 + 聚合/平铺切换（localStorage）+ 数据源 |
| `frontend/src/components/timeline/FilterBar.tsx` | **新增** | 成员/类型/日期/节点类型/视图筛选 |
| `frontend/src/components/timeline/EpisodeCard.tsx` | **新增** | 段卡片：跨度带、三态文案、段内时间轴 + 报告清单、空状态 |
| `frontend/src/components/timeline/PointNodeCard.tsx` | **新增** | 时间点卡片：精度文案、指标摘要、归属徽标、查看原件 |
| `frontend/src/components/timeline/ReportPreviewDrawer.tsx` | **新增** | `<iframe>` PDF 整份/`#page=N` 跳页；`<img>` 图片；翻页/缩放/关闭 |
| `frontend/src/components/timeline/NodeCreateDialog.tsx` | **新增** | 时间点/时间段创建编辑表单（含精度、`end_status`、归属选择） |
| `frontend/src/utils/date.ts` | **新增** | `formatDate(date, precision)`、`formatSpan(start,end,...)`、`monthKey(date)` |
| `frontend/src/styles.css` | 小改 | 时间线轴、跨度带、徽标、抽屉样式 |

### 2.3 文档

| 文件 | 性质 |
|---|---|
| `docs/design-v2.md` | **新增**（本文） |
| `docs/TASKS-v2.md` | **新增** |
| `docs/class-diagram.mermaid` / `docs/sequence-diagram.mermaid` | **新增**（图抽取） |

---

## 3. 数据模型设计

### 3.1 TimelineNode 统一抽象的落地方式（选型论证）

三选项对比：

| 方案 | 迁移成本 | 列表查询 | 约束表达 | 结论 |
|---|---|---|---|---|
| A 单表 + 可空字段 + 判别列 | **最低**（一行搬一行） | **一次 SELECT** | CHECK 表达式即可 | ✅ **采用** |
| B Joined 继承（父表 + 点/段子表） | 高（每节点插 2 行，ID 对齐复杂） | 需 JOIN 或多次查询 | 跨表约束难 | ❌ |
| C 两张独立表 + 应用层 union | 中 | 两次查询 + 排序合并 | 无法统一排序/分组 | ❌ |

**采用方案 A**，物理一张 `timeline_nodes` 表；ORM 用 single-table inheritance 映射为 `TimelineNode`（基类，`polymorphic_on=node_kind`）、`PointEvent`（`polymorphic_identity='point'`）、`Episode`（`polymorphic_identity='episode'`）。

采用理由：
1. **存量迁移最省事**：`timeline_events` 一行 = 一个时间点节点，字段平移即可，`report_id` 1:1 天然保留，回填 SQL 简短、出错概率最低（迁移是本次最大风险）。
2. **列表一次查询**：FR-T01 要求一次返回两类节点；单表一次 SELECT + 一次自关联聚合即可，无需 JOIN，SQLite 上性能最稳。
3. **排序/分组统一**：点按 `event_date`、段按 `start_date`，可在应用层用统一 `sort_key` 排序；年月分组键一致。
4. **空间代价可忽略**：SQLite 动态类型 + NULL 不占空间；字段总数约 16，完全可控。
5. **约束靠 CHECK 兜底**：见 §3.4，SQLite 支持 CHECK，可硬性杜绝非法组合。
6. ORM 层用继承保留类型语义，兼顾"物理简单 + 代码清晰"。

### 3.2 类图（数据模型 + 服务）

```mermaid
classDiagram
    class Member {
        +int id
        +str name
        +date birth_date
        +bool archived
    }
    class Report {
        +int id
        +int member_id FK
        +str report_type
        +date report_date
        +str source_file
        +int page_count
    }
    class TimelineNode {
        <<abstract / STI root>>
        +int id PK
        +int member_id FK
        +str node_kind "point|episode"
        +str title
        +str summary
        +str source "auto|manual"
        +datetime created_at
        +datetime updated_at
    }
    class PointEvent {
        +date event_date
        +str date_precision "day|month|year"
        +str event_type
        +int report_id FK "UNIQUE 部分索引 -> 1:1"
        +int parent_episode_id FK "NULL=零散"
    }
    class Episode {
        +date start_date
        +date end_date
        +str start_precision
        +str end_precision
        +str end_status "ongoing|ended_unknown|ended_dated"
        +str episode_type
    }
    class Observation {
        +int id
        +int report_id FK
        +int page_no
        +str flag
        +date measured_at
    }
    class TimelineService {
        +ensure_report_node(db, report) PointEvent
        +query_nodes(db, filters) list~TimelineNodeOut~
        +create_node(db, payload) TimelineNode
        +update_node(db, id, payload) TimelineNode
        +delete_node(db, id) void
        +episode_candidates(db, member_id, report_date) list~Episode~
        +validate_node(node) void
        -_reverse_aggregate(db, episodes) dict
        -_report_brief(db, report_ids) dict
    }
    class TimelineAPI {
        +list_events(query, db) TimelineListOut
        +create_node(payload, db) TimelineNodeOut
        +patch_node(id, payload, db) TimelineNodeOut
        +delete_node(id, db) void
        +candidates(member_id, report_date, db) list~EpisodeCandidateOut~
    }

    Member "1" --> "0..*" TimelineNode : 拥有(member_id, CASCADE)
    Member "1" --> "0..*" Report : 拥有(member_id, CASCADE)
    TimelineNode <|-- PointEvent : STI node_kind=point
    TimelineNode <|-- Episode : STI node_kind=episode
    Report "1" --> "0..1" PointEvent : report_id 1:1
    TimelineNode "0..*" --> "0..1" TimelineNode : parent_episode_id (指向 Episode, SET NULL)
    Episode "1" --> "0..*" PointEvent : 反向聚合(parent_episode_id)
    Report "1" --> "0..*" Observation : 产生指标
    TimelineAPI --> TimelineService : 调用
    TimelineService --> TimelineNode : 读写
    TimelineService --> Report : 读摘要
```

### 3.3 表字段定义：`timeline_nodes`（新表）

| 字段 | 类型 | 可空 | 默认 | 约束/索引/外键 | 说明 |
|---|---|---|---|---|---|
| `id` | INTEGER PK | 否 | 自增 | — | 回填保留原 `timeline_events.id` |
| `member_id` | INTEGER | 否 | — | FK→`members.id` **ON DELETE CASCADE**；`ix_tn_member` | 成员 |
| `node_kind` | VARCHAR(16) | 否 | — | CHECK in ('point','episode')；`ix_tn_kind` | 判别列，决定卡片形态 |
| `title` | VARCHAR(128) | 否 | `''` | — | 标题 |
| `summary` | TEXT | 否 | `''` | — | 摘要 |
| `source` | VARCHAR(16) | 否 | `'auto'` | CHECK in ('auto','manual') | 来源留痕（FR-M04） |
| `created_at` | DATETIME | 否 | now | — | 回填取原值 |
| `updated_at` | DATETIME | 否 | now | onupdate=now | 归属/编辑留痕时间 |
| `event_date` | DATE | 是 | — | `ix_tn_event_date` | **point 专有**；precision=month/year 存 1 日 |
| `date_precision` | VARCHAR(8) | 是 | `'day'` | CHECK in ('day','month','year') | **point 专有**；三级精度 |
| `event_type` | VARCHAR(32) | 是 | — | CHECK（point）in 七类 | **point 专有** |
| `report_id` | INTEGER | 是 | — | FK→`reports.id` **ON DELETE CASCADE**；**`uq_tn_report` UNIQUE WHERE report_id IS NOT NULL** | **point 专有，1:1 锚点**；手动节点为 NULL |
| `parent_episode_id` | INTEGER | 是 | NULL | FK→`timeline_nodes.id` **ON DELETE SET NULL**；`ix_tn_parent` | **point 专有**；NULL=零散，非空=唯一归属段 |
| `start_date` | DATE | 是 | — | `ix_tn_start_date` | **episode 专有**；可空（PRD §2.4） |
| `end_date` | DATE | 是 | — | — | **episode 专有**；仅 ended_dated 必填 |
| `start_precision` | VARCHAR(8) | 是 | `'day'` | CHECK in ('day','month','year') | **episode 专有** |
| `end_precision` | VARCHAR(8) | 是 | `'day'` | CHECK in ('day','month','year') | **episode 专有** |
| `end_status` | VARCHAR(24) | 是 | — | CHECK in ('ongoing','ended_unknown','ended_dated') | **episode 专有**；取代 `is_ongoing` |
| `episode_type` | VARCHAR(32) | 是 | — | CHECK（episode）in ('hospitalization','illness','rehab','other') | **episode 专有** |

**索引汇总**

| 索引名 | 列 | 类型 | 用途 |
|---|---|---|---|
| `uq_tn_report` | `report_id` | UNIQUE **部分索引** `WHERE report_id IS NOT NULL` | 强制报告↔节点 1:1；手动节点多 NULL 不冲突 |
| `ix_tn_member` | `member_id` | 普通 | 按成员筛选 |
| `ix_tn_kind` | `node_kind` | 普通 | 节点类型筛选 |
| `ix_tn_event_date` | `event_date` | 普通 | 点排序/年月分组/日期范围 |
| `ix_tn_start_date` | `start_date` | 普通 | 段排序/日期范围 |
| `ix_tn_parent` | `parent_episode_id` | 普通 | 段内反向聚合 |

### 3.4 CHECK 约束（建表时一次性带齐，SQLite 无法后加）

```sql
-- 1) node_kind 形态互斥：point 与 episode 专有字段不可混用
--    用两条 CHECK 表达互斥（IF node_kind THEN 专有字段就位、他类字段为空）
CHECK (node_kind <> 'point' OR (event_date IS NOT NULL
       AND start_date IS NULL AND end_date IS NULL AND end_status IS NULL
       AND episode_type IS NULL AND start_precision IS NULL AND end_precision IS NULL))
CHECK (node_kind <> 'episode' OR (start_date IS NOT NULL AND end_status IS NOT NULL
       AND event_date IS NULL AND date_precision IS NULL AND event_type IS NULL
       AND report_id IS NULL AND parent_episode_id IS NULL))

-- 2) end_status 与 end_date 合法组合（仅 episode 生效）
CHECK (node_kind <> 'episode' OR (
  (end_status = 'ended_dated' AND end_date IS NOT NULL) OR
  (end_status IN ('ongoing','ended_unknown') AND end_date IS NULL)
))

-- 3) 精度、枚举值域
CHECK (date_precision  IS NULL OR date_precision  IN ('day','month','year'))
CHECK (start_precision IS NULL OR start_precision IN ('day','month','year'))
CHECK (end_precision   IS NULL OR end_precision   IN ('day','month','year'))
CHECK (node_kind IN ('point','episode'))
```

> 说明：`parent_episode_id` 必须指向 `node_kind='episode'` 的节点——SQLite 外键无法约束被引用行的列值，**由服务层 `validate_node` 强校验**，并在 §4 迁移中提供可选触发器兜底。

### 3.5 四大语义的落点对照

| 用户决策 | 落点 |
|---|---|
| **Report 1:1** | `timeline_nodes.report_id` + `uq_tn_report` 部分唯一索引；FK ON DELETE CASCADE（删报告连带删报告节点）；`reports` 表**不改结构** |
| **单一归属** | `timeline_nodes.parent_episode_id` 单值自引用 FK；无 `timeline_node_reports` 表（该表在 v1/v2 均不存在，本次是"不引入"而非"删除"）；取消归属 = 置 NULL；段删除 = SET NULL 回零散 |
| **end_status 约束** | `end_status` 字段 + §3.4 CHECK 2 + 服务层校验；无 `is_ongoing` 布尔 |
| **三级精度** | `date_precision`/`start_precision`/`end_precision`；D9 存储（month→当月1日，year→当年1月1日）；格式化在前端 `formatDate` |

### 3.6 排序与聚合约定

- 排序键：`sort_key = event_date (point) / start_date (episode)`，倒序；NULL 排最后；同键按 `id` 倒序。
- 年月分组键：`monthKey(sort_key)`；跨月段归入**起始月**（D1/D3）。
- 段内反向聚合：`SELECT * FROM timeline_nodes WHERE parent_episode_id IN (:episode_ids)`，按 `event_date` 倒序形成"段时间轴 + 报告清单"。
- 计数去重：`report_count`/`abnormal_count` 以 `report_id` 去重（一个报告只算一次），双视图不改变计数。

---

## 4. 迁移方案（高风险，重点）

新增 `0006_timeline_nodes.py`，`down_revision = "0005_observation_unique_item_name"`。

### 4.1 Upgrade 步骤（严格顺序）

| 步 | 动作 | 细节与注意 |
|---|---|---|
| 1 | 幂等守卫 | `sa.inspect(bind).get_table_names()`；若 `timeline_nodes` 已存在则跳过建表（支持重复执行） |
| 2 | **建表** | `op.create_table('timeline_nodes', ...)`：**必须一次性带齐 §3.4 全部 CHECK、FK、列**；SQLite 无法后加 CHECK，缺字段只能重建表 |
| 3 | 建索引 | 5 个普通索引 + 1 个部分唯一索引（`sqlite_where=text('report_id IS NOT NULL')`）；**在回填并去重之后建 UNIQUE 索引**更稳妥（见步 5） |
| 4 | **回填** | `INSERT INTO timeline_nodes (id, member_id, node_kind, title, summary, source, created_at, event_date, date_precision, event_type, report_id, parent_episode_id) SELECT id, member_id, 'point', title, COALESCE(summary,''), 'auto', created_at, event_date, 'day', event_type, report_id, NULL FROM timeline_events;` 精确列清单，不依赖列顺序 |
| 5 | 去重防御 | 回填前按 `report_id`（非空）与 `(member_id,event_date)`（report_id 空）分组，仅保留每组一行（`ROW_NUMBER()`，SQLite 3.25+）；防止存量异常重复触发唯一索引失败 |
| 6 | 修正自增序列 | 回填保留原 id 后：`UPDATE sqlite_sequence SET seq=(SELECT MAX(id) FROM timeline_nodes) WHERE name='timeline_nodes';` |
| 7 | **保留旧表** | **不 drop `timeline_events`**；冻结为备份。代码层同批次停止写入旧表 |
| 8 | 校验（可选） | 迁移后断言：`COUNT(timeline_nodes where node_kind='point') == COUNT(timeline_events)`；报告关联数一致 |

### 4.2 Downgrade 步骤（无损回滚）

| 步 | 动作 |
|---|---|
| 1 | `op.drop_index(...)` 删除 6 个索引 |
| 2 | `op.drop_table('timeline_nodes')` |
| 3 | 旧表 `timeline_events` 从未被删除，**数据完整保留**，代码回退到 v1 即恢复 |

### 4.3 风险清单与缓解

| 风险 | 等级 | 缓解 |
|---|---|---|
| **新旧代码切换不同步导致数据分裂**（新代码写 `timeline_nodes`、旧代码写 `timeline_events`） | 🔴 最高 | 迁移脚本 + 所有引用 `TimelineEvent` 的代码（models/schemas/timeline/observations/reports/purge/data + 前端）**同一批次发布**；发布窗口内暂停服务；凡 `grep -r TimelineEvent` 命中的写入点必须在同批次清零 |
| CHECK 约束建表时遗漏，后续无法补 | 🔴 高 | 建表前用 §3.4 清单逐条 review；在测试库先跑一遍 `alembic upgrade head` + 非法数据插入用例 |
| 存量 `report_id` 重复导致唯一索引失败 | 🟠 中 | 步 5 去重；先 `SELECT report_id, COUNT(*) FROM timeline_events WHERE report_id IS NOT NULL GROUP BY report_id HAVING COUNT(*)>1` 摸底 |
| 外观回归（精度显示、排序变化） | 🟠 中 | 回填 `date_precision='day'` 保证文案不变；前端 `formatDate` 对 day 输出原 `YYYY-MM-DD`；回归对比迁移前后截图 |
| `parent_episode_id` 指向非段节点 | 🟡 低 | 服务层校验；可选触发器：`BEFORE INSERT/UPDATE ... WHEN NEW.parent_episode_id IS NOT NULL AND (SELECT node_kind FROM timeline_nodes WHERE id=NEW.parent_episode_id)<>'episode' BEGIN SELECT RAISE(ABORT,...); END` |
| 新库全新安装（无旧表）跑迁移链 | 🟡 低 | 步 1 幂等守卫 + 保留 `TimelineEvent` 模型类使 0001 的 `create_all` 仍建旧表；空表回填 0 行属正常 |

> **发布建议**：先在 `data/db.sqlite3` 的副本上演练 `upgrade → 校验 → downgrade → 再 upgrade`，确认无损后再对生产库执行；保留一份迁移前数据库文件备份。

---

## 5. API 设计

### 5.1 接口总览

| 方法 | 路径 | 用途 | 性质 |
|---|---|---|---|
| GET | `/api/timeline` | 时间线列表（两类节点 + 聚合 + 摘要 + 原件 URL） | **重写扩展** |
| GET | `/api/timeline/nodes/{id}` | 单节点详情 | 新增 |
| POST | `/api/timeline/nodes` | 创建时间点/时间段节点 | 新增 |
| PATCH | `/api/timeline/nodes/{id}` | 编辑节点（含归属变更） | 新增 |
| DELETE | `/api/timeline/nodes/{id}` | 删除节点（报告节点禁删，见 §9） | 新增 |
| GET | `/api/timeline/episode-candidates` | 按报告日期推荐归属段（FR-T10） | 新增 |
| GET | `/api/reports/{id}/file` | 原件整份/跳页 | **复用，不改** |

### 5.2 `GET /api/timeline`（核心）

**Query 参数**

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `member_id` | int \| None | None | None=跨成员（支撑 FR-T11 与一级导航"全部成员"） |
| `event_type` | str \| None | None | 时间点类型筛选 |
| `episode_type` | str \| None | None | 段类型筛选 |
| `node_kind` | 'point' \| 'episode' \| None | None | FR-T05 节点类型筛选 |
| `date_from` / `date_to` | date \| None | None | FR-T05 日期范围；段按 `start_date` 过滤 |
| `view` | 'grouped' \| 'flat' | 'grouped' | **仅用于前端提示；API 返回数据不随视图改变** |
| `limit` | int | 200 | 上限 |

**响应** `TimelineListOut`

```
{
  "total": 12,
  "nodes": [ TimelineNodeOut, ... ]     // 扁平数组，已按 sort_key 倒序；含段内报告节点
}
```

**`TimelineNodeOut` 字段要点**

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` / `node_kind` / `member_id` / `title` / `summary` / `source` / `created_at` | — | 通用 |
| `event_date` / `date_precision` / `event_type` / `report_id` / `parent_episode_id` | — | point 有值，episode 为 null |
| `report` | `ReportBriefOut \| null` | 报告节点的报告摘要（一次返回，FR-T01/F08） |
| `observation_count` / `abnormal_count` | int | 该报告的指标数/异常数（去重） |
| `start_date` / `end_date` / `start_precision` / `end_precision` / `end_status` / `episode_type` | — | episode 有值，point 为 null |
| `span_days` | int \| null | 段跨度天数；ongoing 用今天，ended_unknown 为 null |
| `report_count` / `abnormal_count` | int | 段内反向聚合的报告数/异常数（去重，唯一计数） |
| `reports` | `list[ReportBriefOut]` | **段内报告清单**（按 `event_date` 倒序），每项带 `node_event_date`/`node_date_precision`，供段时间轴渲染 |

**`ReportBriefOut`**

| 字段 | 说明 |
|---|---|
| `id` / `report_type` / `original_name` / `report_date` / `hospital` / `page_count` | 报告元信息 |
| `node_id` | 对应报告节点 id（供归属徽标跳转） |
| `abnormal_count` | 该报告异常指标数 |
| `file_url` | `/api/reports/{id}/file`（服务端拼好，前端直接跳页用 `#page=N`） |

### 5.3 节点 CRUD 与归段

**`POST /api/timeline/nodes`** — body `TimelineNodeCreate`（判别式）

| `node_kind` | 必填 | 选填 |
|---|---|---|
| `point` | `event_date`, `date_precision`, `event_type`, `title` | `summary`, `parent_episode_id`, `source='manual'` |
| `episode` | `start_date`, `episode_type`, `end_status`, `title` | `end_date`（ended_dated 时必填）, `start_precision`, `end_precision`, `summary` |

- 服务端强制 `source='manual'`；`report_id` 不接受客户端传入（仅报告入库链路生成）。
- 不合法组合（如 `end_status=ongoing` 却传 `end_date`）返回 **422**，错误信息指明字段。

**`PATCH /api/timeline/nodes/{id}`** — body `TimelineNodeUpdate`（所有字段可选）
- 归属变更：`parent_episode_id` 可设为段 id 或 null；服务端校验目标存在且 `node_kind='episode'`，否则 422/404。
- 段节点不可设置 `parent_episode_id`（D5 不嵌套）。
- 更新 `updated_at`；留痕（§8）。

**`DELETE /api/timeline/nodes/{id}`**
- 报告节点（`report_id` 非空）**禁止删除** → 409，提示删除对应报告。
- 段节点删除 → 其下节点 `parent_episode_id` 由 FK `SET NULL` 自动回零散区（无损）。
- 手动节点可直接删除。

**`GET /api/timeline/episode-candidates?member_id=&report_date=`** — 返回覆盖 `report_date` 的段：
- 条件：`member_id` 匹配、`start_date <= report_date`、且（`end_status='ongoing'` 或 `end_date >= report_date` 或 `end_status='ended_unknown'` 视为日期未知不排除）。
- 结果按 `start_date` 倒序，含 `id/title/episode_type/start_date/end_date/end_status`。
- 前端在"导入校对完成页"调用，用户确认/改选/"不关联"，最终走 PATCH 写 `parent_episode_id`。

### 5.4 双视图的 API 策略（明确）

**API 不因 `view` 改变返回数据**。列表接口永远返回全部节点（含已归段的报告节点）及其 `parent_episode_id` 与段内 `reports` 摘要。前端：

- `view='grouped'`（默认）：从主轴隐藏 `parent_episode_id != null` 的报告节点，仅在 `EpisodeCard` 内展示。
- `view='flat'`：主轴显示所有节点，归属节点带"住院期间/病程期间"徽标（点击跳段卡片）。

两视图共用同一份 API 数据，**不产生重复归属或重复计数**（FR-T06/D2 硬约束）。`view` 状态存 localStorage。

---

## 6. 程序调用流程（时序图）

### 6.1 导入报告生成节点并自动推荐归段（FR-T10）

```mermaid
sequenceDiagram
    participant FE as 前端(导入校对页)
    participant RA as ReportsAPI
    participant PS as Parser(BackgroundTasks)
    participant TS as TimelineService
    participant TA as TimelineAPI
    participant DB as SQLite

    FE->>RA: POST /api/reports (上传 PDF/图片)
    RA->>DB: 创建 Report + ParseJob
    RA-->>FE: 201 Report
    RA->>PS: process_report(report_id) 异步
    PS->>DB: 写入 ExtractedField(awaiting_review)
    FE->>RA: POST /api/reports/{id}/confirm (人工校对)
    RA->>DB: 生成 Observation(降噪/去重)
    RA->>TS: ensure_report_node(db, report)
    TS->>TS: validate_node(point 形态)
    TS->>DB: INSERT TimelineNode(point, report_id=report.id, parent_episode_id=NULL)
    Note over TS,DB: report_id 部分唯一索引保证 1:1；重复调用幂等
    RA->>DB: report.parse_status='indexed'
    RA-->>FE: 200 Report
    FE->>TA: GET /api/timeline/episode-candidates?member_id&report_date
    TA->>DB: 查询区间覆盖 report_date 的 Episode
    TA-->>FE: 候选段列表(可为空)
    alt 用户确认某段 / 改选其他段
        FE->>TA: PATCH /api/timeline/nodes/{nodeId} {parent_episode_id: X}
        TA->>TS: update_node(校验 X 为 episode)
        TS->>DB: UPDATE parent_episode_id, updated_at
        TA-->>FE: 200 更新后节点
    else 用户选择"不关联"
        FE->>TA: PATCH {parent_episode_id: null} 或跳过(默认已 null)
    end
```

### 6.2 时间线列表查询（含段内聚合）

```mermaid
sequenceDiagram
    participant FE as 前端(TimelineBoard)
    participant TA as TimelineAPI
    participant TS as TimelineService
    participant DB as SQLite

    FE->>TA: GET /api/timeline?member_id=&filters&view=grouped
    TA->>TA: 校验 member_id 存在(非空时)
    TA->>TS: query_nodes(db, filters)
    TS->>DB: SQL1: SELECT nodes (按筛选条件, 一次取两类节点)
    TS->>DB: SQL2: SELECT report_id, COUNT(*), SUM(flag in high/low) GROUP BY report_id
    TS->>TS: 分离 point / episode
    TS->>DB: SQL3: SELECT * FROM timeline_nodes WHERE parent_episode_id IN (episode_ids)
    TS->>DB: SQL4: SELECT reports WHERE id IN (所有 report_id)
    TS->>TS: 计算 sort_key 排序；拼装 ReportBriefOut(file_url)
    TS->>TS: 段内报告按 event_date 倒序；report_count/abnormal_count 以 report_id 去重
    TS-->>TA: list[TimelineNodeOut]
    TA-->>FE: TimelineListOut (一份数据)
    alt view=grouped
        FE->>FE: 主轴隐藏已归段报告节点，仅在 EpisodeCard 内渲染
    else view=flat
        FE->>FE: 主轴显示全部节点，归段节点带归属徽标
    end
    Note over FE: 视图切换纯前端，无二次请求、不重复计数
```

---

## 7. 共享知识（跨文件约定）

### 7.1 枚举常量（后端 `app/services/timeline.py` 顶部 / 前端 `timeline/types.ts`，需保持一致）

| 枚举 | 取值 |
|---|---|
| `node_kind` | `point`, `episode` |
| `event_type`（point） | `checkup`, `visit`, `lab`, `imaging`, `medication`, `vaccine`, `surgery` |
| `episode_type` | `hospitalization`, `illness`, `rehab`, `other` |
| `end_status` | `ongoing`, `ended_unknown`, `ended_dated` |
| `date_precision` / `start_precision` / `end_precision` | `day`, `month`, `year` |
| `source` | `auto`, `manual` |

### 7.2 命名与数据格式

- 数据库/API JSON 字段统一 `snake_case`（沿用现状）；前端 TS 直接复用后端字段名（沿用 `api.ts` 风格）。
- 所有日期 API 传输为 `YYYY-MM-DD` 字符串；精度标记随日期一起返回。
- **精度展示唯一入口**：前端 `formatDate(date, precision)` —— `day`→`2026-10-02`；`month`→`2026年10月`；`year`→`2026年`。**任何地方不得显示由 month/year 补全的"1日"**。后端不做文案拼装。
- D9 存储：`month` 存当月 1 日、`year` 存当年 1 月 1 日；禁止静默用导入当天冒充报告日期。

### 7.3 `end_status` 校验（服务层 + CHECK 双层）

```
ended_dated       → end_date 必填
ongoing           → end_date 必须为空，显示"至今"
ended_unknown     → end_date 必须为空，显示"结束未知"
point 节点        → end_status 必须为 NULL
违反 → HTTP 422
```

### 7.4 归属与计数

- `parent_episode_id` 单值；设置/取消同一字段；只能指向 `node_kind='episode'`。
- 取消归属 = `NULL`（回零散区）；段删除 = FK `SET NULL`（回零散区）。
- `report_count`/`abnormal_count` 以 `report_id` 去重；双视图不改变计数。
- 报告节点不可单独删除；报告删除通过 FK `CASCADE` 连带删节点。

### 7.5 DTO 约定

- 列表响应固定 `{total, nodes}`；节点 DTO 内联 `report` 摘要与 `file_url`，不为拿报告摘要发二次请求。
- 段内报告用 `episode.reports`（扁平 `ReportBriefOut[]`），**不做深层递归**，避免前后端复杂度。

### 7.6 原件 URL

- `file_url = "/api/reports/{id}/file"`；整份预览直接用；指标跳页用 `file_url + "#page=" + page_no`；无 `page_no` 退回整份。
- `source_file` 缺失时前端显示"原始文件不可用"，不报错阻塞（沿用 FR-C04）。

---

## 8. 与 v1 的兼容与清理

| v1 资产 | 处理 |
|---|---|
| `TimelineEvent` 模型类 | **保留但 deprecated**（0001 建旧表、回滚需要）；所有代码写入点改用 TimelineNode |
| `TimelineEventOut` schema | 保留（兼容潜在外部调用），新接口用 `TimelineNodeOut` |
| `timeline_events` 表 | 冻结为备份，不读不写，不 drop |
| `_sync_timeline` in observations.py | 逻辑迁至 `services/timeline.ensure_report_node`，原处改为委托（或删除） |
| `reports.py → observations.py` import | 解除，改为 import services.timeline |

---

## 9. 待明确事项（附建议默认）

> PRD-v2.1 已拍板 10 个决策点，以下为**产品未覆盖的技术决策**，工程实现前请 team-lead 确认；如无异议按"建议默认"执行。

| # | 待明确 | 建议默认 | 影响 |
|---|---|---|---|
| U1 | 报告节点能否手动删除？删除报告是否联动删节点？ | 报告节点**不可单独删**（409）；删报告经 FK CASCADE 连带删节点 | API 行为 |
| U2 | 手动时间点能否录入指标（FR-T12 P1）？ | 首版节点只 CRUD + 备注；手动指标继续走现有 `POST /api/observations`（`report_id=null`），**不新增节点内嵌指标表** | 避免模型重复 |
| U3 | `report_date` 为空的报告生成节点时 `event_date` 取什么？ | 用 `report.created_at` 日期 + 前端标注"日期待确认"，**不静默当导入日**；提供纠错入口 | 防止 D9 违规 |
| U4 | 归属改动留痕（FR-M04 P1）的存储？ | 首版用节点 `source` + `updated_at`；P1 再建 `timeline_node_audit` 表 | 范围控制 |
| U5 | 旧 `timeline_events` 备份表何时清理？ | 保留至少一个发布周期；后续可选 0007 drop | 回滚安全 |
| U6 | "最近动态"条数与跳转（FR-T11）？ | `limit=20`；点击带 `member_id` 跳一级时间线并预填筛选 | 前端交互 |
| U7 | 聚合/平铺视图记忆范围？ | `localStorage` 全局记忆 + URL query 可覆盖 | 前端状态 |
| U8 | `ended_unknown` 段参与归段推荐吗？ | 参与（日期未知不排除候选），前端标注"结束未知" | FR-T10 推荐逻辑 |
| U9 | Episode 的 `start_date` 允许为空（PRD §2.4）时如何排序？ | `start_date IS NULL` 的节点排在该成员列表末尾，前端显示"起始日期未知" | 排序兜底 |
