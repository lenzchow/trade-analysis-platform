# 美股研究工作台（第一版）

这是一个只在本机运行的中文美股研究网页：React/Vite 前端、FastAPI 后端，行情和资料通过 Vibe-Trading 的只读 HTTP MCP 获取，OpenAI 只负责基于已取得证据生成中文解读。

第一版支持美股个股和 ETF、日线技术指标、15 种 K 线形态标注、基本面/基金资料、会话缓存和来源/截止时间展示。不包含券商连接、下单、风险管理、组合分析或买卖建议。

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

打开 <http://127.0.0.1:5173/fundamentals>。也可以先打开 `/technical`；没有 `symbol` 时页面会保留搜索引导，不会擅自选择股票。

生产式本地预览可先运行 `pnpm build`，再用同一个 FastAPI 进程托管 `backend/static`。前端开发服务器的 `/api` 会代理到 `127.0.0.1:8910`。

## 配置

- `VIBE_TRADING_MCP_URL`：只读 Vibe-Trading MCP 地址。
- `OPENAI_API_KEY`：只放在后端环境变量，不会发送到浏览器。
- `OPENAI_MODEL`：默认 `gpt-5.6-terra`，可覆盖为账号可用的模型。
- `API_HOST` / `API_PORT`：本地 FastAPI 监听配置（默认 127.0.0.1:8910）。

## API

- `GET /api/health`
- `GET /api/search?q=AAPL`
- `GET /api/assets/{symbol}/technical?range=6m|1y|3y|5y`
- `POST /api/assets/{symbol}/fundamentals`
- `POST /api/assets/{symbol}/technical-interpretation`

OpenAI 或 MCP 失败不会伪造新数据：AI 失败时页面仍显示确定性指标并单独标记不可用；部分财务/ETF 字段为空时显示缺失清单。

## 验证

```bash
pnpm test
pnpm build
PYTHONPATH=backend pytest -q
```
