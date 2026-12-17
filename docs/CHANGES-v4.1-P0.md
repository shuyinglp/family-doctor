# P0 开发变更记录（v4.1 P0，给 CodeBuddy 接续用）

| 项目 | 内容 |
|---|---|
| 日期 | 2026-12-17 |
| 开发者 | WorkBuddy（司南） |
| 依据 | `REQUIREMENTS-v4.1.md` FR-13 / FR-14、`RELEASE-PLAN-v4.1.md` T0–T6 |
| 状态 | 代码完成 + 回归基线全绿；**真实库已执行迁移 0007 与 reindex** |

---

## 一、T0 核对结论（开工前核过）

| 项 | 结论 |
|---|---|
| `event_type` 合法枚举 | 只有 `checkup / visit / lab / imaging / medication / vaccine / surgery`（timeline.py `EVENT_TYPES`，无 DB CHECK 约束限制）。住院→`visit`、病理→`lab`、出院→`visit`；**未新增枚举** |
| 影像文案 | 前端「影像报告」已统一为「检查影像」；后端 `normalize_report_type` 接受别名 `影像报告→检查影像` |
| 基准单位 | 血糖/胆固醇/甘油三酯/尿素 `mmol/L`；**尿酸 UA 与肌酐 CREA 基准改为 `μmol/L`**（真实报告普遍用 μmol/L，鹏哥确认按此统一） |
| 换算表 | GLU/TC/LDL_C/HDL_C/TG mg/dL→mmol/L；**UA mg/dL→μmol/L ×59.48、mmol/L→μmol/L ×1000**；CREA mg/dL→μmol/L ×88.4；UREA mg/dL→mmol/L ×0.357 |

## 二、文件变更清单

### 新增
| 文件 | 说明 |
|---|---|
| `migrations/versions/0007_report_type_and_units.py` | 迁移 0007：`reports` 加 `report_type_source / report_type_confidence`；`observations` 加 `analysis_value / analysis_unit / unit_convert_note / unit_source` |
| `app/services/report_type.py` | FR-13：7 类确定性打分（版式 3 / 标题 2 / 正文 1×上限5 / 文件名 1）+ 模型兜底（置信门槛 0.6）；`REPORT_TYPES`、`TYPE_ALIASES`、`EXTRACT_STRATEGY`、`should_extract_indicators` |
| `app/services/units.py` | FR-14：`BASE_UNITS`、`CONVERSIONS`、`normalize_unit`（含 μmoI/L 等 OCR 变体）、`normalize_observation`、`apply_to_observation`、`comparable` |
| `app/services/report_type_selftest.py` | FR-13 自测：21 样例（7 类×3 + 其他）命中 21/21，含抽取策略断言 |
| `docs/CHANGES-v4.1-P0.md` | 本文 |

