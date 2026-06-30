# AI 工单处理工作台 MVP 需求文档

## 1. 项目目标

实现一个最小可用的 AI 工单处理工作台后端服务，用于演示用户提交业务工单后，系统通过 AI 辅助客服完成分类、优先级判断、信息完整性检查、处理建议生成和人工确认。

本项目重点不是完整客服系统 CRUD，而是展示：

- 用户提交和修改工单
- 客服查看和处理工单
- AI 对业务工单进行结构化分析
- AI 判断信息是否完整
- AI 给出判断依据、置信度和处理建议
- AI 对不完整工单要求用户补充信息
- 客服可确认或修改 AI 建议
- 工单状态支持前进和回退

## 2. 技术范围

后端技术栈：

- FastAPI
- LangChain
- SQLite
- SQLAlchemy
- Pydantic
- pytest

AI 分析方式：

- 使用 LangChain 接入真实 LLM
- 不提供 mock 分析器兜底；缺少模型配置时，AI 分析接口应明确报错
- AI 输出必须为结构化数据
- AI 结果不直接作为最终结论，必须允许客服确认或修改

非目标：

- 不实现登录鉴权
- 不实现复杂权限系统
- 不实现完整派单流程
- 不实现线上部署
- 不真实执行自动修复动作
- 不真实执行退款、打款、修改订单、物流拦截等外部业务操作；MVP 只在数据库中记录处理建议、人工确认结果和工单状态

## 3. 角色与接口边界

虽然不实现鉴权，但接口按角色分开。

### 3.1 用户侧

用户负责：

- 创建工单
- 查看自己提交的工单
- 修改草稿或被要求补充信息的工单
- 重新提交工单

用户侧接口前缀：

- `/user/tickets`

### 3.2 客服侧

客服负责：

- 查看待处理工单
- 查看工单详情
- 触发 AI 分析
- 查看 AI 分析结果
- 要求用户补充信息
- 人工确认或修改 AI 建议
- 更新工单状态

客服侧接口前缀：

- `/agent/tickets`

## 4. 核心流程

### 4.1 正常处理流程

1. 用户创建工单，初始状态为 `draft`
2. 用户提交工单，状态变为 `submitted`
3. 客服查看工单
4. 客服触发 AI 分析
5. 系统生成 AI 分析结果
6. 若信息完整，状态变为 `analyzed`
7. 客服查看分类、优先级、摘要、依据、建议团队、处理建议
8. 客服人工确认或修改 AI 建议
9. 工单状态变为 `confirmed`
10. 客服更新为 `in_progress`
11. 处理完成后更新为 `resolved` 或 `closed`

### 4.2 信息不完整流程

1. 用户提交工单
2. 客服触发 AI 分析
3. AI 判断信息不足
4. 系统生成需要补充的问题
5. 客服可将工单状态回退为 `needs_user_info`
6. 用户修改或补充工单内容
7. 用户重新提交，状态回到 `submitted`
8. 客服再次触发 AI 分析

### 4.3 非业务相关工单流程

1. 用户提交工单
2. AI 分析后判断不属于受理范围
3. 分类为 `other`
4. 建议客服人工回复或关闭
5. 登录异常、支付异常、账号问题、技术故障等非业务问题统一归为 `other`

## 5. 客服团队假设

系统内假定存在 5 个客服团队，只保留 `team` 概念，不再设置 `group`。

| 团队标识 | 团队名称 | 负责范围 |
|---|---|---|
| `finance_team` | 财务咨询团队 | 发票、发票抬头、税号、付款凭证、财务相关售前/售后咨询 |
| `product_team` | 产品咨询团队 | 商品信息、服务内容、规格、使用方式、购买前咨询 |
| `logistics_team` | 物流团队 | 发货、配送、物流延迟、未收到货、物流破损 |
| `order_complaint_team` | 订单与投诉团队 | 订单修改、取消订单、订单异常、用户投诉、升级问题 |
| `after_sales_refund_team` | 售后与退款团队 | 售后服务、退换货、维修、退款申请、退款进度 |

### 5.1 分类到团队映射

