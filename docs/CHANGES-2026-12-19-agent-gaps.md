# v5.1 / v5.2 家庭智能医生「功能层缺口」补齐（2026-12-19）

承接 v5.0（整个 Web 应用 = 智能家庭医生 Agent）。本批补齐《四、功能层的缺口（按优先级）》里未做的 5 项。

## 一、P1 复查提醒闭环（v5.1）

| 层 | 改动 |
|---|---|
| 提示词 | `CHAT_SYSTEM` 要求模型在 `reminders` 里返回复查建议（`member` 用代称，`interval_months` 为月数，`content` 为事项），并明确不要把「出现不适请及时就医」写成复查建议 |
| 解析 | `app/services/chat_meta.py`：`normalize_model_reminders`（模型返回优先）+ `parse_review_suggestions`（兜底文本解析：行首点名、列表编号、分句合并、条件句排除） |
| 落库 | `chat_messages.meta_json` 的 `reminders`（成员姓名、到期日 = 今天 + 间隔、间隔说明、事项） |
| 接口 | `POST /api/reminders/from-message`：批量创建；同一 `source_message_id` + 成员 + 到期日 + 内容幂等，重复点击不重复建 |
| 界面 | 医生回答下方「一键加入复查提醒（N 条）」+ 预览胶囊；点击后变「已加入复查提醒」 |

## 二、P0 对话内导入泛化（v5.1）

| 层 | 改动 |
|---|---|
| 识别 | 模型 `need_ingest`（附件像一份未导入的新报告）+ `detect_need_ingest`（附件文字含报告特征词 / 回答说「尚未导入」）；回答已确认导入时不提示 |
| 落库 | 回答的 `meta.attachment_file/attachment_name`（本轮附件哈希与原名）；用户消息上也记附件 |
| 接口 | `POST /api/chat/ingest` 支持 `attachment_file`（复用会话里已保存的原文件，无需重新上传） |
| 界面 | 医生回答下的「导入这份报告到档案」按钮：先让用户确认归属成员（默认用医生点名的成员），再导入；导入后按钮消失，提示到「报告与校对」确认 |

## 三、P1 就诊摘要与就诊准备打通（v5.1）

| 层 | 改动 |
|---|---|
| 接口 | `POST /api/visit/digest`：结合成员档案（异常指标、报告、体检发现、基本信息）+ 最近 8 条对话，生成分点摘要 + 问题清单 + 建议科室；模型不可用时用档案事实兜底；只读不改档案 |
| 接口 | `POST /api/visit/prepare` 新增 `extra_questions`（放最前、去重）与 `ignore_extra` |
| 界面 | 医生回答下「整理成就诊摘要」→ 自动生成摘要并带入「就诊准备」页；摘要卡片可编辑、可随打印稿输出（`print-digest`） |
| 界面 | 就诊准备页新增「从对话生成摘要」入口；切换成员时清空不匹配的摘要 |

## 四、P1 附件保真 / 会话内回看（v5.1）

| 层 | 改动 |
|---|---|
| 存储 | 附件原文件存 `data/chat_attachments/<sha256>.<ext>`；`chat_messages` 记 `attachment_name / attachment_file / attachment_path` |
| 接口 | `GET /api/chat/attachments/{message_id}/file`（inline 回看原图/PDF）；`POST /api/chat` 支持 `attachment_file` + `attachment_name` 继续追问同一附件 |
| 提示词 | `attachment.source` 告诉模型「原始图片/PDF 已保存、可回看，OCR 文字可能丢失表格/图表结构，关键数值请提示核对原图」 |
| 界面 | 用户气泡里显示附件缩略图/文件名（点击查看原图）；输入框上方「正在追问：xx」条；「继续追问」一键填入 |
| 附带 | `GET /api/chat/search?q=` 历史对话搜索 + 重新生成 `POST /api/chat/messages/{id}/regen`（旧回答保留，生成时临时摘掉旧回答避免照抄） |

## 五、P2 成本/时延 + 可解释性（v5.2）

| 层 | 改动 |
|---|---|
| 上下文按需裁剪 | `build_context(focus_member_id=…)`：已入库指标 > 200 条且问题点名了唯一成员（或只选一位成员）时，只带该成员全部指标 + 其他成员最近一次异常；`knowledge` 同步只带重点成员；`payload.context_mode=focused` + 说明 |
| 历史按需裁剪 | 会话历史：最近 4 条全文（1200 字）+ 更早 4 条截短（300 字），上限 8 条 |
| 缓存 | `call_llm` 进程内 LRU（64 条，键 = sha256(模型+温度+system+user)）；模型配置变更时清空；命中时记录 `cache_hit` |
| 观测 | 回答 `meta.cost = {latency_ms, cache_hit, context_mode, observations, history}`；界面在回答下方以小字显示「x.x 秒 / 命中缓存」 |
| 可解释性 | 回答 `meta.sources`：回答里的明文日期（YYYY-MM-DD / 年月日）+ 指标名 → 匹配上下文 evidence（模型给的 evidence 编号也并入）；界面末尾「依据」一行可点小字，点开报告原件 |

## 六、迁移与数据

- 迁移 `0010_chat_meta_attach_source`：`chat_messages.meta_json`、`attachment_name/attachment_file/attachment_path`；`reminders.source_message_id`。
- 本地库迁移前已备份：`data/db.sqlite3.bak-v51-pre`。

## 七、边界与已知取舍

- 复查日期取医生给出区间的「上限」（如 6~12 个月 → 12 个月后），保守、避免过早复查；可在提醒里手动改。
- 来源只认回答里写出日期/指标名的记录，匹配不到就不显示，不编造。
- 上下文裁剪只在指标多（>200 条）且问题点名唯一成员时启用；问题泛问全家时仍带全家全量。
- 语音提问仅保留接口 `POST /api/chat/voice`（记录已听写的文字），前端未接麦克风（不同浏览器支持不一致）。