### 修改
| 文件 | 变更 |
|---|---|
| `app/models/entities.py` | Report / Observation ORM 补上述 6 个新字段 |
| `app/schemas/__init__.py` | ReportOut 补 `report_type_source/report_type_confidence`；ReportPatch 补 `report_type`；ObservationOut 补 `analysis_value/analysis_unit/unit_convert_note/unit_source`；ExtractedFieldOut 补换算字段；TrendPoint 补 `analysis_value/analysis_unit/unit_source` |
| `app/services/parser.py` | 解析时自动识别类型（manual 不覆盖；`其他` → 自动；状态仍为 `awaiting_review`、人工指定落 `indexed`）；同步时间线节点 event_type/title；**非指标类（影像/病理/出院/门诊）跳过字段抽取，只走摘要** |
| `app/api/reports.py` | 上传 `report_type` 默认 `""`（留空=自动；传值=manual + 别名归一）；PATCH 支持改 `report_type`（manual + 同步时间线节点）；confirm 入库写 `analysis_*`（原文/flag 不动） |
| `app/api/observations.py` | 新增/修订观察值也写 `analysis_*`（归一保持一致） |
| `app/api/trends.py` | 趋势只用归一后的可比记录；`unknown` 单独 404 提示"单位未识别暂不可比"；多基准单位 409 |
| `app/services/timeline.py` | `_REPORT_TYPE_TO_EVENT_TYPE` 补「检查影像 / 病理 / 出院 / 住院」映射 |
| `app/services/reindex.py` | 新增：存量报告类型回填 + 存量指标单位归一重算（`obs_unit_normalized`）；`--dry-run` 支持 |
| `app/services/regression_l0.py` | 新增 v4.1 指标：报告类型识别率、已归一/未识别单位数、**跨单位错误对比（必须 0）**、未归一待处理指标数（必须 0） |
| `frontend/src/api.ts` | Report / Observation / TrendPoint / ExtractedField 类型补字段 |
| `frontend/src/App.tsx` | 导入页默认「自动判断」并传空（不再传"其他"）；类型选项统一 7 类（检查影像/病理报告/出院小结补齐）；校对页顶部加「报告类型」下拉可人工改（PATCH + 刷新时间线）；校对表格显示「已换算为 X」；报告列表显示 自动/人工/待确认；趋势页用归一单位 + 不可比提示；**跨历史对比卡过滤 `unit_source='unknown'`、单独提示"另有 N 条暂不可参与对比"** |

## 三、真实库变更记录（已执行）

1. 备份：`data/db.sqlite3.bak-1217-1940`（19:40，迁移前状态）
2. `alembic upgrade head` → `0007_report_type_and_units`，并验证 `downgrade -1` / 再 `upgrade head` 双向通过
3. `python -m app.services.reindex --dry-run` → 正式执行：
   - `reports_type_set=2`：两份体检报告识别为 `体检报告`（auto，置信 0.71 / 0.67）
   - `obs_unit_normalized=137`：13 条 `same`（GLU/TC/TG/LDL_C/HDL_C/UA/CREA/UREA 等基准单位一致），124 条 `unknown`（U/L、%、10^9/L、无单位等不在首批换算表，按"宁可不比"不参与对比）
   - **原文与 flag 零改动**（与备份逐条对比：137 条字段差异 = 0）
   - 校正：CREA 的 `μmoI/L`（OCR 误写）识别为 `umol/L` 后 `same`
4. `regression_l0`：全部达标（OTHER 7.3% / 日期 100% / 非数值 0 / 类型识别率 1.0 / 跨单位错误 0 / 未归一待处理 0）

## 四、验证记录

- 类型自测：`python -m app.services.report_type_selftest` → 21/21（100%）
- 端到端：临时上传「出院小结」PDF → 自动识别 `出院小结/auto/0.95` → **不生成指标** → 时间线 `visit` 节点；已删除测试数据
- confirm 端到端：临时报告确认 `空腹血糖 130 mg/dL` → `analysis_value=7.215 mmol/L / table / note`，`flag=high` 不变；已清理
- PATCH 兼容：不传 `report_type` 时保持原来源（auto 不变）；别名 `影像报告→检查影像`
- 前端 `npm run build` 通过；API 冒烟 6 条 200
- 未做：浏览器（Playwright）实测未跑（上一批遗留的查看器截图验证同样未闭环）

## 五、给 CodeBuddy 的提醒

- 迁移版本现在必须包含 0007，不要重复建同名列的迁移
- 真实库已被迁移 + reindex，如需回滚：`alembic downgrade 0006_timeline_nodes` + 用 `data/db.sqlite3.bak-1217-1940` 恢复
- 待确认项（未纳入本批，按 BORROWINGS 等鹏哥决定）：P1 六条竞品借鉴、B-05 多患者拆分、是否拉取 mirobody/medical-archive 仓库
- 单位基准 UA 已按真实数据改为 μmol/L（与 v4.1 文档"mmol/L"文字略有出入，以代码为准，后续可同步文档）