| 工单分类 | 默认建议团队 |
|---|---|
| `invoice` | `finance_team` |
| `product_consultation` | `product_team` |
| `logistics` | `logistics_team` |
| `order_change` | `order_complaint_team` |
| `complaint` | `order_complaint_team` |
| `after_sales` | `after_sales_refund_team` |
| `refund` | `after_sales_refund_team` |
| `other` | `order_complaint_team` |

## 6. 工单数据字段

### 6.1 工单基础字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | UUID / int | 是 | 工单唯一标识 |
| `title` | string | 是 | 工单标题 |
| `content` | string | 是 | 用户提交的工单正文 |
| `customer_name` | string | 否 | 用户名称 |
| `customer_id` | string | 否 | 用户标识，MVP 中用于模拟用户身份 |
| `channel` | string | 否 | 来源渠道，默认 `web` |
| `status` | enum | 是 | 工单状态 |
| `created_at` | datetime | 是 | 创建时间 |
| `updated_at` | datetime | 是 | 更新时间 |
| `submitted_at` | datetime | 否 | 最近一次提交时间 |

## 7. 工单状态

工单状态包括：

- `draft`：草稿，用户可编辑，客服一般不可处理
- `submitted`：用户已提交，等待客服处理
- `analyzing`：AI 分析中
- `analyzed`：AI 已分析，等待客服确认
- `needs_user_info`：需要用户补充信息，状态回退给用户
- `confirmed`：客服已确认 AI 建议或人工结论
- `in_progress`：处理中
- `resolved`：已解决
- `closed`：已关闭

状态允许回退，尤其是：

- `submitted` -> `needs_user_info`
- `analyzed` -> `needs_user_info`
- `needs_user_info` -> `draft`
- `needs_user_info` -> `submitted`
- `confirmed` -> `submitted`
- `in_progress` -> `submitted`
- `resolved` -> `in_progress`

MVP 阶段不强制复杂状态机，但接口需要允许客服显式更新状态。

## 8. 工单分类

只受理业务相关工单。

分类枚举：

- `invoice`：发票/财务咨询
- `product_consultation`：产品或售前咨询
- `logistics`：物流问题
- `order_change`：订单修改
- `complaint`：投诉
- `after_sales`：售后服务
- `refund`：退款申请
- `other`：其他或非业务受理范围

以下问题统一归为 `other`：

- 登录异常
- 支付异常
- 账号问题
- 技术故障
- 系统 Bug
- 无明确业务诉求的问题

## 9. AI 分析字段

AI 分析结果需要包含以下结构化字段。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `category` | enum | 是 | 工单分类 |
| `priority` | enum | 是 | 优先级 |
| `summary` | string | 是 | 工单摘要 |
| `confidence` | float | 是 | 置信度，范围 0-1 |
| `evidence` | array[string] | 是 | 判断依据或证据 |
| `suggested_team` | enum | 是 | 建议处理团队 |
| `suggested_assignee_role` | string | 否 | 建议处理角色 |
| `is_business_related` | boolean | 是 | 是否属于业务受理范围 |
| `is_auto_processable` | boolean | 是 | 是否适合自动处理 |
| `auto_process_suggestion` | string | 否 | 自动处理或自动修复建议 |
| `needs_more_info` | boolean | 是 | 是否需要补充信息 |
| `missing_info_questions` | array[string] | 否 | 需要向用户补充确认的问题 |
| `needs_human_review` | boolean | 是 | 是否建议人工接管 |
| `risk_notes` | array[string] | 否 | 风险提示 |
| `model_name` | string | 否 | 使用的 AI 模型或 mock 分析器名称 |
| `raw_output` | json/string | 否 | 原始 AI 输出，便于调试 |
| `created_at` | datetime | 是 | 分析生成时间 |

### 9.1 置信度定义

`confidence` 表示 AI 对本次结构化分析结论是否可靠的综合把握度，范围为 `0-1`。

该值综合反映以下判断是否可靠：

- 工单分类是否明确
- 优先级判断是否有充分依据
- 建议团队是否匹配
- 用户提供的信息是否足够支撑结论
- 是否存在明显冲突、缺失或歧义

