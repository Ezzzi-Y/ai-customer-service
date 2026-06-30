import json
import re
from contextlib import contextmanager
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Ticket, TicketAIAnalysis, TicketConfirmation
from app.db.session import SessionLocal
from app.tickets.enums import TicketStatus
from app.tickets.service import analysis_to_info_request


CATEGORY_TEAM_MAP = {
    "invoice": "finance_team",
    "product_consultation": "product_team",
    "logistics": "logistics_team",
    "order_change": "order_complaint_team",
    "complaint": "order_complaint_team",
    "after_sales": "after_sales_refund_team",
    "refund": "after_sales_refund_team",
    "other": "order_complaint_team",
}

ROLE_MAP = {
    "invoice": "财务客服专员",
    "product_consultation": "产品咨询专员",
    "logistics": "物流客服专员",
    "order_change": "订单处理专员",
    "complaint": "投诉处理专员",
    "after_sales": "售后服务专员",
    "refund": "退款审核专员",
    "other": "人工客服专员",
}

AUTO_ACTIONS = {
    "invoice": "核对订单、发票抬头、税号和接收邮箱后，在工单中记录开票或补票处理结论。",
    "product_consultation": "根据商品信息和用户场景生成售前答复，必要时转产品咨询团队补充说明。",
    "logistics": "查询物流轨迹并在工单中记录延迟、破损或未签收的处理建议。",
    "order_change": "确认订单是否已发货；未发货可记录修改地址或取消订单建议，已发货则转人工复核。",
    "complaint": "记录投诉事实和用户诉求，建议人工接管并优先处理。",
    "after_sales": "核对订单、商品问题和凭证后，在工单中记录售后处理建议。",
    "refund": "检查订单状态、支付状态和退款规则，符合条件时在工单中记录退款审核建议，不真实发起退款。",
    "other": "非当前业务受理范围或分类不明确，建议人工回复或关闭。",
}

REQUIRED_INFORMATION = {
    "refund": [
        ("订单号", ["订单号", "订单"]),
        ("退款原因", ["退款", "原因", "破损", "不想要", "错拍"]),
        ("金额或支付信息", ["金额", "元", "支付"]),
    ],
    "invoice": [
        ("订单号", ["订单号", "订单"]),
        ("发票抬头", ["抬头"]),
        ("税号", ["税号"]),
        ("接收邮箱", ["邮箱", "邮件"]),
    ],
    "product_consultation": [
        ("咨询商品或服务", ["商品", "产品", "服务"]),
        ("具体问题", ["规格", "参数", "怎么用", "适不适合", "区别"]),
    ],
    "logistics": [
        ("订单号", ["订单号", "订单"]),
        ("物流问题描述", ["没收到", "破损", "延迟", "物流", "快递"]),
    ],
    "order_change": [
        ("订单号", ["订单号", "订单"]),
        ("需要修改的内容", ["地址", "取消", "修改", "备注"]),
    ],
    "complaint": [
        ("具体事件", ["投诉", "差评", "不满", "曝光", "维权"]),
        ("期望解决方式", ["希望", "要求", "处理", "赔偿", "退款"]),
    ],
    "after_sales": [
        ("订单号", ["订单号", "订单"]),
        ("商品问题描述", ["质量", "坏", "破损", "维修", "换货", "退换"]),
    ],
}


