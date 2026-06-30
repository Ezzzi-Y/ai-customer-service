# AI 工单处理工作台 MVP

这是一个基于 FastAPI、LangChain 和 SQLite 的后端 MVP，用于演示用户提交业务工单后，客服通过真实 LLM 进行结构化分析、信息完整性判断、人工确认和状态流转。

## 技术栈

- FastAPI
- SQLAlchemy 2.x
- SQLite
- LangChain + LangChain OpenAI
- Pydantic / Pydantic Settings
- pytest / httpx
- uv

---

## 启动方式

### 1. 配置环境变量

```bash
cd backend
cp .env.example .env
```

编辑 `.env`，将 `OPENAI_API_KEY` 改为真实 Key。其他变量通常无需修改：

| 变量 | 说明 | 默认值 |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy 数据库连接串 | `sqlite:///./ai_customer_service.sqlite3` |
| `LOG_LEVEL` | 应用日志级别 | `INFO` |
| `OPENAI_API_KEY` | LLM API Key（AI 分析必填） | — |
| `OPENAI_BASE_URL` | OpenAI 兼容 API 地址 | `https://api.openai.com/v1` |
| `OPENAI_MODEL` | 模型名称 | `gpt-4.1-mini` |
| `OPENAI_TEMPERATURE` | 模型温度 | `0` |

### 2. 启动后端

```bash
cd backend
uv sync
uv run uvicorn main:app --reload
```

服务启动后会自动创建 SQLite 数据库文件和表结构。默认监听 `http://127.0.0.1:8000`。

### 3. 启动前端调试台

```bash
cd frontend
npm install
npm run dev
```

前端提供可视化的工单创建、列表查看、AI 分析和人工确认界面，可覆盖完整主流程。

---

## 测试方式

### 运行全部测试

```bash
cd backend
uv run pytest
```

### 运行特定测试文件

```bash
uv run pytest tests/test_ticket_flow.py        # 主流程集成测试（含真实 LLM 调用）
uv run pytest tests/test_agent_tools.py         # AI 分析工具单元测试（不调用 LLM）
uv run pytest tests/test_agent_api_guards.py    # API 置信度守卫测试
```

### 测试说明

- 测试使用独立 SQLite 数据库（`test_ai_customer_service.sqlite3`），通过 `conftest.py` 自动配置，不影响开发数据库。
- 每个测试用例前会清理相关表，确保用例间隔离。
- `test_ticket_flow.py` 中的 `test_real_langchain_analysis_and_confirmation` 会调用真实 LLM，需确保 `OPENAI_API_KEY` 可用。
- `test_agent_tools.py` 和 `test_agent_api_guards.py` 不调用 LLM，测试纯规则逻辑和 API 守卫行为。

**运行测试前请确保 `OPENAI_API_KEY` 已配置**（仅真实 LLM 测试需要）。

---

## AI 分析、验证和自动处理思路

### 整体架构

```
FastAPI 接口层
    │
    ▼
LangChainTicketAnalyzer (agent.py)
    │
    ├─► ChatOpenAI 模型
    ├─► System Prompt (prompts/system.md) — 定义业务 skill、工作流和行为规范
    └─► 10 个分析工具 (tools.py) — 封装工单读取、分类、团队映射、信息检查、处理建议等规则引擎
            │
            ▼
    TicketAnalysisService (ticket_analysis_service.py)
            │
            ├─► 关键词规则引擎（业务范围、分类、信息完整性）
            ├─► 恶意/白嫖检测（fraud signal detection）
            ├─► 置信度计算（多因子加权）
            ├─► 自动处理判定（置信度 + 金额 + 分类三元组）
            └─► 数据库写入（分析记录、信息补充请求、状态流转）
```

核心设计原则：**LLM 负责编排调用顺序和撰写自然语言意见，规则引擎负责结构化判定和数据库写入**。LLM 不手写 JSON，所有结构化输出由工具生成，保证结果的可信度和可复现性。

### AI 分析流程（9 步工具链）

Agent 收到 `ticket_id` 后，严格按以下顺序调用工具：

