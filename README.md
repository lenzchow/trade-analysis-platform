# 美股研究工作台（第一版）

这是一个只在本机运行的中文美股研究网页：React/Vite 前端、FastAPI 后端，行情和资料通过 Vibe-Trading 的只读 HTTP MCP 获取，OpenAI 只负责基于已取得证据生成中文解读。

第一版支持美股个股和 ETF、日线技术指标、15 种 K 线形态标注、基本面/基金资料、本机浏览器 AI 报告缓存和来源/截止时间展示，并新增研究假设、策略版本、单标的回测、风险指标、模拟组合与每日信号。不包含券商连接、下单或买卖建议。

## 启动

推荐准备 Python 3.11+、Node.js 20+。Vibe-Trading 当前官方运行环境是 Python 3.11+；本项目后端本身可在 3.10+ 运行，但建议整套使用同一个 3.11 环境。本项目不会启动或调用 shell、券商和交易工具。

```bash
cp .env.example .env
# 在 .env 中填写 OPENAI_API_KEY（可留空，留空时仍展示确定性指标）

# Intel macOS 若 pip 触发 cryptography/llvmlite 源码编译，先让 Conda 提供二进制依赖：
conda install -n vibe-research -y --override-channels -c conda-forge \
  cmake pkg-config openssl cryptography llvmlite numba
python -m pip install -e '.[dev]'
python -m pip install -U vibe-trading-ai
pnpm install

# 终端 1：Vibe-Trading 只读 HTTP MCP（保持运行）
vibe-trading-mcp --transport http --host 127.0.0.1 --port 8900

# 终端 2：本网页 FastAPI
PYTHONPATH=backend uvicorn app.main:app --host 127.0.0.1 --port 8910 --reload

# 终端 3：本网页 Vite 前端
pnpm dev
```

打开 <http://127.0.0.1:5173/fundamentals>。基本面和技术面页面默认不会调用 AI，只有点击各自的“AI解读”按钮才会请求模型；之后再次搜索同一标的会优先读取本机浏览器缓存。顶部导航还提供“策略实验室”“回测与风险”“组合与信号”：先在策略实验室保存草稿并确认版本，再运行回测，最后在模拟组合查看信号。也可以先打开 `/technical`；没有 `symbol` 时页面会保留搜索引导，不会擅自选择股票。

生产式本地预览可先运行 `pnpm build`，再用同一个 FastAPI 进程托管 `backend/static`。前端开发服务器的 `/api` 会代理到 `127.0.0.1:8910`。

## 配置

- `VIBE_TRADING_MCP_URL`：只读 Vibe-Trading MCP 地址。
- `OPENAI_API_KEY`：只放在后端环境变量，不会发送到浏览器。
- `OPENAI_BASE_URL`：可选的 OpenAI 兼容 API 地址；配置中转站时填写，通常以 `/v1` 结尾。中转站 Token 仍放在 `OPENAI_API_KEY`，不要放到前端。
- `OPENAI_MODEL`：默认 `gpt-5.6-terra`，可覆盖为账号可用的模型。
- `OPENAI_API_MODE`：默认 `responses`；如果中转站只提供 `/v1/chat/completions`，设为 `chat_completions`。
- `API_HOST` / `API_PORT`：本地 FastAPI 监听配置（默认 127.0.0.1:8910）。

## API

- `GET /api/health`
- `GET /api/search?q=AAPL`
- `GET /api/assets/{symbol}/technical?range=6m|1y|3y|5y`
- `POST /api/assets/{symbol}/fundamentals`（请求体 `analyze: false` 只抓取确定性数据；`analyze: true` 才调用 AI）
- `POST /api/assets/{symbol}/technical-interpretation`
- `POST /api/assets/{symbol}/theses` / `GET /api/theses?symbol=AAPL`
- `POST /api/strategies` / `POST /api/strategies/{id}/confirm` / `GET /api/strategies/{id}/versions`
- `POST /api/backtests`（返回 `job_id`）/ `GET /api/jobs/{id}` / `GET /api/backtests/{id}`
- `POST /api/paper-portfolios` / `GET /api/paper-portfolios` / `GET /api/signals?symbol=AAPL`

OpenAI 或 MCP 失败不会伪造新数据：AI 失败时页面仍显示确定性指标并单独标记不可用；部分财务/ETF 字段为空时显示缺失清单。当前本地 MVP 使用 SQLite 保存研究、策略、任务和回测元数据；仓储边界可替换为 PostgreSQL，历史数据层可替换为 Parquet + DuckDB。后台回测在 FastAPI 进程内异步执行，浏览器关闭不会取消任务；服务器重启恢复队列属于后续 Worker 阶段。

## 验证

```bash
pnpm test
pnpm build
PYTHONPATH=backend pytest -q
```