`confidence` 不表示：

- 真实业务处理成功率
- 自动处理成功率
- LLM 输出的严格统计概率
- 用户诉求真实性概率

建议解释区间：

- `0.85 - 1.00`：分类、团队、优先级都很明确，关键信息基本完整
- `0.65 - 0.84`：大方向明确，但有少量信息缺失或优先级不够确定
- `0.40 - 0.64`：能判断大致类别，但证据不足，需要补充信息或人工判断
- `< 0.40`：内容模糊、类别冲突、非业务相关或无法可靠判断

`suggested_team` 只能取以下枚举之一：

- `finance_team`
- `product_team`
- `logistics_team`
- `order_complaint_team`
- `after_sales_refund_team`

## 10. 优先级

优先级枚举：

- `low`
- `medium`
- `high`
- `urgent`

优先级判断规则：

- 普通咨询、常规发票、普通订单修改：`low` 或 `medium`
- 退款、售后、物流延迟：通常为 `medium`
- 投诉、金额较大、用户强烈不满：`high`
- 威胁曝光、重大损失、批量影响：`urgent`

## 11. AI 判断逻辑要求

AI 分析应基于工单标题和正文，输出：

- 是否属于业务相关工单
- 工单业务分类
- 优先级
- 简短摘要
- 判断把握度
- 判断依据
- 建议处理团队
- 是否适合自动处理
- 如果可以，给出自动处理或修复建议
- 如果信息不足，给出需要补充的问题
- 如果风险较高或结论不明确，建议人工接管

AI 分析结果必须能够解释判断依据，不能只给结论。

## 12. 信息完整性要求

AI 应检查不同类别工单所需的关键信息。

### 12.1 退款申请

建议检查：

- 订单号
- 退款原因
- 是否已收货
- 支付或订单金额

缺失时可要求补充。

### 12.2 发票/财务咨询

建议检查：

- 订单号
- 发票抬头
- 税号
- 发票类型
- 接收邮箱

缺失时可要求补充。

### 12.3 产品咨询

建议检查：

- 咨询的商品或服务
- 具体问题
- 购买前使用场景或需求

缺失时可要求补充。

### 12.4 物流问题

建议检查：

- 订单号
- 收货手机号或收货人
- 物流单号
- 问题描述，例如未收到、破损、延迟

缺失时可要求补充。

### 12.5 投诉

建议检查：

- 投诉对象
- 具体事件
- 期望解决方式
- 是否涉及金额或时限

投诉类即使信息不完整，也通常建议人工接管。

### 12.6 订单修改

建议检查：

- 订单号
- 需要修改的内容
- 修改原因
- 是否已发货

### 12.7 售后服务

建议检查：

- 订单号
- 商品名称
- 问题描述
- 图片或凭证说明
- 期望处理方式

## 13. 人工确认字段

客服确认或修改 AI 建议时，需要支持以下字段。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `final_category` | enum | 是 | 客服确认后的最终分类 |
| `final_priority` | enum | 是 | 客服确认后的最终优先级 |
| `final_team` | enum | 是 | 客服确认后的处理团队 |
| `accept_auto_process` | boolean | 是 | 是否接受 AI 自动处理建议 |
| `manual_note` | string | 否 | 客服备注 |
| `confirmed_at` | datetime | 是 | 确认时间 |

人工确认后，工单状态更新为 `confirmed`。

`final_team` 只能取以下枚举之一：

- `finance_team`
- `product_team`
- `logistics_team`
- `order_complaint_team`
- `after_sales_refund_team`

## 14. API 需求

### 14.1 用户创建工单草稿

`POST /user/tickets`

请求字段：

- `title`
- `content`
- `customer_name`
- `customer_id`
- `channel`

行为：

- 创建工单
- 初始状态为 `draft`

响应：

- 创建后的工单详情

### 14.2 用户提交工单

`POST /user/tickets/{ticket_id}/submit`

行为：

- 将工单状态更新为 `submitted`
- 写入 `submitted_at`

响应：

- 更新后的工单详情

