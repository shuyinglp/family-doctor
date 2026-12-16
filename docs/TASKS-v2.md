# 家庭医生 Agent — 健康时间线重构 任务分解 v2.0

| 项目 | 内容 |
|---|---|
| 版本 | v2.0（对应 PRD-v2.1 / design-v2.md） |
| 日期 | 2026-12-16 |
| 读者 | 工程师（可直接按任务批量执行） |
| 依据 | `docs/PRD-v2.md`、`docs/design-v2.md` |
| 任务总数 | **5 个（T01–T05）**，按依赖顺序执行 |

> 实施顺序遵循 PRD §8：**模型与迁移 → 时间线 P0 后端 → 前端导航与交互**。
> 每个任务标注：涉及文件 / 做什么 / 验收要点 / 依赖前置任务 / 优先级。
> 跨文件约定见 `design-v2.md` §7；接口与字段以 `design-v2.md` §3/§5 为准。

---

## 0. 所需依赖包（Required Packages）

**无需新增任何三方依赖**，全部沿用 `requirements.txt` 与 `frontend/package.json`。核对即可：

```
后端（已存在）：fastapi, uvicorn, sqlalchemy>=2, alembic, pydantic, pydantic-settings
前端（已存在）：react, react-dom, typescript, vite
原件预览：无新增（浏览器原生 iframe PDF 查看器 + <img>）
```

> 如团队决定改用抽屉内定制 PDF 控件（非本次范围），再评估 `pdfjs-dist`；工程实现阶段不得擅自引入。

---

## 1. 任务总览

| 任务号 | 任务名 | 阶段 | 优先级 | 依赖 | 文件数 |
|---|---|---|---|---|---|
| T01 | 数据模型、Schema 与存量迁移（FR-M01/M02/M03） | 基础设施 | **P0** | — | 4 |
| T02 | 后端时间线服务与 API 全量改造（FR-T01–T05/T07/T09/T10） | 后端 | **P0** | T01 | 7 |
| T03 | 前端时间线基础设施：类型、精度工具与样式 | 前端基础 | **P0** | T01 | 4 |
| T04 | 前端时间线核心组件与交互（FR-T06/T07/T08） | 前端 | **P0** | T02, T03 | 6 |
| T05 | 一级导航集成、成员页 Tab 复用与端到端联调（FR-T11） | 集成 | **P0/P1** | T02, T04 | 3 |

---

## 2. 任务详情

### T01 — 数据模型、Schema 与存量迁移（FR-M01 / M02 / M03）

- **优先级**：P0　**依赖**：无　**阶段**：基础设施
- **涉及文件**：
  | 文件 | 性质 | 要点 |
  |---|---|---|
  | `app/models/entities.py` | 小改 | 新增 `TimelineNode`（STI 基类）+ `PointEvent` + `Episode`；`__table_args__` 写全 §3.4 的 CHECK、部分唯一索引、5 个普通索引；`TimelineEvent` 保留并标注 deprecated |
  | `app/models/__init__.py` | 小改 | 导出 3 个新模型，保留 `TimelineEvent` 导出 |
  | `app/schemas/__init__.py` | 小改 | 新增 `TimelineNodeOut` / `ReportBriefOut` / `TimelineListOut` / `TimelineNodeCreate` / `TimelineNodeUpdate` / `EpisodeCandidateOut`；保留 `TimelineEventOut` |
  | `migrations/versions/0006_timeline_nodes.py` | 新增 | 按 design-v2.md §4.1 的 8 步实现 upgrade、§4.2 的 3 步实现 downgrade；含幂等守卫、去重、序列修正、保留旧表 |

- **做什么**：
  1. 按 `design-v2.md` §3.3 字段表建立 `timeline_nodes` 单表，含全部 16 字段、外键 ondelete 行为（member CASCADE / report CASCADE / parent SET NULL）。
  2. 用 SQLAlchemy single-table inheritance：`TimelineNode`（`polymorphic_on=node_kind`）、`PointEvent`（`point`）、`Episode`（`episode`）。
  3. 建齐 6 个索引（含 `uq_tn_report` 部分唯一索引，`sqlite_where=text("report_id IS NOT NULL")`）。
  4. 编写 0006 迁移：幂等守卫 → 建表 → 回填（显式列清单）→ 去重 → 修序列 → 保留 `timeline_events`。
  5. 定义全部新 schema，`timeline_nodes` 相关字段与模型一一对应。

