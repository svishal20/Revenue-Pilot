"""
Shared enum definitions.

These map to native PostgreSQL enum types. Keeping them in one module
avoids state-machine drift between models that reference the same
concept (e.g. opportunities.status and agent_actions.status share the
OpportunityStatus state machine defined in the architecture doc).
"""
import enum


class UserRole(str, enum.Enum):
    MERCHANT_ADMIN = "merchant_admin"


class CustomerSegment(str, enum.Enum):
    NEW = "new"
    ACTIVE = "active"
    AT_RISK = "at_risk"
    CHURNED = "churned"
    VIP = "vip"


class MarginBand(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RelationType(str, enum.Enum):
    CROSS_SELL = "cross_sell"
    UPSELL = "upsell"
    BUNDLE = "bundle"


class OrderStatus(str, enum.Enum):
    CART_ABANDONED = "cart_abandoned"
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentStatus(str, enum.Enum):
    CREATED = "created"
    AUTHORIZED = "authorized"
    CAPTURED = "captured"
    FAILED = "failed"
    REFUNDED = "refunded"


class CampaignType(str, enum.Enum):
    ABANDONED_CART_RECOVERY = "abandoned_cart_recovery"
    REACTIVATION = "reactivation"
    CROSS_SELL = "cross_sell"
    UPSELL = "upsell"
    BUNDLE = "bundle"
    GENERIC = "generic"


class CampaignStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class CampaignTargetStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    CONVERTED = "converted"
    EXPIRED = "expired"


class DiscountType(str, enum.Enum):
    PERCENTAGE = "percentage"
    FIXED_AMOUNT = "fixed_amount"
    FREE_SHIPPING = "free_shipping"


class OpportunityType(str, enum.Enum):
    ABANDONED_CART = "abandoned_cart"
    REACTIVATION = "reactivation"
    CROSS_SELL = "cross_sell"
    UPSELL = "upsell"
    BUNDLE = "bundle"
    DECLINING_PRODUCT = "declining_product"
    STRONG_PRODUCT = "strong_product"
    REVENUE_GROWTH = "revenue_growth"
    REVENUE_DECLINE = "revenue_decline"


class OpportunityPriority(str, enum.Enum):
    """
    Urgency/importance ranking for a detected opportunity -- distinct
    from RiskLevel (which describes the risk of the recommended action
    itself, not how urgently it deserves attention). See
    app/modules/opportunities/scoring.py for how this is computed.
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ActionStatus(str, enum.Enum):
    """
    The agent action state machine (see architecture Section 7).
    Shared by `opportunities.status` and `agent_actions.status` so an
    opportunity and its corresponding agent action always speak the
    same state language.
    """
    DISCOVERED = "discovered"
    ANALYZING = "analyzing"
    RECOMMENDED = "recommended"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    POLICY_VALIDATED = "policy_validated"
    EXECUTING = "executing"
    EXECUTED = "executed"
    MEASURING = "measuring"
    COMPLETED = "completed"
    REJECTED = "rejected"
    BLOCKED = "blocked"
    FAILED = "failed"
    RETRY_PENDING = "retry_pending"
    CANCELLED = "cancelled"


class ToolCallStatus(str, enum.Enum):
    SUCCESS = "success"
    ERROR = "error"


class ActorType(str, enum.Enum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class MessageRole(str, enum.Enum):
    """Conversation turn role for AgentMessage (Phase 6)."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class PolicyActionType(str, enum.Enum):
    """
    The catalog of growth actions the policy engine (Phase 7) and
    execution engine (Phase 8) know how to evaluate/execute. Distinct
    from CampaignType (which classifies a whole campaign) — an
    individual Action is one concrete, priced, policy-checked unit of
    work, usually (but not always) taken on behalf of one customer.
    """
    DISCOUNT_OFFER = "discount_offer"
    WIN_BACK_OUTREACH = "win_back_outreach"
    LOYALTY_REWARD = "loyalty_reward"
    UPSELL_OFFER = "upsell_offer"
    CROSS_SELL_OFFER = "cross_sell_offer"
    REACTIVATION_OFFER = "reactivation_offer"
    # Phase 12/13: recover a specific FAILED Payment via a Razorpay Test
    # Mode Payment Link. Unlike the other action types above (which have
    # no real fulfillment provider), this one CAN reach ExecutionMode.LIVE
    # -- see app/modules/execution/service.py.
    PAYMENT_RECOVERY = "payment_recovery"


class PolicyDecision(str, enum.Enum):
    """The three possible outcomes of a deterministic policy evaluation."""
    ALLOW = "allow"
    DENY = "deny"
    REQUIRES_REVIEW = "requires_review"


class ExecutionMode(str, enum.Enum):
    """
    SIMULATE never calls any external side-effecting integration (no
    Razorpay calls, no outbound email/SMS) — it exists so the full
    preview -> policy -> execute -> audit pipeline can be verified
    end-to-end without spending real money or contacting a real
    customer. LIVE is reserved for when Phase 9 (Razorpay integration)
    lands; the execution engine (Phase 8) accepts it today but there is
    currently no real payment/outreach provider wired up behind it.
    """
    SIMULATE = "simulate"
    LIVE = "live"


class ActionExecutionStatus(str, enum.Enum):
    """
    State machine for a policy-evaluated, potentially-executed Action
    (Phase 7/8). Distinct from ActionStatus (the Opportunity/AgentAction
    state machine) — this one specifically tracks a single execution
    attempt from preview through to a terminal outcome.
    """
    PREVIEWED = "previewed"
    DENIED = "denied"
    REQUIRES_REVIEW = "requires_review"
    APPROVED = "approved"
    EXECUTED = "executed"
    FAILED = "failed"
    CANCELLED = "cancelled"
