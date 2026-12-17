# 家庭健康档案 Agent — P0 上线方案 v1.0（报告类型自动识别 + 单位归一化）

| 项目 | 内容 |
|---|---|
| 版本 | v1.0 · 上线方案 |
| 日期 | 2026-12-17 |
| 范围 | 仅 P0 两项：**① 报告类型自动识别（G-01）② 单位归一化（G-02）** |
| 依据 | `REQUIREMENTS-v4.md`（执行基线）+ `COMPETITIVE-ANALYSIS.md`（差距来源） |
| 配套变更 | 落地后并入 `REQUIREMENTS-v4.md` 形成 **v4.1**，旧 v4 保留不删 |
| 不在范围 | 病程自动归段（P1/G-03）、低置信强拦截（P1/G-04）、AI 增强（P2/G-05）；不改 13 项 4 分组导航（HR-2）；不做诊断 |

---

## 0. 一页结论

| 项 | 结论 |
|---|---|
| 能不能一起上 | **能，但有依赖**：类型识别是抽取策略的开关，单位归一化必须在"同类型、同指标"上才成立。建议**同一版本发布、分两阶段合入**（A 阶段类型识别 → B 阶段单位归一化），避免 3 个工作日以上并行冲突 |
| 数据库变更 | **有**：迁移 `0007`（reports 补 2 列；observations 补 4 列） |
| 存量数据 | 通过 `reindex` 命令重算（幂等、可 dry-run）；**不自动重算**，需人工执行 |
| 回滚 | 代码回滚 + 迁移 `0007` downgrade（保留列，可回退到 v4 行为） |
| 上线验证 | 用 `regression_l0` 扩 3 条指标（类型识别率 / 单位换算率 / 跨单位对比准确率），实测基线达标才发布 |
| 工作量（估算） | 后端 ~4 人日、前端 ~2 人日、测试/回归 ~2 人日；**约 5 个工作日**（含 1 天回归） |

---

## 1. 背景与目标

### 1.1 要解决的两个问题（证据来自真实代码与真实库）

- **G-01 类型不自动识别**：`app/api/reports.py:54` `report_type: str = Form("其他")`，全库无类型推断逻辑 → 出院小结 / 影像 / 病理丢进来被标"其他"、按通用指标去抽，诊断与影像结论全丢，直接解释库里"只剩体检、时间线空壳"。
- **G-02 无单位换算**：`values.py` 有别名（426 条）但无单位换算；真实库存在 `mg/dL`（胆固醇 152）与 `mmol/L`（血糖 7.2、LDL 1.52）混存 → 跨院裸数字直接对比会给出**错误趋势**。

### 1.2 目标（可量化，替换 v4 §5 的"当前实测"口径）

| 指标 | 现状实测 | v4.1 目标 |
|---|---|---|
| 类型识别：7 类关键词样例准确率 | 未做（全"其他"） | ≥ 90%，且无"其他"兜底误判进入抽取 |
| 类型识别：报告 `report_type` 非空自动填充 | 0% | 100%（"其他"仅在完全无特征时使用） |
| 单位归一：已覆盖指标换算正确率 | 0% | 100%（表内配对，单测逐条验证） |
| 跨单位对比：同 item_code 不同原始单位 | 直接对比 | 全部经归一后比较，错误率 0 |
| 未覆盖单位对 | 静默直接比 | 一律 `compare_blocked` 且不参与对比 |
| 存量数据 | 单位混杂 | reindex 后 `analysis_unit` 全填充 / 带 blocked 标记 |

---

## 2. 方案总览（数据流）