- **验收要点**：
  - [ ] 在 `data/db.sqlite3` **副本**上 `alembic upgrade head` 成功；`COUNT(timeline_nodes)` = 迁移前 `COUNT(timeline_events)`。
  - [ ] 存量事件全部为 `node_kind='point'`、`date_precision='day'`、`parent_episode_id IS NULL`、`report_id` 与原值一致（1:1 无损）。
  - [ ] `alembic downgrade -1` 后 `timeline_events` 数据完整，可再次 upgrade（往返无损）。
  - [ ] 非法组合插入被拒：`ended_dated` 无 `end_date`；`ongoing` 带 `end_date`；同一 `report_id` 两条节点；point 携带 episode 字段。
  - [ ] 新库空表执行迁移链不报错（幂等守卫生效）。

---

### T02 — 后端时间线服务与 API 全量改造（FR-T01 / T02 / T03 / T04 / T05 / T07 / T09 / T10）

- **优先级**：P0　**依赖**：T01　**阶段**：后端
- **涉及文件**：
  | 文件 | 性质 | 要点 |
  |---|---|---|
  | `app/services/timeline.py` | 新增 | 8 个函数：`ensure_report_node` / `query_nodes` / `create_node` / `update_node` / `delete_node` / `episode_candidates` / `validate_node` / `_reverse_aggregate`+`_report_brief` |
  | `app/api/timeline.py` | 重写 | 列表接口扩展筛选；新增 5 个路由（详情/增/改/删/候选段） |
  | `app/api/observations.py` | 小改 | `_sync_timeline` 委托 `ensure_report_node`（或移除）；解除 TimelineEvent 写入 |
  | `app/api/reports.py` | 小改 | import 改 services.timeline；`confirm` 与上传链路调用 `ensure_report_node` |
  | `app/services/purge.py` | 小改 | 清理 `TimelineNode`（含 segment 下节点 SET NULL 语义），`TimelineEvent` 清理保留兼容 |
  | `app/api/data.py` | 小改 | 导出增加 `timeline_nodes` |
  | `app/schemas/__init__.py` | 小改 | 补齐 T01 未覆盖的校验（`TimelineNodeCreate`/`Update` 的 `model_validator` 做 end_status/精度/形态交叉校验，返回 422） |

- **做什么**：
  1. `ensure_report_node`：以 `report_id` 查重，存在则幂等返回；否则建 point 节点（`event_date=report.report_date`，`date_precision='day'`，`parent_episode_id=NULL`）。`report_date` 为空时按 U3 默认取 `created_at` 日期。
  2. `query_nodes`：按 `design-v2.md` §6.2 的 SQL1–SQL4 实现，一次返回两类节点 + 段内聚合 + 报告摘要 + `file_url`；`sort_key` 倒序；计数以 `report_id` 去重；避免 N+1。
  3. `create_node`/`update_node`：强制 `source='manual'`、拒绝客户端传 `report_id`；归属变更校验目标为 episode；更新 `updated_at`。
  4. `delete_node`：报告节点返回 409；段节点删除依赖 FK SET NULL 回零散；手动节点直接删。
  5. `episode_candidates`：按 `design-v2.md` §5.3 条件查询覆盖 `report_date` 的段。
  6. 重写 `app/api/timeline.py`：`GET /api/timeline` 扩展 `member_id`(可选)/`event_type`/`episode_type`/`node_kind`/`date_from`/`date_to`/`view`/`limit`；新增 `GET/POST /api/timeline/nodes`、`PATCH/DELETE /api/timeline/nodes/{id}`、`GET /api/timeline/episode-candidates`。
  7. 全仓 `grep -r TimelineEvent app/` 确认**无任何写入点**残留（模型定义与导出除外）。

