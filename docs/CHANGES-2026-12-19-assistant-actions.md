# 2026-12-19 智能医生的可执行动作（v5.16）

定位：整个系统就是智能家庭医生 Agent —— 所有操作应可通过与智能医生对话完成。

## 改动

### 提示词（CHAT_SYSTEM 规则 8）
新增「actions」动作清单：模型在用户明确表达意图时输出结构化动作，没提就给空数组：
- `save_measurements`：口述测量数据 → 录入档案（体重/身高/头围/血糖/血压/脉搏/血氧）
- `add_reminder`：新建复查提醒（member/due_date/content；无 due_date 用 interval_months）
- `reminder_status`：完成 / 重新打开提醒（id 或 member+content 模糊匹配）
- `update_member`：改成员信息（relation/gender/birth_date/blood_type/allergies/chronic_conditions/past_surgeries/note）
- `add_member`：新增家庭成员（name/relation/gender/birth_date…）
- `set_reference_range`：调整某指标参考区间（item_code 或中文名 item_name；low/high/text）
- `visit_digest`：定位就诊准备页
规则：能对得上用代称；不确定成员或缺少必要字段时先反问，不要瞎填；执行后系统回执，模型不必说“已执行”。

### 后端
- 新增 `app/services/assistant_actions.py`：`execute_actions(db, actions, name_map, member_names, default_member, today)`
  - 校验 + 执行 + 回执（{type, ok, message, …}）；单个动作失败不影响其它；未知 type 返回说明；
  - 幂等：save_measurements 复用 `_save_measurements`（同人同日同指标同值跳过）；add_reminder 同成员同内容同到期日去重；
  - reminder_status 健壮化：去引号、去「复查/提醒」修饰词、无内容取该成员最近未完成；
  - set_reference_range 按 item_code + gender + 月龄段 更新或新增；update_member 白名单字段；add_member 同名已存在则提示；
  - visit_digest 只做导航提示（避免回答阶段再嵌套一次模型调用）。
- `chat_answer` 接入：模型输出的 `actions` 被校验执行，回执放进 `meta.actions`；
  若 actions 已成功 `save_measurements`，则不再走旧的 `measurements+save_measurements` 自动落库，避免重复。

### 前端
- 医生回答下方展示回执 chips：「✓ 已为 小明 新增复查提醒：复查血常规（到期 2027-03-01）」；
  失败动作用黄色警示样式（`doc-action-fail`）。
- `ChatMeta.actions` 类型（ChatActionReceipt）。

## 验证（真实模型，端到端）
- 「帮我给小明加一个复查提醒：2027-03-01 复查血常规」→ `add_reminder ok`，页面回执正确显示；
- 「把刚才那条「复查血常规」的提醒标记为已完成」→ `reminder_status ok`（同会话上下文）；
- 「小明的血型是A型，你帮我更新一下档案」→ `update_member ok`（fields: blood_type）；
- 「请帮我录入 小明 2026-08-01 体重 10.2 身高 80 头围 47」→ `save_measurements ok`（3 条落库）；
- 测试产生的数据/消息已清理（保留用户真实 9 条测量 + 5 条提醒 + 原有会话）。
- 无 console / page 报错；tsc 与 vite build 通过。
