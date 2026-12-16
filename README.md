# Family Doctor（家庭医生智能体）

本目录是「家庭医生智能体」项目的根目录，后续所有代码、配置与文档都放在这里。

## 项目状态

需求、原型与详细设计已完成：[docs/PRD.md](docs/PRD.md)（产品需求）、[docs/design.md](docs/design.md)（系统详细设计）、[docs/requirements.md](docs/requirements.md)（需求基线）、`prototype/index.html`（九页原型）。当前阶段：P0 后端与前端已完成并验证。

## 本地运行

```bash
# 后端（首次需创建虚拟环境并安装依赖）
python -m venv .venv
.venv/Scripts/python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 前端开发模式（另一个终端）
cd frontend && npm install && npm run dev
```

前端开发模式访问 `http://127.0.0.1:5173`，API 代理到 8000 端口。构建后 `npm run build` 生成 `frontend/dist`，由 FastAPI 直接托管，访问 `http://127.0.0.1:8000`。

若从 `pypi.org` 安装失败，使用上面的清华镜像；npm 已配置 npmmirror 镜像。

## Docker 部署

```bash
docker compose up --build -d
```

数据卷挂载到 `./data`，环境变量见 `.env.example`（复制为 `.env` 后填写 DeepSeek Key）。

## P0 已实现

- 成员档案：新增、查询、编辑、删除（级联清理关联数据）
- 报告上传：文件存储、SHA-256 去重、状态记录；P1 接入 OCR/LLM 识别
- 指标录入：原值/数值双存、参考区间判定、人工修订与版本链
- 时间线：指标入库自动生成事件
- 趋势图：同指标跨报告折线
- 数据导出与全量删除、参考区间种子数据（含儿科区间）
- Alembic 初始迁移、前端构建、Docker Compose

## 约定

- 项目根目录：`family-doctor/`
- 所有开发内容均在此目录内进行
- 本地私有部署，健康数据不离开本机；调用 DeepSeek 前需做去标识化处理
- `data/`、`*.sqlite3`、`*.db` 不入库