```
上传（report_type 可留空）──▶ 解析 ──▶ 类型识别（0.9 规则 + 0.1 模型兜底）
                                        │
                                        ├─▶ report.report_type / report_type_source / confidence
                                        │
                                        ├─▶ 抽取策略（7 类各自的抽取配置）
                                        │
                                        └─▶ 时间线 event_type（映射已存在，补"住院/病理/出院"）

校对页确认 ──▶ 单位归一（item_code + 源单位 → 基准单位）
                │  ├─ 可换算：写 analysis_value / analysis_unit / 换算说明（保留原文）
                │  ├─ 同单位：analysis = 原文，unit_source=same
                │  └─ 不可换算：compare_blocked=True，不参与跨单位对比
                │
                └─▶ flag（异常判定）始终按**原文 + 原文参考区间**计算，换算不改变异常结论

分析卡 / 趋势图 ──▶ 仅用 analysis_value + analysis_unit 做跨报告对比
```

**核心原则**：
1. **不动唯一事实源**：`value_raw / unit / ref_text / ref_low / ref_high` 原样保留；归一结果写新列。
2. **异常标记不重算**：医院给的异常标记 + 原文参考区间决定 `flag`；换算只服务于"可比性"。
3. **宁可不比，不可错比**：单位对不在表内 → `compare_blocked=True`，UI 显示"单位未识别（mg/dL），暂不参与跨报告对比"。
4. **确定性优先**：类型识别与单位换算先走离线词典，模型只做兜底且需置信度门槛。

---

## 3. ① 报告类型自动识别 — 方案

### 3.1 类型体系（7 大类，对齐腾讯健康做法，按本项目实际收窄）

| report_type | 说明 | 示例关键词 | 抽取策略 |
|---|---|---|---|
| `体检报告` | 整体体检 | 体检中心、入职体检、健康体检、总检 | 全量指标表抽取（现状） |
| `检验单` | 检验 / 化验 | 检验报告、化验单、血常规、生化、甲功、尿常规 | 指标表抽取（现状） |
| `检查影像` | CT / MRI / 超声 / X 光 / 内镜 | "检查报告"、CT、MRI、超声、B 超、X线、内镜 | **不抽指标**（或仅抽描述性结论）→ 写 `report_summaries`（检查所见/印象） |
| `病理报告` | 活检 / 手术病理 | 病理、活检、免疫组化、TNM | 写摘要 + 结论，不抽指标 |
| `出院小结` | 住院出院记录 | 出院小结、出院记录、住院病案、入出院记录 | 写摘要（诊断/住院经过/出院医嘱）+ 尝试抽检验指标 |
| `门诊病历` | 门诊记录 / 处方 | 门诊病历、就诊记录、处方 | 写摘要，不抽指标 |
| `其他` | 完全无特征 | —— | 现状（通用抽取） |

> 命名 `检查影像` 与前端现有下拉（"影像报告"）不一致：前端选项改为与后端 7 类一致的标签，或后端接受别名归一（`影像报告→检查影像`）。**建议后端接受别名归一，前端文案同步**。

### 3.2 识别算法（纯确定性，可单测）

**输入**：提取后的全文 text、文件名 original_name。
**输出**：`(report_type, source, confidence)`。

按优先级打分（命中给分，取最高分；并列取更具体的）：

1. **版式特征（权重 3）**：文首 3 行含"检验报告单/检查报告单/出院记录/门诊病历"等固定表头。
2. **标题关键词（权重 2）**：如"出院小结""病理诊断报告""CT 检查报告"。
3. **正文关键词组（权重 1/个，最多累计 5）**：
   - 出院小结：出院诊断 / 住院经过 / 出院医嘱 / 入院日期
   - 影像：检查所见 / 影像诊断 / 影像学表现 / 扫描层面
   - 病理：病理诊断 / 镜下所见 / 免疫组化 / 组织学
   - 门诊病历：主诉 / 现病史 / 查体 / 处理意见
   - 检验单：项目 / 结果 / 参考值 表头同时出现 + 多行数值
   - 体检报告：总检 / 体检结论 / 内科 / 外科 / 眼科 多科并列
4. **文件名关键词（权重 1）**：文件名含"CT/超声/出院/病理"等。