- **验收要点**：
  - [ ] `GET /api/timeline` 一次返回两类节点，字段符合 `TimelineNodeOut`；段节点 `reports` 清单与 `report_count` 正确且去重。
  - [ ] 4 类筛选可组合；`node_kind=episode` 只返回段；日期范围对段按 `start_date` 过滤。
  - [ ] 创建 point/episode 后列表即时可见；非法 `end_status`/`end_date` 组合返回 422；手动节点 `source='manual'`。
  - [ ] 取消归属 / 段删除后报告回到零散区（`parent_episode_id=NULL`），未丢失节点。
  - [ ] 报告 confirm 幂等：重复调用不产生第二个报告节点；`report_id` 1:1 成立。
  - [ ] `episode_candidates` 推荐落在区间内的段，含 ongoing 段。
  - [ ] 报告节点 DELETE 返回 409；删报告后节点经 CASCADE 消失，无孤儿。
  - [ ] 全仓无 `TimelineEvent` 写入残留；`app` 可正常启动（ lifespan 无异常）。

---

### T03 — 前端时间线基础设施：类型、精度工具与样式（前端基础）

- **优先级**：P0　**依赖**：T01　**阶段**：前端基础
- **涉及文件**：
  | 文件 | 性质 | 要点 |
  |---|---|---|
  | `frontend/src/api.ts` | 小改 | 新增 `TimelineNodeOut`/`ReportBriefOut`/`TimelineListOut`/`TimelineQuery`/`EpisodeCandidateOut` 类型 + 5 个请求函数（listTimeline/createNode/updateNode/deleteNode/episodeCandidates） |
  | `frontend/src/components/timeline/types.ts` | 新增 | 前端枚举常量与视图类型（与 `design-v2.md` §7.1 一致） |
  | `frontend/src/utils/date.ts` | 新增 | `formatDate(date, precision)` / `formatSpan(...)` / `monthKey(date)` / `sortKey(node)` |
  | `frontend/src/styles.css` | 小改 | 时间轴/跨度带/徽标/抽屉/空状态样式 |

- **做什么**：
  1. `api.ts` 类型与后端 DTO 一一对齐（`snake_case`）；请求函数用现有 `api()`/`jsonInit()`。
  2. `types.ts` 定义 `NODE_KIND`/`EVENT_TYPE`/`EPISODE_TYPE`/`END_STATUS`/`PRECISION` 常量及 `ViewMode='grouped'|'flat'`。
  3. `date.ts` 实现三级精度格式化：`day→2026-10-02`、`month→2026年10月`、`year→2026年`；**杜绝虚假"1日"**；`sortKey` 用 `event_date`/`start_date`。
  4. `styles.css` 补充时间线视觉（轴、跨度带 `███`、进行中/归属徽标、报告表格、预览抽屉、空状态、儿科标识）。

- **验收要点**：
  - [ ] `formatDate('2026-10-01','month') === '2026年10月'`，`('2026-01-01','year') === '2026年'`；任意 precision 不出现"1日"。
  - [ ] TS 编译通过（`tsc --noEmit`），类型与后端字段一致。
  - [ ] 5 个请求函数路径/方法与 `design-v2.md` §5.1 完全一致。

---

### T04 — 前端时间线核心组件与交互（FR-T06 / T07 / T08）

- **优先级**：P0　**依赖**：T02, T03　**阶段**：前端
- **涉及文件**：
  | 文件 | 性质 | 要点 |
  |---|---|---|
  | `frontend/src/components/timeline/TimelineBoard.tsx` | 新增 | 容器：拉取列表、筛选状态、年月分组、聚合/平铺切换（localStorage）、展开收起 |
  | `frontend/src/components/timeline/FilterBar.tsx` | 新增 | 成员/类型/日期范围/节点类型/视图筛选 + 三个新建入口 |
  | `frontend/src/components/timeline/EpisodeCard.tsx` | 新增 | 跨度带、end_status 三态文案、段内时间轴 + 报告清单、空状态 |
  | `frontend/src/components/timeline/PointNodeCard.tsx` | 新增 | 精度日期、指标摘要（异常数）、归属徽标、查看原件 |
  | `frontend/src/components/timeline/ReportPreviewDrawer.tsx` | 新增 | iframe PDF `#page=N` / `<img>` 图片；翻页/缩放/关闭；文件缺失空状态 |
  | `frontend/src/components/timeline/NodeCreateDialog.tsx` | 新增 | 时间点/时间段创建编辑表单（精度、end_status 三态、归属选择、归段推荐确认） |

