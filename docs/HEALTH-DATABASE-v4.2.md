# 健康数据库 v4.2

| 项目 | 内容 |
|---|---|
| 日期 | 2026-12-19 |
| 背景 | 鹏哥指出体检报告里不止指标数据——还有健康问卷、主检建议、影像结论、科室小结、人体警示灯（器官分布） |

## 1. 新增数据模型：report_findings（迁移 0008）
体检报告的非数值信息统一落到 report_findings：
- kind：advisory(主检建议) / exam_result(影像结论) / department(科室小结) / questionnaire(问卷)
- organ：器官归类（眼/耳鼻喉/口腔/甲状腺/胸腔-肺/心脏/肝/胆/胰/脾/肾/胃肠/脊柱-颈椎/泌尿-前列腺/头颈-血管/内分泌-代谢/血液/肿瘤标志物/一般检查/其他）
- title / detail / value / severity(info|attention|important) / source_page / source_quote / source

## 2. 抽取（app/services/profile_extract.py）
- 主检报告「医师建议」：编号条目解析（1、标题 + 建议原文），剥来源前缀（胸部CT平扫: → 肺结节影）、可读化（血清尿酸测定增高:473 → 血清尿酸偏高）
- 影像/彩超/DR 结论：【影像名】块内 `项目:结论` 行
- 科室小结异常项
- 健康体检问卷（标注已填写）
- severity：先判「未见明显异常/正常」→ info；含结节/脂肪肝/钙化/增生/结晶/息肉/异常/偏高/偏低→ attention；恶性/癌/肿瘤→ important

## 3. 人体健康画像 API（app/api/health_profile.py）
`GET /api/health-profile/{member_id}`：
- 基本信息（姓名/年龄/关系）+ 报告覆盖（份数、日期）
- **器官分布 organs**：器官 → 异常问题列表（跨两次报告去重，取最近一条；点击可回原件对应页 source_page）
- **跨期对比 diff**：new(新出现) / persisted(持续存在) / resolved(本次未见)
- **数值跨期 numeric_changes**：单位归一后可比指标（当前 3 项：尿酸 410→473、肌酐 85.3→86.6、血糖 4.81→4.79）
- findings：按 kind 分组的全部发现

## 4. 前端（指标趋势页顶部 HealthProfileCard）
- 器官卡片网格：每个器官显示问题标签（点击打开原件查看器，带页码锚点）
- 新出现 / 持续存在 / 本次未见 三列
- 数值变化 chips（↑↓→）
- 免责声明：不诊断、不作为医疗意见

## 5. 验证
- 真实库：report_findings 59 条（2026 报告 34 / 2025 报告 25）；画像 organs 9 个器官、new 6 / persisted 7 / resolved 2、numeric_changes 3
- 浏览器实测：器官卡片 9 个、点击问题标签打开原件查看器（系统内查看）、无 pageerror
- regression_l0 全绿；compileall 通过；alembic head = 0008