**门槛**：最高分 < 2 → 走模型兜底；模型不可用或置信度 < 0.6 → `其他` 并记 `report_type_confidence`，前端校对页高亮"类型待确认"。

**模型兜底**：复用现有 `llm.py` 通道，提示词只给"7 选 1 + 置信度"，输入已去标识化文本。**模型结果必须过置信度门槛**，低于门槛不采用（防止幻觉把"体检"判成"出院小结"）。

**幂等与人工覆盖**：类型识别发生在解析阶段；校对页允许人工改 `report_type`，改后写 `report_type_source='manual'`，重解析不覆盖人工值（沿用日期处理的 `if report.report_date is None` 模式）。

### 3.3 联动改动

- **时间线**：`_REPORT_TYPE_TO_EVENT_TYPE` 补 `("住院","episode"/"inpatient")`、`("病理","pathology")`、`("出院","visit")` 等映射（需确认 `event_type` 合法枚举，见 §3.5）。
- **汇总（`report_summaries`）**：对影像 / 病理 / 出院小结，"检查所见/印象/出院医嘱"走摘要通道而非指标通道；`report_summaries` 已有 `summary_type`，可扩展 `impression` 类型。
- **抽取策略开关**：`process_report` 内按 `report_type` 选择 `extract_fields` 调用或跳过（影像/病理/门诊不抽数值指标），避免"检查所见：未见异常"进指标表。

### 3.4 接口与数据

- `POST /api/reports`：`report_type` 默认由 `"其他"` 改为 `""`（留空 = 自动）；传值 = 人工指定。
- `Report` 新增列：`report_type_source`（`auto|llm|manual|default`）、`report_type_confidence`（Float, nullable）。
- 解析响应 / 校对页字段返回类型识别结果与置信度（前端展示"类型：出院小结 · 自动识别"）。
- 解析状态机不变；类型识别失败不阻塞流程（降级 `其他`）。

### 3.5 待确认点（开发前定）

- `event_type` 合法枚举目前未见 `inpatient`/`pathology`；若 CHECK 约束限制，需在迁移中放宽或复用既有值（**开发先核对 `timeline.py` 常量与 CHECK，再定**）。
- "检查影像"是否复用 `影像报告` 文案（前端 3 处硬编码：导入下拉、列表页、就诊准备稿标题）。

---

## 4. ② 单位归一化 — 方案

### 4.1 数据模型（迁移 0007，向后兼容）

`observations` 新增 4 列：

| 列 | 类型 | 说明 |
|---|---|---|
| `analysis_value` | Float, nullable | 用于跨报告对比的归一值（基准单位下） |
| `analysis_unit` | String(16), nullable | 基准单位（如 `mmol/L`） |
| `unit_convert_note` | String(128), default `""` | 换算说明（如 `mg/dL × 0.056 = mmol/L`），空 = 未换算 |
| `unit_source` | String(16), default `none` | `same`（原文即基准）/`table`（查表换算）/`unknown`（无法换算，blocked） |

> `compare_blocked` 可由 `unit_source='unknown'` 派生，不单独建列；如前端需要布尔可加计算字段。

**不改** `value_raw / unit / ref_text / ref_low / ref_high / flag`（唯一事实源 + 异常判定）。

### 4.2 基准单位与换算表（`app/services/units.py` 新建）

**基准单位**：
- 胆固醇 / 甘油三酯 / 血糖 / 尿酸 / 尿素 / 肌酐：`mmol/L`（与国内体检报告主用单位一致）
- 血红蛋白 / 白细胞等血常规：按原单位 `g/L`、`×10^9/L` 等（不做换算，仅规范写法）
- 酶类（ALT/AST/GGT/ALP）：`U/L`（同量纲不换算）

**换算表（首批，覆盖真实库出现的单位对）**：