### 14.3 用户查看自己的工单列表

`GET /user/tickets`

支持：

- 按 `customer_id` 查询
- 按状态筛选
- 分页

响应：

- 工单列表

### 14.4 用户查看工单详情

`GET /user/tickets/{ticket_id}`

响应：

- 工单基础信息
- 当前状态
- 如需补充信息，展示补充问题

### 14.5 用户修改工单

`PATCH /user/tickets/{ticket_id}`

允许状态：

- `draft`
- `needs_user_info`

请求字段：

- `title`
- `content`

行为：

- 用户修改工单内容
- 若原状态为 `needs_user_info`，可回到 `draft` 或保持 `needs_user_info`

响应：

- 更新后的工单详情

### 14.6 客服查看工单列表

`GET /agent/tickets`

支持：

- 按状态筛选
- 按分类筛选
- 按优先级筛选
- 分页

响应：

- 工单列表
- 最新 AI 分析摘要，如果存在

不传 `status`、`category`、`priority` 等筛选参数时，客服侧应返回所有工单列表。

### 14.7 客服查看工单详情

`GET /agent/tickets/{ticket_id}`

响应：

- 工单基础信息
- 最新 AI 分析结果
- 人工确认结果

### 14.8 客服触发 AI 分析

`POST /agent/tickets/{ticket_id}/analyze`

行为：

- 将工单状态更新为 `analyzing`
- 执行 AI 分析
- 保存分析结果
- 如果 AI 判断信息完整，状态更新为 `analyzed`
- 如果 AI 判断信息不足，状态可更新为 `needs_user_info`
- 如果分类为 `other`，仍保存分析结果，建议客服人工处理或关闭

响应：

- AI 分析结果
- 更新后的工单状态

### 14.9 客服要求用户补充信息

`POST /agent/tickets/{ticket_id}/request-info`

请求字段：

- `questions`
- `note`

行为：

- 保存客服要求补充的问题
- 工单状态更新为 `needs_user_info`

响应：

- 更新后的工单详情

### 14.10 客服确认或修改 AI 建议

`PATCH /agent/tickets/{ticket_id}/confirmation`

请求字段：

- `final_category`
- `final_priority`
- `final_team`
- `accept_auto_process`
- `manual_note`

行为：

- 保存人工确认结果
- 工单状态更新为 `confirmed`

响应：

- 更新后的工单详情

### 14.11 客服更新工单状态

`PATCH /agent/tickets/{ticket_id}/status`

请求字段：

- `status`

行为：

- 显式更新工单状态
- 允许状态前进或回退

响应：

- 更新后的工单状态

### 14.12 健康检查

`GET /health`

响应：

- 服务状态
- 数据库连接状态

## 15. 数据库需求

最小需要四张表。

MVP 使用 SQLite。服务启动时自动创建 SQLite 数据库文件和表结构，不要求手动创建数据库或执行迁移脚本。

### 15.1 `tickets`

存储工单基础信息和当前状态。

### 15.2 `ticket_ai_analyses`

存储 AI 分析结果。

一个工单可以有多次 AI 分析记录，详情接口默认展示最新一次。

### 15.3 `ticket_confirmations`

存储客服人工确认结果。

MVP 阶段一个工单可以只保留一条确认结果，重复确认时更新原记录。

### 15.4 `ticket_info_requests`

存储 AI 或客服要求用户补充的信息。

字段包括：

- `ticket_id`
- `questions`
- `note`
- `requested_by`，取值 `ai` 或 `agent`
- `created_at`
- `resolved_at`

## 16. AI 分析实现假设

MVP 阶段直接使用 `LangChainTicketAnalyzer` 接入真实 LLM，不实现 mock 分析器。

`LangChainTicketAnalyzer` 需要使用 LangChain `create_agent` 构建 Agent，并通过封装 tools 和 skill 完成分析。

Agent 组成：

- `app/agents/prompts/system.md`：定义业务工单分析流程、业务范围、分类、团队、置信度、外部操作限制和输出要求
- `app/agents/tools.py`：封装业务范围判断、分类建议、团队映射、信息完整性检查、处理建议等工具
- Agent 最终输出 JSON，后端解析并校验为 AI 分析结构化 schema

