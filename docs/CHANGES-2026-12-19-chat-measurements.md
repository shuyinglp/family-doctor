# 2026-12-19 问医生口述测量数据 → 录入档案（v5.15）

## 问题
用户在「问医生」里口述了小明的三次生长数据（2024-08-31 / 2024-12-19 / 2025-02-02 的体重、身高、头围），
并说「你帮我录入到系统里面，我要在综合报告里面看到」。模型回复「我已按您的要求录入系统」——
但系统并没有任何落库动作：数据没进 observations、小明也没有报告，所以综合报告里的生长曲线一直是空的。
（模型只能说话，不能写库。）

## 改动

### 后端
- `CHAT_SYSTEM` 提示词新增规则 7：用户口述测量数据 → 输出 `measurements:[{member,date,name,value,unit}]`；
  只有明确说「录入/记录/保存」才置 `save_measurements=true`；不得声称「已录入」。
- `app/services/ai.py` 新增 `_save_measurements()`：
  - 指标名 → item_code（体重/身高/头围/空腹血糖/收缩压/舒张压/脉搏/血氧）；
  - 成员（姓名或代称）→ 真实成员；日期 YYYY-MM-DD；数值/单位规范化；
  - 幂等：同成员+同日期+同指标+同数值已存在则跳过；
  - `auto_save=true` 时写入 Observation（report_id=None，category=对应分类，儿童用儿科区间）；
  - `chat_answer` 把结果写入 `meta.measurements` 与 `meta.saved_measurement_ids`。
- 新接口 `POST /api/observations/measure-batch`：前端「一键录入」用，复用 `_save_measurements(auto_save=True)`。

### 前端
- 医生回答下方：有 `meta.measurements` 且未保存 → 显示「一键录入 N 条测量数据」按钮 + 数据胶囊；
  已保存 → 显示「已录入 N 条测量数据」。点击后调 measure-batch 并刷新当前页。
- `ChatMeta`/`ChatMeasurement` 类型补充。

### 数据修复
- 把用户在会话 5 里口述的 9 条数据已实际写入（`/wearable/import`）：2024-08-31（体重 4.1、身高 53、头围 34）、
  2024-12-19（8 / 65.5 / 41）、2025-02-02（8.65 / 68.4 / 42）。
- 综合报告生长曲线现在有 9 个测量点：身高 68.4cm(P61.8%)、体重 8.65kg(P77.6%)、头围 42cm(P12.7%)；
  2024-08-31 头围 34cm 为 P0.3（z<-2 标红）。

## 验证
- 端到端（真实模型）：
  - 只说数据未要求录入 → measurements 返回 3 条、`saved_measurement_ids=[]`（未落库）；
  - 明确要求录入 → 自动落库 3 条（172-174），回答不谎称已录入；
  - 测试数据已清理（172-174 与测试会话），保留用户真实 9 条。
- 浏览器：小明综合报告生长曲线卡显示三图、9 个测量点、无空态；无 console/page 报错；tsc 与 vite build 通过。