- **做什么**：
  1. `TimelineBoard` 调用 `listTimeline` 取一份数据；按 `monthKey(sortKey(node))` 分组；跨月段归入起始月并渲染跨度带。
  2. 视图切换：`grouped` 主轴隐藏 `parent_episode_id != null` 的报告节点（仅在 EpisodeCard 内显示）；`flat` 全部显示并加归属徽标；状态存 localStorage；**切换不发二次请求、不重复计数**。
  3. `EpisodeCard` 按 `end_status` 渲染"至今 / 起 YYYY-MM-DD，结束未知 / 完整起止"；展开显示段内报告清单 + 段时间轴；无报告显示空状态 + 导入入口。
  4. `PointNodeCard` 用 `formatDate` 渲染日期；`report` 摘要与异常数；三处"查看原件"入口（主轴/段内/指标行）统一打开预览抽屉，带 `page_no` 时跳页，无则整份。
  5. `NodeCreateDialog`：point 与 episode 两种表单；episode 表单按 `end_status` 动态显示/要求 `end_date`；归属选择调用 `episodeCandidates` 展示推荐，确认后写 `parent_episode_id`。

- **验收要点**：
  - [ ] 四类段形态文案正确：ongoing→"至今"、ended_unknown→"结束未知"、ended_dated→完整起止；无 `is_ongoing` 残留。
  - [ ] 仅年月/仅年份事件与段显示正确，不显示虚假"1日"。
  - [ ] 聚合/平铺一键切换且记忆；两种视图下报告归属唯一、计数一致、原件入口均可用。
  - [ ] 一次住院 8 份报告在段卡片内以清单 + 段时间轴呈现；异常数与实际一致；空段显示空状态。
  - [ ] 从主轴、段内清单、指标行三处均能打开原件；PDF 带 `page_no` 定位到对应页，无页码整份预览；图片可预览；文件缺失显示"原始文件不可用"不阻塞。
  - [ ] 创建/编辑后时间线即时更新；非法组合在提交前被前端拦截并有提示。
  - [ ] 2 岁儿童指标显示"儿科区间"标识，无区间显示"无法判定"（沿用既有判定逻辑）。

---

### T05 — 一级导航集成、成员页 Tab 复用与端到端联调（FR-T11）

- **优先级**：P0（导航）/ P1（跨成员最近动态）　**依赖**：T02, T04　**阶段**：集成
- **涉及文件**：
  | 文件 | 性质 | 要点 |
  |---|---|---|
  | `frontend/src/App.tsx` | 小改 | `Page` 类型与 NAV 增加一级「健康时间线」（6 项上限）；成员档案"时间线"Tab 复用 `TimelineBoard`（默认成员筛选）；总览"最近动态"接跨成员 timeline |
  | `frontend/src/components/timeline/TimelineBoard.tsx` | 小改 | 增加 props：`memberId?: number`（成员页传入）/ `compact?: boolean`（最近动态），支持跨成员与单成员两种用法 |
  | `frontend/src/api.ts` | 小改 | 补充 `listTimeline` 跨成员调用（`member_id` 省略）与"最近动态"参数封装 |

- **做什么**：
  1. 在 `App.tsx` 一级导航加入「健康时间线」（保持在 6 项上限内），路由到 `TimelineBoard`（默认 `member_id` 省略=全部成员）。
  2. 成员档案页"时间线"Tab 渲染同一 `TimelineBoard`，传入该成员 `memberId`，仅默认筛选不同。
  3. 总览"最近动态"用跨成员 `listTimeline({ limit: 20 })`，展示两类节点，点击带 `member_id` 跳到成员时间线。
  4. 全局顶部成员快速切换 + 导入报告主按钮联动（沿用 v1）。
  5. 端到端联调：导入 → 校对 → 生成报告节点 → 归段推荐 → 聚合/平铺 → 原件跳页 → 编辑/取消归属 → 删除/回滚。

- **验收要点**：
  - [ ] 一级导航出现「健康时间线」，点击进入跨成员时间线；导航项不超过 6 项。
  - [ ] 成员页"时间线"Tab 与一级时间线为同一组件，默认成员筛选正确。
  - [ ] 总览"最近动态"含时间点与时间段两类，点击跳转到对应成员时间线。
  - [ ] 完整走通端到端流程，无回归；迁移前后外观一致（v1 零散报告行为不变）。
  - [ ] 免责声明常驻（FR-C06）；无诊断表述（沿用 v1）。

