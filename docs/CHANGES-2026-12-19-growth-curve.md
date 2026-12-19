# 2026-12-19 儿童生长曲线（v5.12）

## 背景
此前生长曲线是 P3 的半成品：内置 7 个月龄点的近似参考值（REFS），界面只显示「最近一条身高/体重」，
没有真正的曲线图，且只有 `指标趋势` 页一张卡片。

## 改动

### 数据（WHO 儿童生长标准 0–5 岁 LMS）
- 参考标准换成 **WHO 儿童生长标准（2006/2007）0–5 岁 LMS 参数**，来源：
  rcpch/rcpchgrowth-python `data_tables/who/who_under_five_{male,female}_{height,weight,ofc}.json`。
- 整理为 `app/services/data/who_growth_lms.json`（男/女 × 身高/体重/头围 × 0–60 月龄，每项 [L,M,S]，约 8.5KB）。
- 百分位/z 分数用 WHO LMS 公式计算：`Z = ((value/M)^L − 1)/(L·S)`（L=0 取 ln），P 截断在 0.1–99.9。

### 后端
- `app/services/growth.py` 重写：
  - `zscore / percentile / value_at_percentile`（LMS）
  - `growth_series`：按 0–60 月龄算百分位 + z + level（|z|>2 提示 high/low），支持 头围/体重/身高 名称兜底
  - `growth_curves`：生成 P3/P15/P50/P85/P97 五条参考线（0–60 月龄）
  - `member_growth_bundle`：整包（成员信息 + 测量点 + 三类参考线），非儿童返回不可用
- 新接口 `GET /api/growth/curve?member_id=`（原有 `GET /api/growth` 保留，字段扩展：month/kind/value/*_z/level/report_id）。

### 前端
- 新增 `GrowthCurveCard`：SVG 折线图（x = 月龄 0–60，y = 数值）：
  - P3–P97 参考带（灰绿填充）+ P3/P15/P50/P85/P97 线（P50 加粗）
  - 孩子的测量点折线与圆点（|z|>2 标红），悬停显示「日期 · 月龄 · 值 · 百分位」
  - 身高 / 体重 / 头围 三个切换
  - 无记录时显示空态提示（仍画出参考带）
- 只对**儿童成员**显示（选中 12 岁以下儿童时出现）；成人趋势页不再出现该卡。
- 趋势页页头副标题在查看成人时提示「儿童生长曲线见右下（xx）」。
- 文案标注参考标准与「仅用于家庭趋势观察，不构成医学诊断」。

## 验证
- 单测：男 24 月身高 87.13 → z=0、P50；男 60 月 110.5 → z=0.12。
- 临时插入小明 5 条测量（12 月/24 月）：身高 88.5→P99.9、96.0→P99.8；体重 12.6→P99.3、14.8→P95.7（符合 WHO 表）。
- 浏览器：成人趋势页无曲线卡；切到小明显示 WHO 0–5 岁曲线卡、参考带、2 个测量点，切「体重」正常；
  清空数据后显示「还没有身高记录」+ 参考带空态；无 console / page 报错；tsc 与 vite build 通过。
- 测试用测量数据已删除。