| item_code | 源单位 | 目标单位 | 换算 |
|---|---|---|---|
| GLU | `mg/dL` | `mmol/L` | × 0.0555 |
| TC | `mg/dL` | `mmol/L` | × 0.02586 |
| LDL_C / HDL_C | `mg/dL` | `mmol/L` | × 0.02586 |
| TG | `mg/dL` | `mmol/L` | × 0.01129 |
| UA | `mg/dL` | `μmol/L` | × 59.48（尿酸基准可定 μmol/L 或 mmol/L，二选一并全表一致） |
| CREA | `mg/dL` | `μmol/L` | × 88.4 |
| UREA | `mg/dL` | `mmol/L` | × 0.357 |
| HBA1C | `%` 与 `mmol/mol` | 互转 | NGSP↔IFCC（可选，首期可不做） |

> 换算表落库前需**逐条核对医学换算系数**（上表为常用值，开发前由鹏哥/资料确认，避免系数错）。量纲组内必须同目标单位，不同 item_code 不跨用。

**单位规范化**：先做 `normalize_unit()`：去空格、小写、`mg/dl`→`mg/dL`、`mmol/l`→`mmol/L`、`μmol/L` / `umol/L` 等价、`×10^9/L` 与 `10^9/L` 等价；匹配失败时尝试去括号内容。

### 4.3 归一化流程（`normalize_observation(obs)`）

1. 取 `item_code` + 规范化后的 `unit`。
2. 若 `unit` 已是该 item_code 的基准单位 → `analysis_value = value_num`，`analysis_unit = unit`，`unit_source='same'`。
3. 若 `(item_code, unit)` 命中换算表 → `analysis_value = value_num × factor`（保留 3 位有效数字，校验不溢出），`analysis_unit = 目标单位`，`unit_source='table'`，`unit_convert_note` 写公式。
4. 命中不了（item_code=OTHER / 未知单位 / 无量纲）→ `unit_source='unknown'`，`analysis_value` 置 NULL，不参与跨单位对比。
5. **`flag` 仍按原文 + 原文参考区间计算**；若原文无参考区间，才尝试用归一值对照同 item_code 的 ReferenceRange 表（仅补充，不覆盖医院给的 flag）。

**幂等**：`normalize` 可在 `confirm_report` 入库时写入，也可由 `reindex` 重算；同输入同输出。

### 4.4 对比与展示口径（铁律 3 的落地）

- **分析页跨历史对比卡**：只取同一 `item_code` 且 `analysis_unit` 相同的记录；`unit_source='unknown'` 的记录不进对比（或单独列"暂不可比"）。
- **趋势图 / 指标表**：每条记录显示"原值 + 单位"，hover/备注显示"已换算为 X mmol/L"；不同单位不可直接画同一 Y 轴时，统一用 `analysis_value`。
- **去重/排序**：沿用 `measured_at` + `item_code`，单位归一不影响去重键（去重键仍是 `item_name`，见 observations 唯一约束）。
- **儿童/区间**：`ref_low/ref_high` 保持原文单位口径；换算后的对比不用于"正常/异常"判定，避免双重口径。

### 4.5 存量数据与 reindex

- 现有 `app/services/reindex.py` 是存量重算入口：扩展它同时重算 `item_code`（别名表）+ `analysis_*`（单位归一）。支持 `--dry-run`（打印将变更条目）。
- **不自动跑**：上线后由鹏哥手动执行 `python -m app.services.reindex --dry-run` 核对，再正式执行；执行前备份 SQLite 文件（`data/app.db`）。
- 真实库预期：2 份报告 137 条指标中 `mg/dL` 的 4 条（胆固醇 152、HDL 34、LDL 90、肌酐 0.93）转出基准单位并与 `mmol/L` 同项可比；其余字段 `unit_source='same'` 或 `unknown`。

---

## 5. 迁移与接口变更

### 5.1 迁移 0007（Alembic）