| 步骤 | 工具 | 作用 |
|---|---|---|
| 1 | `read_ticket` | 读取工单标题、正文、客户信息和状态 |
| 2 | `check_content_substance` | 检测工单是否有实质性业务内容（过滤招呼、乱打、测试文本） |
| 2a | `close_ticket_no_substance` | （条件）无实质内容时直接关闭工单，流程终止 |
| 3 | `mark_ticket_analyzing` | 将工单状态标记为 `analyzing` |
| 4 | `detect_business_scope` | 判断是否属于业务受理范围（排除登录、验证码、支付失败等非业务问题） |
| 5 | `classify_ticket` | 基于关键词规则分类（refund / logistics / order_change / after_sales / invoice / complaint / product_consultation / other） |
| 6 | `assign_support_team` | 根据分类映射建议处理团队和角色 |
| 7 | `inspect_required_information` | 检查该分类所需的关键信息是否齐全（如退款需订单号、退款原因、金额） |
| 8 | `recommend_handling_action` | 生成自动处理建议、人工接管建议和风险提示 |
| 9 | `save_ticket_analysis` | 汇总全部结果写入 `ticket_ai_analyses` 表，同时决定工单最终状态 |

### 验证机制（多层守卫）

#### 第一层：内容实质性检测（步骤 2）

在进入正式分析前，先通过 `check_content_substance` 过滤无效工单：

- **打招呼/寒暄检测**：识别中英文招呼语（"你好"、"在吗"、"hello"等），去噪后无其他内容的直接关闭。
- **键盘乱打检测**：识别 `asdf`、`qwer`、`aaaa`、`12345` 等无意义模式，去噪后无残留的直接关闭。
- **测试文本检测**：识别 `test`、`测试测试` 等纯测试内容。
- **短文本+无业务关键词**：有效字符 < 8 且不含订单、退款、发票等业务关键词的直接关闭。

通过 `close_ticket_no_substance` 关闭的工单会自动创建分析记录和确认记录，状态设为 `closed`，不再进入后续步骤。

#### 第二层：业务范围判断（步骤 4）

通过关键词匹配识别非业务受理范围的问题：
- 登录异常、验证码、密码、账号问题
- 支付失败、付款失败、扣款失败
- 系统 Bug、报错、技术故障

命中任一关键词则归为 `other`，置信度上限为 0.45。

#### 第三层：信息完整性检查（步骤 7）

每个业务分类有预设的必填信息项：

| 分类 | 必填信息 |
|---|---|
| refund | 订单号、退款原因、金额或支付信息 |
| invoice | 订单号、发票抬头、税号、接收邮箱 |
| logistics | 订单号、物流问题描述 |
| order_change | 订单号、需要修改的内容 |
| after_sales | 订单号、商品问题描述 |

信息不足时，工单状态变为 `needs_user_info`，并在 `ticket_info_requests` 中记录缺失项，引导用户补充。

#### 第四层：恶意/白嫖信号检测

在 `save_ai_analysis` 阶段，对退款和投诉类工单进行多信号检测：

1. **内容极短且无订单号**：退款/投诉类工单但内容 < 80 字符且无任何订单信息
2. **威胁性语言**：包含"白嫖"、"不退款就曝光"、"举报"、"投诉到底"、"律师函"等
3. **退款信息三无**：无订单号、无金额、无退款原因

每个信号使置信度降低 0.25，最高可降低 0.75。

#### 第五层：置信度守卫

置信度通过多因子加权计算：

```
基础置信度 = 0.88（业务相关且有明确分类）
           = 0.45（非业务范围或 other）

调整因子：
  - 信息不足：-0.20
  - 证据不足（≤1 条）：-0.08
  - 有风险关键词：-0.05
  - 每个恶意信号：-0.25

最终置信度 = clamp(基础 ± 调整, 0.15, 0.95)
```

API 层的置信度守卫规则：

- **CLOSED / NEEDS_USER_INFO 状态**：豁免置信度检查，直接放行。
- **其他状态变更**（confirmed、resolved、in_progress）：必须存在 AI 分析记录且置信度严格 > 0.85，否则返回 409。
- **人工确认接口**（`/agent/tickets/{id}/confirmation`）：不对置信度做限制，人工拥有最终决定权，可覆盖低置信度的 AI 建议。