Agent 需要先调用工具获得分析依据，再按以下业务规则生成结构化结果：

- 包含“发票、抬头、税号、付款凭证” -> `invoice`
- 包含“商品、规格、参数、怎么用、适不适合、购买前” -> `product_consultation`
- 包含“物流、快递、没收到、派送、破损” -> `logistics`
- 包含“改地址、改订单、取消订单、修改订单” -> `order_change`
- 包含“投诉、差评、曝光、维权” -> `complaint`
- 包含“售后、维修、换货、退换、质量问题” -> `after_sales`
- 包含“退款、退钱、退款进度” -> `refund`
- 登录异常、支付异常、账号问题、技术问题 -> `other`

AI 分析器需要输出统一 schema，方便后续替换真实 LLM。

## 17. 自动处理建议规则

系统不真实执行自动处理，只输出建议。

示例：

- 发票/财务咨询：建议补充发票抬头、税号、订单号，转财务咨询团队处理
- 产品咨询：建议根据商品或服务信息生成售前答复，必要时转产品咨询团队
- 物流问题：建议查询物流轨迹，缺订单号时要求补充
- 订单修改：若未发货，可建议自动修改地址或备注；若已发货，建议转人工
- 投诉类：高优先级，建议人工接管
- 售后服务：建议检查订单、商品问题描述和凭证，符合规则可发起售后流程
- 退款类：建议检查订单状态、支付状态、退款规则，符合条件时在工单中记录“建议退款审核通过/转人工复核”等处理结论；MVP 不真实发起退款或调用支付系统
- 非业务相关：不建议自动处理，提示客服人工回复或关闭

## 18. 测试需求

基本测试覆盖：

- 用户创建草稿工单成功
- 用户提交工单成功
- 用户查看自己的工单成功
- 用户修改草稿或待补充信息工单成功
- 客服查看工单列表成功
- 客服触发 AI 分析成功
- AI 分析结果包含所有必填字段
- AI 分析可以给出 5 个团队之一作为 `suggested_team`
- 信息不足时工单可进入 `needs_user_info`
- 用户补充后可重新提交
- 客服确认或修改 AI 建议成功
- 客服可以前进或回退工单状态
- 登录异常、支付异常等分类为 `other`
- 健康检查成功

## 19. 日志需求

后端需要提供基础日志体系。

日志要求：

- 日志级别通过 `LOG_LEVEL` 环境变量配置，默认 `INFO`
- 日志输出到控制台，便于本地演示和调试
- 记录应用启动、关闭和数据库表初始化
- 记录 HTTP 请求方法、路径、状态码和耗时
- 记录用户侧创建、提交、修改、列表查询等关键操作
- 记录客服侧列表查询、AI 分析、补充信息、确认、状态更新等关键操作
- 记录 LangChain Agent 构建、工具调用和分析结果摘要
- 不输出 API Key
- 不完整输出用户工单正文

## 20. 交付内容

需要交付：

- 后端源代码
- 数据库模型
- 用户侧 API
- 客服侧 API
- AI 分析器
- 测试用例
- README

README 需要包含：

- 项目简介
- 技术栈
- 启动方式
- 数据库配置
- 测试方式
- API 演示流程
- 用户侧和客服侧接口说明
- AI 分析、信息完整性检查、状态回退和自动处理建议的设计说明

## 21. 验收标准

MVP 通过标准：

- 服务可以启动
- 数据库可以连接并创建表
- 用户可以创建、修改、提交工单
- 用户和客服接口路径分开
- 客服可以查看和分析工单
- AI 分析结果字段完整
- AI 可以判断信息是否完整
- AI 建议团队只能是预设 5 个客服团队之一
- 信息不足时可以回退给用户补充
- 用户补充后可以重新提交
- 登录异常、支付异常等非业务工单归为 `other`
- 客服可以确认或修改 AI 建议
- 客服可以前进或回退状态
- 测试可以运行通过
- README 可以指导他人完成完整演示流程