def dumps(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def loads(value: str | dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not value:
        return {}
    data = json.loads(value)
    return data if isinstance(data, dict) else {}


def contains_any(text: str, keywords: list[str]) -> list[str]:
    lowered = text.lower()
    return [keyword for keyword in keywords if keyword.lower() in lowered]


def extract_refund_amount(text: str) -> float | None:
    """从工单文本中提取退款金额。返回 None 表示未找到金额。"""
    match = re.search(r"(\d+(?:\.\d{1,2})?)\s*[元块]", text)
    if match:
        return float(match.group(1))
    return None


def count_fraud_signals(text: str, category: str) -> int:
    """统计恶意/白嫖工单的可疑信号数量。"""
    signals = 0
    lowered = text.lower()

    # 信号1: 退款/投诉类但内容极短且无订单号
    if category in {"refund", "complaint"} and len(text) < 80:
        if not contains_any(text, ["订单号", "订单", "购买", "买了", "下单"]):
            signals += 1

    # 信号2: 包含威胁性或恶意白嫖语言
    if contains_any(text, ["白嫖", "免费送", "不退款就", "曝光你们", "举报", "投诉到底", "法庭见", "律师函"]):
        signals += 1

    # 信号3: 退款请求但无订单号、无金额、无退款原因
    if category == "refund":
        has_order = bool(contains_any(text, ["订单号", "订单"]))
        has_amount = extract_refund_amount(text) is not None
        has_reason = bool(contains_any(text, ["因为", "由于", "质量问题", "破损", "不想要", "错拍", "发错"]))
        if not has_order and not has_amount and not has_reason:
            signals += 1

    return signals


def normalize_category(category: Any) -> str:
    if category in CATEGORY_TEAM_MAP:
        return str(category)
    return "other"


# ── 无实质性内容检测 ──────────────────────────────────────────────

# 纯打招呼/寒暄关键词（中英文）
GREETING_KEYWORDS: list[str] = [
    "你好", "您好", "大家好", "你好呀", "您好呀",
    "在吗", "在不在", "在不在线", "有人吗", "在么",
    "哈喽", "嗨", "嗨喽",
    "hello", "hi", "hey", "yo", "there",
    "早上好", "中午好", "下午好", "晚上好", "早安", "晚安",
    "good morning", "good afternoon", "good evening",
    "what's up", "how are you", "howdy", "sup",
]

# 键盘乱打/无意义模式
MEANINGLESS_PATTERNS: list[str] = [
    "asdf", "qwer", "zxcv", "uiop", "hjkl", "nm,.",
    "asdfg", "qwert", "zxcvb", "yuiop",
    "1234", "abcd", "test", "test测试",
    "aaaa", "bbbb", "cccc", "dddd", "eeee",
    "1111", "2222", "3333", "4444", "5555",
    "。。。。", "。。。。。。",
    "？？？", "？？？？",
    "。。。", "……",
]


def _strip_noise(text: str) -> str:
    """去除空格、标点、emoji、数字后返回纯文本，用于判断是否有实质内容。

    保留中文字符、英文字母，去除标点、数字、空白和 emoji。
    """
    import re as _re

    # 去除 emoji 和其他 Unicode 符号字符
    cleaned = _re.sub(
        r"[\U0001F600-\U0001F64F"
        r"\U0001F300-\U0001F5FF"
        r"\U0001F680-\U0001F6FF"
        r"\U0001F1E0-\U0001F1FF"
        r"\U00002702-\U000027B0"
        r"\U000024C2-\U000024FF"
        r"\U0001F100-\U0001F251"
        r"\U0001F900-\U0001F9FF"
        r"\U0001FA00-\U0001FA6F"
        r"\U0001FA70-\U0001FAFF"
        r"\U00002600-\U000026FF"
        r"\U0000FE00-\U0000FEFF"
        r"\U0000200D"
        r"\U0000200C"
        r"\U0000200E"
        r"\U0000200F"
        r"]+",
        "",
        text,
    )
    # 去除数字、ASCII 标点和空白，保留字母和中文字符
    cleaned = _re.sub(r"[\d\s" + _re.escape(r"""!"#$%&'()*+,-./:;<=>?@[\]^_`{|}~""") + r"]+", "", cleaned)
    return cleaned


def detect_content_substance(title: str, content: str) -> dict[str, Any]:
    """检测工单标题和正文是否包含实质性内容。

    返回:
        is_substantial: 是否有实质性内容
        reason: 判定理由
        should_close_directly: 是否应该直接关闭
    """
    full_text = f"{title} {content}".strip()
    # 去除噪声后仅保留有意义字符
    meaningful = _strip_noise(full_text)
    meaningful_len = len(meaningful)

    # 规则 1: 有意义字符极少
    if meaningful_len < 3:
        return {
            "is_substantial": False,
            "reason": "工单内容过短，无有效文字信息。",
            "should_close_directly": True,
        }

    # 规则 2: 纯招呼/寒暄，无实质问题
    stripped = full_text.strip().lower()
    # 去掉标点符号看是否仅剩招呼语
    import re as _re

    bare = _re.sub(r"[^\w\u4e00-\u9fff]", "", stripped)
    bare_cn_en = _re.sub(r"[^\w\u4e00-\u9fff]", "", stripped)

    greeting_only = False
    if bare_cn_en:
        # 检查是否完全由招呼语关键词组成
        for kw in GREETING_KEYWORDS:
            bare_cn_en = bare_cn_en.replace(kw.lower(), "")
        greeting_only = len(bare_cn_en) < 3

    if greeting_only:
        return {
            "is_substantial": False,
            "reason": "工单仅包含打招呼或寒暄内容，无具体业务诉求。",
            "should_close_directly": True,
        }

    # 规则 3: 键盘乱打/无意义模式 — 匹配后剩余几乎无内容
    bare_lower = bare.lower()
    for pattern in MEANINGLESS_PATTERNS:
        bare_lower = bare_lower.replace(pattern, "")
    if len(bare_lower) < 3:
        return {
            "is_substantial": False,
            "reason": "工单内容为无意义字符或测试文本，无实际业务内容。",
            "should_close_directly": True,
        }

    # 规则 4: 有意义字符较少（< 8）且不含任何业务关键词
    if meaningful_len < 8:
        business_signals = [
            "订单", "退款", "发票", "物流", "快递", "售后",
            "投诉", "修改", "取消", "维修", "换货",
            "order", "refund", "invoice", "logistics",
        ]
        has_business_signal = any(kw.lower() in full_text.lower() for kw in business_signals)
        if not has_business_signal:
            return {
                "is_substantial": False,
                "reason": "工单内容过短且无业务关键信息，无法判断用户诉求。",
                "should_close_directly": True,
            }

    return {
        "is_substantial": True,
        "reason": "工单包含有效的业务或问题描述内容。",
        "should_close_directly": False,
    }


class TicketAnalysisService:
    def __init__(self, db: Session, model_name: str | None) -> None:
        self.db = db
        self.model_name = model_name

    def get_ticket(self, ticket_id: int) -> Ticket:
        ticket = self.db.get(Ticket, ticket_id)
        if ticket is None:
            raise ValueError(f"Ticket {ticket_id} not found.")
        return ticket

    def read_ticket(self, ticket_id: int) -> dict[str, Any]:
        ticket = self.get_ticket(ticket_id)
        return {
            "id": ticket.id,
            "title": ticket.title,
            "content": ticket.content,
            "customer_name": ticket.customer_name,
            "customer_id": ticket.customer_id,
            "channel": ticket.channel,
            "status": ticket.status.value,
        }

    def ticket_text(self, ticket_id: int) -> str:
        ticket = self.get_ticket(ticket_id)
        return f"标题：{ticket.title}\n内容：{ticket.content}"

    def mark_analyzing(self, ticket_id: int) -> dict[str, Any]:
        ticket = self.get_ticket(ticket_id)
        previous_status = ticket.status.value
        ticket.status = TicketStatus.ANALYZING
        self.db.commit()
        return {"ticket_id": ticket.id, "previous_status": previous_status, "status": ticket.status.value}

    def detect_business_scope(self, ticket_id: int) -> dict[str, Any]:
        text = self.ticket_text(ticket_id)
        non_business_keywords = [
            "登录",
            "验证码",
            "密码",
            "账号",
            "支付失败",
            "付款失败",
            "扣款失败",
            "系统 bug",
            "bug",
            "报错",
            "技术故障",
        ]
        matched = contains_any(text, non_business_keywords)
        return {
            "ticket_id": ticket_id,
            "is_business_related": not bool(matched),
            "matched_keywords": matched,
            "suggested_category": "other" if matched else None,
            "reason": "命中非业务受理范围关键词" if matched else "未命中明确非业务关键词",
        }

    def detect_substantial_content(self, ticket_id: int) -> dict[str, Any]:
        """检测工单是否包含实质性业务内容。"""
        ticket = self.get_ticket(ticket_id)
        return detect_content_substance(ticket.title, ticket.content)

    def close_ticket_no_substance(self, ticket_id: int, reason: str) -> dict[str, Any]:
        """直接关闭无实质性内容的工单。

        创建分析记录和确认记录，状态设为 closed。
        """
        ticket = self.get_ticket(ticket_id)

        analysis = TicketAIAnalysis(
            ticket_id=ticket_id,
            category="other",
            priority="low",
            summary=f"无实质性内容工单：{ticket.title}",
            confidence=0.0,
            evidence=[reason],
            suggested_team=CATEGORY_TEAM_MAP["other"],
            suggested_assignee_role=ROLE_MAP["other"],
            is_business_related=False,
            is_auto_processable=False,
            auto_process_suggestion="该工单无实质性内容，系统直接关闭。",
            needs_more_info=False,
            missing_info_questions=[],
            needs_human_review=False,
            risk_notes=[],
            handling_opinion=f"该工单经系统检测为无实质性内容工单，已自动关闭。判定理由：{reason}",
            model_name=self.model_name,
            raw_output={"no_substance_reason": reason},
        )
        self.db.add(analysis)
        self.db.flush()

        ticket.status = TicketStatus.CLOSED

        confirmation = TicketConfirmation(
            ticket_id=ticket_id,
            final_category="other",
            final_priority="low",
            final_team=CATEGORY_TEAM_MAP["other"],
            handling_opinion=f"系统自动关闭：{reason}",
        )
        self.db.add(confirmation)
        self.db.commit()
        self.db.refresh(analysis)
        self.db.refresh(ticket)

        return {
            "ticket_id": ticket_id,
            "analysis_id": analysis.id,
            "status": ticket.status.value,
            "reason": reason,
        }

    def classify_ticket(self, ticket_id: int, is_business_related: bool) -> dict[str, Any]:
        if not is_business_related:
            return {
                "ticket_id": ticket_id,
                "category": "other",
                "matched_keywords": [],
                "evidence": ["该工单命中非业务受理范围规则。"],
            }

        text = self.ticket_text(ticket_id)
        rules = [
            ("complaint", ["投诉", "差评", "曝光", "维权", "严重不满"]),
            ("refund", ["退款", "退钱", "退款进度"]),
            ("after_sales", ["售后", "维修", "换货", "退换", "质量问题"]),
            ("logistics", ["物流", "快递", "没收到", "派送", "破损", "延迟"]),
            ("order_change", ["改地址", "改订单", "取消订单", "修改订单", "收货地址"]),
            ("invoice", ["发票", "抬头", "税号", "付款凭证"]),
            ("product_consultation", ["商品", "规格", "参数", "怎么用", "适不适合", "购买前"]),
        ]
        for category, keywords in rules:
            matched = contains_any(text, keywords)
            if matched:
                return {
                    "ticket_id": ticket_id,
                    "category": category,
                    "matched_keywords": matched,
                    "evidence": [f"命中关键词：{keyword}" for keyword in matched],
                }
        return {
            "ticket_id": ticket_id,
            "category": "other",
            "matched_keywords": [],
            "evidence": ["未命中明确业务分类关键词。"],
        }

    def assign_support_team(self, ticket_id: int, category: str) -> dict[str, Any]:
        normalized_category = normalize_category(category)
        return {
            "ticket_id": ticket_id,
            "category": normalized_category,
            "suggested_team": CATEGORY_TEAM_MAP[normalized_category],
            "suggested_assignee_role": ROLE_MAP[normalized_category],
        }

    def inspect_required_information(self, ticket_id: int, category: str) -> dict[str, Any]:
        normalized_category = normalize_category(category)
        text = self.ticket_text(ticket_id)
        present: list[str] = []
        missing: list[str] = []
        for name, keywords in REQUIRED_INFORMATION.get(normalized_category, []):
            if contains_any(text, keywords):
                present.append(name)
            else:
                missing.append(name)
        return {
            "ticket_id": ticket_id,
            "category": normalized_category,
            "needs_more_info": bool(missing),
            "missing_info_questions": [f"请补充{name}。" for name in missing],
            "present_information": present,
        }

    def recommend_handling_action(
        self,
        ticket_id: int,
        category: str,
        is_business_related: bool,
        needs_more_info: bool,
    ) -> dict[str, Any]:
        normalized_category = normalize_category(category)
        text = self.ticket_text(ticket_id)
        high_risk_hits = contains_any(text, ["投诉", "差评", "曝光", "维权", "严重", "赔偿"])

        # 只有能安全自动办理的类别才支持自动处理
        # refund: 需额外检查金额（在 save_ai_analysis 中处理）
        # order_change: 仅修改地址、取消未发货订单等可自动办理
        # after_sales: 售后涉及退换货、维修等复杂流程，需人工复核
        # complaint / other: 始终需要人工介入
        auto_category = normalized_category in {"invoice", "product_consultation", "logistics", "refund"}
        if not auto_category and normalized_category == "order_change":
            order_auto_keywords = ["改地址", "修改地址", "收货地址", "取消订单", "取消"]
            auto_category = bool(contains_any(text, order_auto_keywords))

        return {
            "ticket_id": ticket_id,
            "category": normalized_category,
            "is_auto_processable": is_business_related
            and not needs_more_info
            and auto_category,
            "auto_process_suggestion": AUTO_ACTIONS[normalized_category],
            "needs_human_review": (not is_business_related)
            or needs_more_info
            or normalized_category in {"complaint", "other", "after_sales"}
            or bool(high_risk_hits),
            "risk_notes": [f"命中高风险关键词：{keyword}" for keyword in high_risk_hits],
        }

    def save_ai_analysis(
        self,
        ticket_id: int,
        scope_result: str,
        classification_result: str,
        team_result: str,
        information_result: str,
        handling_result: str,
        auto_process_suggestion: str | None = None,
        handling_opinion: str | None = None,
    ) -> dict[str, Any]:
        ticket = self.get_ticket(ticket_id)
        scope = loads(scope_result)
        classification = loads(classification_result)
        team = loads(team_result)
        information = loads(information_result)
        handling = loads(handling_result)

        category = normalize_category(classification.get("category"))
        is_business_related = bool(scope.get("is_business_related", category != "other"))
        needs_more_info = bool(information.get("needs_more_info", False))
        evidence = classification.get("evidence") if isinstance(classification.get("evidence"), list) else []
        if scope.get("reason"):
            evidence.append(str(scope["reason"]))
        present_information = information.get("present_information")
        if isinstance(present_information, list) and present_information:
            evidence.append("已提供关键信息：" + "、".join(str(item) for item in present_information))
        if not evidence:
            evidence = ["工具未找到充分分类证据，建议人工复核。"]

        risk_notes = handling.get("risk_notes") if isinstance(handling.get("risk_notes"), list) else []
        priority = self.priority_for(ticket_id, category, risk_notes)

        # 恶意/白嫖检测
        ticket_text = self.ticket_text(ticket_id)
        fraud_signals = count_fraud_signals(ticket_text, category)

        confidence = self.confidence_for(
            is_business_related=is_business_related,
            category=category,
            needs_more_info=needs_more_info,
            evidence_count=len(evidence),
            risk_count=len(risk_notes),
            fraud_signals=fraud_signals,
        )

        # 判定是否可自动处理：置信度 > 0.85 + 退款金额 < 100 元
        is_auto_processable = bool(handling.get("is_auto_processable", False))
        needs_human_review = bool(handling.get("needs_human_review", True))
        if not is_auto_processable:
            needs_human_review = True
        if is_auto_processable and confidence <= 0.85:
            is_auto_processable = False
            needs_human_review = True
        if is_auto_processable and category == "refund":
            refund_amount = extract_refund_amount(ticket_text)
            if refund_amount is None or refund_amount >= 100:
                is_auto_processable = False
                needs_human_review = True

        # 自动处理时无需人工复核
        if is_auto_processable:
            needs_human_review = False

        analysis_payload = {
            "category": category,
            "priority": priority,
            "summary": self.summary_for(ticket, category),
            "confidence": confidence,
            "evidence": evidence,
            "suggested_team": team.get("suggested_team") or CATEGORY_TEAM_MAP[category],
            "suggested_assignee_role": team.get("suggested_assignee_role") or ROLE_MAP[category],
            "is_business_related": is_business_related,
            "is_auto_processable": is_auto_processable,
            "auto_process_suggestion": auto_process_suggestion
            or handling.get("auto_process_suggestion")
            or AUTO_ACTIONS[category],
            "needs_more_info": needs_more_info,
            "missing_info_questions": information.get("missing_info_questions")
            if isinstance(information.get("missing_info_questions"), list)
            else [],
            "needs_human_review": needs_human_review,
            "risk_notes": risk_notes,
            "handling_opinion": handling_opinion
            or auto_process_suggestion
            or handling.get("auto_process_suggestion")
            or AUTO_ACTIONS[category],
            "model_name": self.model_name,
            "raw_output": {
                "scope": scope,
                "classification": classification,
                "team": team,
                "information": information,
                "handling": handling,
            },
        }
        analysis = TicketAIAnalysis(ticket_id=ticket_id, **analysis_payload)
        self.db.add(analysis)
        self.db.flush()

        # 状态判定
        if needs_human_review:
            # 需要人工复核：状态设为 ANALYZED，等待人工给出最终处理意见
            ticket.status = TicketStatus.ANALYZED
            if analysis.needs_more_info:
                ticket.status = TicketStatus.NEEDS_USER_INFO
                analysis_to_info_request(self.db, analysis)
        else:
            # 无需人工复核：自动生成确认记录，使用 AI 的处理意见作为最终意见，标记为已解决
            ticket.status = TicketStatus.RESOLVED
            confirmation = TicketConfirmation(
                ticket_id=ticket_id,
                final_category=category,
                final_priority=priority,
                final_team=team.get("suggested_team") or CATEGORY_TEAM_MAP[category],
                handling_opinion=handling_opinion
                or auto_process_suggestion
                or handling.get("auto_process_suggestion")
                or AUTO_ACTIONS[category],
            )
            self.db.add(confirmation)

        self.db.commit()
        self.db.refresh(analysis)
        self.db.refresh(ticket)
        return {
            "ticket_id": ticket_id,
            "analysis_id": analysis.id,
            "status": ticket.status.value,
            "analysis": analysis_payload,
        }

    def priority_for(self, ticket_id: int, category: str, risk_notes: list[str]) -> str:
        text = self.ticket_text(ticket_id)
        urgent_hits = contains_any(text, ["曝光", "维权", "重大损失", "批量", "起诉"])
        if urgent_hits:
            return "urgent"
        if category == "complaint" or risk_notes:
            return "high"
        if category in {"refund", "after_sales", "logistics", "order_change"}:
            return "medium"
        return "low"

    @staticmethod
    def confidence_for(
        *,
        is_business_related: bool,
        category: str,
        needs_more_info: bool,
        evidence_count: int,
        risk_count: int,
        fraud_signals: int = 0,
    ) -> float:
        if not is_business_related or category == "other":
            confidence = 0.45
        else:
            confidence = 0.88
            if needs_more_info:
                confidence -= 0.2
            if evidence_count <= 1:
                confidence -= 0.08
            if risk_count:
                confidence -= 0.05
        # 恶意/白嫖信号显著降低置信度
        confidence -= fraud_signals * 0.25
        return round(max(0.15, min(confidence, 0.95)), 2)

    @staticmethod
    def summary_for(ticket: Ticket, category: str) -> str:
        compact_content = ticket.content.strip()
        if len(compact_content) > 90:
            compact_content = compact_content[:90] + "..."
        category_labels = {
            "invoice": "发票/财务咨询",
            "product_consultation": "产品咨询",
            "logistics": "物流问题",
            "order_change": "订单修改",
            "complaint": "投诉",
            "after_sales": "售后服务",
            "refund": "退款申请",
            "other": "其他或非业务问题",
        }
        return f"用户提交{category_labels.get(category, '工单')}：{ticket.title}。{compact_content}"


@contextmanager
def create_ticket_analysis_service_context(model_name: str | None):
    db = SessionLocal()
    try:
        yield TicketAnalysisService(db=db, model_name=model_name)
    finally:
        db.close()