---

## 3. 任务依赖图

```mermaid
graph TD
    T01["T01 数据模型/Schema/迁移<br/>FR-M01/M02/M03<br/>P0 基础设施"]
    T02["T02 后端服务与 API<br/>FR-T01–T05/T07/T09/T10<br/>P0"]
    T03["T03 前端类型/精度/样式<br/>P0 前端基础"]
    T04["T04 前端时间线组件<br/>FR-T06/T07/T08<br/>P0"]
    T05["T05 导航集成/联调<br/>FR-T11<br/>P0/P1"]

    T01 --> T02
    T01 --> T03
    T02 --> T04
    T03 --> T04
    T02 --> T05
    T04 --> T05
```

> 关键路径：T01 → T02 → T04 → T05。T03 与 T02 均仅依赖 T01，可**并行开发**；T04 需二者就绪。

---

## 4. 共享知识（工程师必读，跨文件约定）

摘自 `design-v2.md` §7，执行时以该节完整版为准：

1. **枚举常量**（后端 `services/timeline.py` 顶部 / 前端 `timeline/types.ts`，必须一致）：
   - `node_kind`: `point|episode`
   - `event_type`: `checkup|visit|lab|imaging|medication|vaccine|surgery`
   - `episode_type`: `hospitalization|illness|rehab|other`
   - `end_status`: `ongoing|ended_unknown|ended_dated`
   - precision 三级: `day|month|year`；`source`: `auto|manual`
2. **精度显示唯一入口**：前端 `formatDate(date, precision)`；后端只返回原值+精度，不拼文案；禁止虚假"1日"。存储遵循 D9（month→当月1日、year→当年1月1日）。
3. **end_status 校验**：`ended_dated`↔`end_date` 非空；其余两态 `end_date` 必空；point 节点 `end_status` 必须 NULL；违反 422。
4. **单一归属**：`parent_episode_id` 单值，只能指向 episode；取消/段删=NULL；无 `timeline_node_reports` 关联表；计数以 `report_id` 去重。
5. **Report 1:1**：`report_id` 部分唯一索引；手动节点为 NULL；报告节点禁删，删报告 CASCADE 连带。
6. **双视图**：API 返回一份数据，前端展示层切换；grouped 隐藏归段节点，flat 显示并加徽标；不重复计数。
7. **原件 URL**：`file_url="/api/reports/{id}/file"`；跳页 `+ "#page=" + page_no`；无页码整份。
8. **DTO**：列表 `{total, nodes}`；节点内联 `report` 摘要与 `file_url`；段内 `reports` 扁平数组不递归。
9. **API 响应风格**：沿用现有风格（直接返回对象/数组，错误用 `HTTPException(detail=...)`），不引入 `{code,data,message}` 包装。
10. **隐私约束**（FR-C01–C06）：本地私有、去标识化、儿科区间、可追溯、可纠错、不做诊断，全部继承 v1，本次不得突破。

---

## 5. 待明确事项（实现前请 team-lead 确认，默认按 design-v2.md §9 执行）

| # | 事项 | 建议默认 | 影响任务 |
|---|---|---|---|
| U1 | 报告节点能否手动删除 | 不可单独删（409），删报告 CASCADE | T02 |
| U2 | 手动节点是否录入指标（FR-T12） | 首版只 CRUD+备注，指标走现有 observations | T02/T04 |
| U3 | `report_date` 为空时节点日期 | 取 `created_at` 日期 + "日期待确认"标注，不静默用导入日 | T02/T04 |
| U4 | 归属改动留痕存储（FR-M04） | 首版用 `source`+`updated_at`，P1 再建 audit 表 | T02 |
| U5 | 旧 `timeline_events` 备份表清理时机 | 保留至少一个发布周期 | T01 |
| U6 | "最近动态"条数与跳转 | `limit=20`，点击带 member_id 跳转 | T05 |
| U7 | 视图状态记忆范围 | localStorage 全局 + URL query 覆盖 | T04 |
| U8 | `ended_unknown` 段是否参与归段推荐 | 参与（日期未知不排除），前端标注 | T02/T04 |
| U9 | `start_date` 为空的段如何排序 | 排该成员末尾，显示"起始日期未知" | T02/T04 |