`migrations/versions/0007_report_type_and_units.py`：
- `reports` 加 `report_type_source VARCHAR(16) DEFAULT 'default' NOT NULL`、`report_type_confidence FLOAT NULL`
- `observations` 加 `analysis_value FLOAT NULL`、`analysis_unit VARCHAR(16) NULL`、`unit_convert_note VARCHAR(128) DEFAULT '' NOT NULL`、`unit_source VARCHAR(16) DEFAULT 'none' NOT NULL`
- 均为可空/带默认，旧数据立即可用；`downgrade()` 对应 drop。
- 与 0006 不冲突；不重建表、不改 CHECK（除非 §3.5 确认需要放宽 `event_type`）。

### 5.2 接口

| 接口 | 变更 |
|---|---|
| `POST /api/reports` | `report_type` 可留空 → 自动；返回体加 `report_type_source` |
| `GET /api/reports/{id}/fields` | 字段加 `analysis_unit` / `unit_convert_note` / `unit_source`（校对页展示换算提示） |
| `GET /api/observations`（趋势/对比） | 返回归一字段；对比接口**过滤 `unit_source='unknown'`** |
| `PATCH /api/reports/{id}` | 允许改 `report_type`（写 `manual`）；改类型后**需重抽**（前端提示"改类型将按新类型重解析"） |
| `reindex` CLI | 扩展为 item_code + 单位归一 + 类型回填（新报告走自动；存量按规则重判） |

### 5.3 前端影响（**不新增主导航项**，HR-2）

- 导入页：`report_type` 默认"自动判断"（已存在选项，后端接住）；上传后解析期显示"类型识别中"占位。
- 校对页：类型识别结果 + 置信度标签；单位换算提示（"原文 mg/dL，已换算为 mmol/L"）；"类型待确认"高亮。
- 指标表 / 趋势 / 对比卡：展示 `analysis_unit` 口径，不可比记录灰显并标注。
- 现有硬编码"影像报告"文案与后端 7 类统一（§3.5）。

---

## 6. 上线步骤（时间线）

| 阶段 | 内容 | 产出 / 校验 |
|---|---|---|
| T0 准备 | 确认 §3.5 两个待确认点；核对换算系数；备份 `data/app.db` | 确认记录 + 备份文件 |
| T1 迁移 | 写 0007；本地 `alembic upgrade head` → `downgrade -1` → `upgrade head` 双向验 | 迁移可逆 |
| T2 编码 A | `report_type.py` + 解析接线 + 时间线映射 + `report_summaries` 策略；单测 ≥ 30 个样例（7 类各 3–5 条） | 类型准确率 ≥ 90% |
| T3 编码 B | `units.py` + `confirm_report` 接线 + 对比接口过滤；单测覆盖换算表每条 + 未命中 blocked | 换算正确率 100% |
| T4 reindex | 扩展现有 reindex；`--dry-run` 输出对比 → 正式执行 | 真实库：4 条 mg/dL 转出，其余标记正确 |
| T5 回归 | 扩 `regression_l0` 三条新指标；API 冒烟；`npm run build`；浏览器实测校对页 + 趋势 + 对比卡 | 全部通过 |
| T6 发布 | 若 T5 通过 → 发布；不通过 → 修到通过（**不降低门槛**） | 发布记录 |

**估算**：T1 0.5 + T2 1.5 + T3 1.5 + T4 0.5 + T5 1 ≈ **5 个工作日**（并行度有限，串行保守估）。

---

## 7. 验收标准（DoD）

### 7.1 类型识别（G-01）
- [ ] 7 类各≥3 个真实/仿真样例，自动识别正确 → 报表输出准确率明细
- [ ] "出院小结 / 影像 / 病理" 报告：**不生成数值指标**，摘要写入 `report_summaries`
- [ ] `report_type` 不再默认"其他"；仅完全无特征时落 `其他` 且 `confidence` 低于门槛、前端高亮
- [ ] 人工改类型后 `report_type_source='manual'`，重新解析不覆盖
- [ ] 时间线 `event_type` 对新类型映射正确，`timeline_nodes` 不出现非法枚举（422 不出现）