### 自动处理思路

#### 自动处理条件（三重判定）

工单是否可自动处理由以下三个条件共同决定：

1. **分类允许**：`invoice`、`product_consultation`、`logistics`、`refund`（部分场景）、`order_change`（仅限修改地址/取消未发货订单）
2. **置信度 > 0.85**：AI 对分类、优先级、信息完整性的综合把握度足够高
3. **退款金额 < 100 元**（仅退款类）：从工单文本中正则提取金额（匹配 `XX元` 或 `XX块`），金额 >= 100 元或无金额信息则强制转人工

三个条件全部满足 → 自动处理，工单状态直接变为 `resolved`，AI 的处理意见自动作为最终处理结果。

任一条件不满足 → 转人工复核，工单状态变为 `analyzed`（信息不足时变为 `needs_user_info`）。

#### 始终需要人工的类别

以下类别无论条件如何均强制转人工：
- **complaint**：投诉类涉及用户情绪和舆情风险
- **after_sales**：售后涉及退换货、维修等复杂实物流程
- **other**：分类不明确，需人工判断

#### 处理意见（handling_opinion）设计

Agent 在 `save_ticket_analysis` 时生成处理意见作为核心产出，要求：
- 以客服团队/系统口径撰写（非 AI 助手口吻）
- 包含问题定性和具体处理方案
- 引用工单中的实际订单号、金额等关键信息
- 人工客服可采纳、参考修改或完全重写

#### 自动处理范围声明

退款、打款、修改订单、物流拦截等真实外部操作不会被执行。MVP 只在数据库里记录处理建议、客服确认结果和状态流转。自动处理"的含义是在工单系统中自动完成状态推进和结论记录，不涉及外部业务系统的真实调用。

### 状态流转总览

```
draft → submitted → analyzing → analyzed → confirmed → resolved
                    │                              ↑
                    ├─→ needs_user_info → draft ───┘
                    │   (用户补充信息后重新提交)
                    │
                    ├─→ closed
                    │   (无实质性内容，直接关闭)
                    │
                    └─→ resolved
                        (高置信度 + 低风险 + 可自动处理类别，跳过人工确认)
```

### 日志覆盖

- 应用启动和关闭
- 数据库表初始化
- HTTP 请求方法、路径、状态码、耗时
- 用户侧创建、提交、修改、列表查询
- 客服侧列表查询、AI 分析、补充信息、确认、状态更新
- LangChain Agent 构建、LLM 调用、工具调用、分析结果摘要
- 日志不会输出 API Key，也不会完整输出用户工单正文

---

## 主流程接口

### 用户创建工单草稿

```http
POST /user/tickets
Content-Type: application/json

{
  "title": "我要申请退款",
  "content": "订单号 A10001，收到的商品破损，希望退款。",
  "customer_name": "张三",
  "customer_id": "customer-001",
  "channel": "web"
}
```

### 用户提交工单

```http
POST /user/tickets/{ticket_id}/submit
```

### 客服触发 AI 分析

```http
POST /agent/tickets/{ticket_id}/analyze
```

该接口会调用真实 LangChain OpenAI Agent。分析结果保存到 `ticket_ai_analyses`。如果 AI 判断信息不足，工单状态变为 `needs_user_info`，并写入 `ticket_info_requests`。

### 客服确认或修改 AI 建议

```http
PATCH /agent/tickets/{ticket_id}/confirmation
Content-Type: application/json

{
  "final_category": "refund",
  "final_priority": "medium",
  "final_team": "after_sales_refund_team",
  "handling_opinion": "经人工核实，同意 AI 退款审核建议。",
  "manual_note": "已核实订单信息和退款原因，确认通过。"
}
```

人工确认不限制置信度——人工拥有最终决定权。

### 客服更新状态

```http
PATCH /agent/tickets/{ticket_id}/status
Content-Type: application/json

{
  "status": "resolved"
}
```

状态允许前进或回退。非豁免状态变更受置信度守卫保护。