### 7.2 单位归一（G-02）
- [ ] 换算表单测逐条通过（含边界值、保留位数）
- [ ] 真实库 reindex 后：`mg/dL` 的胆固醇/HDL/LDL/肌酐 → 正确基准单位；`analysis_value` 全部非空或 `unknown`
- [ ] **异常标记不因换算改变**（验证：换算前后 `flag` 逐条相等）
- [ ] 未命中单位 → `unit_source='unknown'`，对比接口不返回、前端灰显"暂不可比"
- [ ] 趋势/对比卡只比较同 `analysis_unit`；跨单位错误对比数为 0
- [ ] 校对页展示换算说明；原文 `value_raw/unit` 原样保留

### 7.3 工程门槛
- [ ] `alembic upgrade/downgrade` 双向通过
- [ ] `regression_l0` 原 5 项基线不回退（OTHER 占比、日期正确率等）
- [ ] `npm run build` 通过；API 冒烟通过；浏览器零 page error
- [ ] 主导航 13 项 4 分组未变（HR-2）；原件查看无下载/无新窗口（HR-1 不回退）
- [ ] 不新增手动录入主路径（铁律 1）；分析只用历史报告数据（铁律 3）

---

## 8. 回滚方案

| 触发 | 动作 |
|---|---|
| 发布后数据错误率超门槛 | 代码回滚到 v4 提交；`alembic downgrade` 0007（drop 新列）；reindex 前的 DB 备份恢复 |
| 仅单位换算有误 | 关闭 `unit_source` 判定为 `unknown`（回退到"不比"，不删列），保留类型识别 |
| 仅类型识别误判多 | 类型识别阈值调高 + 人工改回，逐步调参；不阻断入库 |

**回滚前置**：T0 的 `data/app.db` 备份必须存在且校验可读。

---

## 9. 风险与待确认

| # | 风险 / 待确认 | 影响 | 处理 |
|---|---|---|---|
| 1 | 换算系数需医学核对（各系数取常用值，未逐条核） | 数值错 → 对比错 | T0 逐条确认后再编码 |
| 2 | `event_type` 枚举可能不允许 `inpatient/pathology` | 时间线映射失败 | T0 核对 `timeline.py` 常量 + CHECK，必要时迁移放宽 |
| 3 | "检查影像" vs "影像报告" 文案不一致 | 前端不一致、统计分裂 | 后端别名归一 + 前端统一 |
| 4 | reindex 影响存量 `item_code` 与对比结果 | 历史报告口径变化 | 必须 `--dry-run` 先看 diff，鹏哥确认后执行 |
| 5 | 模型兜底误判 | 类型错 → 抽错 | 置信度门槛 0.6 + 人工可改 + 留 source 字段 |
| 6 | 新生儿/儿童单位与区间 | 换算后对比口径混用 | 归一值只用于对比，不覆盖 `flag`；儿科区间单独处理（非本批） |
| 7 | 迁移体量 | 0007 一次加 6 列 | 列均可空/带默认，SQLite 加列成本低，风险可控 |

---

## 10. 开放问题（需鹏哥拍板）

1. 换算基准：尿酸用 `μmol/L` 还是 `mmol/L`？胆固醇类统一 `mmol/L`（已定）是否同意？
2. "检查影像 / 病理 / 出院小结" 是否**完全不抽数值指标**（只写摘要），还是仍保留"尝试抽"（可能误入）？
3. 上线是直接走本次 v4.1，还是先在本地/内网验证 T5 后再决定是否提交？

---

**合规声明**：健康数据处理遵循个人信息保护相关规定；换算与类型识别仅用于信息整理，不构成诊断；AI 结果需保留人工确认与溯源。
