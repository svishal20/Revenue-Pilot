/**
 * TypeScript mirrors of the backend's Pydantic response schemas
 * (backend/app/schemas/*.py). Kept in one file so every page can share
 * one source of truth for API shapes rather than re-declaring them.
 *
 * Monetary/decimal fields are typed as `string` (never `number`) --
 * the backend serializes NUMERIC/Decimal values as JSON strings to
 * avoid floating-point precision loss; components must parse them
 * explicitly (see src/lib/format.ts) rather than relying on implicit
 * numeric coercion.
 */

export interface PageMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface Page<T> {
  items: T[];
  meta: PageMeta;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id: string;
  };
}

// ---------------------------------------------------------------------------
// Enums (mirrors app/models/enums.py)
// ---------------------------------------------------------------------------

export type CustomerSegment = "new" | "active" | "at_risk" | "churned" | "vip";
export type MarginBand = "low" | "medium" | "high";
export type OrderStatus = "cart_abandoned" | "pending" | "paid" | "failed" | "refunded";
export type PaymentStatus = "created" | "authorized" | "captured" | "failed" | "refunded";
export type CampaignType = "abandoned_cart_recovery" | "reactivation" | "cross_sell" | "upsell" | "bundle" | "generic";
export type CampaignStatus = "draft" | "active" | "completed" | "cancelled";
export type CampaignTargetStatus = "pending" | "sent" | "converted" | "expired";
export type DiscountType = "percentage" | "fixed_amount" | "free_shipping";
export type OpportunityType =
  | "abandoned_cart"
  | "reactivation"
  | "cross_sell"
  | "upsell"
  | "bundle"
  | "declining_product"
  | "strong_product"
  | "revenue_growth"
  | "revenue_decline";
export type OpportunityPriority = "low" | "medium" | "high" | "critical";
export type RiskLevel = "low" | "medium" | "high";
export type ActionStatus =
  | "discovered"
  | "analyzing"
  | "recommended"
  | "awaiting_approval"
  | "approved"
  | "policy_validated"
  | "executing"
  | "executed"
  | "measuring"
  | "completed"
  | "rejected"
  | "blocked"
  | "failed"
  | "retry_pending"
  | "cancelled";
export type ActorType = "user" | "agent" | "system";
export type MessageRole = "user" | "assistant" | "system" | "tool";

export type PolicyActionType =
  | "discount_offer"
  | "win_back_outreach"
  | "loyalty_reward"
  | "upsell_offer"
  | "cross_sell_offer"
  | "reactivation_offer"
  | "payment_recovery";
export type PolicyDecision = "allow" | "deny" | "requires_review";
export type ExecutionMode = "simulate" | "live";
export type ActionExecutionStatus =
  | "previewed"
  | "denied"
  | "requires_review"
  | "approved"
  | "executed"
  | "failed"
  | "cancelled";

// ---------------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------------

export interface TopProductOut {
  product_id: string;
  name: string;
  quantity_sold: number;
  revenue: string;
}

export interface PaymentStatusBreakdownOut {
  status: string;
  count: number;
}

export interface DashboardSummaryOut {
  total_revenue: string;
  total_orders: number;
  completed_orders: number;
  abandoned_orders: number;
  total_customers: number;
  average_order_value: string;
  abandoned_cart_value: string;
  conversion_rate: string;
  payment_status_breakdown: PaymentStatusBreakdownOut[];
  top_products: TopProductOut[];
  recent_orders: OrderOut[];
}

/**
 * Phase 14 AI Revenue Recovery dashboard metrics -- every figure is
 * computed live from real Payment/Action rows (see
 * backend/app/modules/dashboard/recovery.py for the exact formulas).
 * `recovered_revenue` counts ONLY payments with a real EXECUTED
 * payment_recovery Action that are currently authorized/captured (a
 * confirmed Razorpay webhook) -- never an AI estimate, a preview, or a
 * SIMULATE-mode action.
 */
export interface RevenueRecoveryMetricsOut {
  failed_payment_value: string;
  recovered_revenue: string;
  potential_revenue: string;
  recovery_rate: string | null;
  recoverable_payments: number;
  recovery_actions_total: number;
  recovery_actions_successful: number;
  recovery_actions_failed: number;
  recovery_action_success_rate: string | null;
}

// ---------------------------------------------------------------------------
// Analytics
// ---------------------------------------------------------------------------

export interface PeriodOut {
  label: string;
  start: string;
  end: string;
  days: number;
}

export interface PaymentStatusAmountOut {
  status: string;
  count: number;
  amount: string;
}

export interface RevenueSummaryOut {
  total_revenue: string;
  order_count: number;
  average_order_value: string;
  previous_period_revenue: string;
  growth_rate_percent: string | null;
  payment_status_breakdown: PaymentStatusAmountOut[];
}

export interface RevenuePointOut {
  date: string;
  revenue: string;
  order_count: number;
}

export interface RevenueAnalyticsOut {
  period: PeriodOut;
  summary: RevenueSummaryOut;
  series: RevenuePointOut[];
}

export interface CustomerSummaryOut {
  total_customers: number;
  new_customers: number;
  repeat_customers: number;
  active_customers: number;
  inactive_customers: number;
  purchase_frequency: string;
  average_lifetime_value: string;
  high_value_customer_count: number;
  at_risk_candidate_count: number;
}

export interface CustomerAnalyticsOut {
  period: PeriodOut;
  summary: CustomerSummaryOut;
}

export interface ProductMetricOut {
  product_id: string;
  name: string;
  category: string;
  units_sold: number;
  revenue: string;
}

export interface ProductContributionOut extends ProductMetricOut {
  contribution_percent: string;
}

export interface CrossSellPairOut {
  product_id: string;
  product_name: string;
  related_product_id: string;
  related_product_name: string;
  relation_type: string;
  strength_score: string;
}

export interface ProductRevenueTrendPointOut {
  date: string;
  revenue: string;
}

export interface ProductAnalyticsOut {
  period: PeriodOut;
  top_by_revenue: ProductMetricOut[];
  top_by_units: ProductMetricOut[];
  lowest_performing: ProductMetricOut[];
  contribution: ProductContributionOut[];
  average_selling_price: string;
  cross_sell_pairs: CrossSellPairOut[];
  revenue_trend: Record<string, ProductRevenueTrendPointOut[]>;
}

export interface AgeBucketOut {
  bucket: string;
  count: number;
  total_value: string;
}

export interface AbandonedCartSummaryOut {
  count: number;
  total_value: string;
  high_value_count: number;
  high_value_total: string;
  recovery_opportunity_value: string;
  age_buckets: AgeBucketOut[];
}

export interface OverviewOut {
  period: PeriodOut;
  revenue: RevenueSummaryOut;
  customers: CustomerSummaryOut;
  abandoned_carts: AbandonedCartSummaryOut;
}

export interface GrowthSignalOut {
  type: string;
  title: string;
  description: string;
  priority: string;
  confidence: string;
  supporting_metric: Record<string, unknown>;
  estimated_revenue_impact: string;
  customer_ids: string[];
  product_ids: string[];
  evidence: Record<string, unknown>;
  generated_at: string;
}

export interface OpportunitiesAnalyticsOut {
  period: PeriodOut;
  signals: GrowthSignalOut[];
}

export interface TrendPointOut {
  date: string;
  value: string | number;
}

export interface TrendsOut {
  period: PeriodOut;
  granularity: string;
  revenue: TrendPointOut[];
  orders: TrendPointOut[];
  new_customers: TrendPointOut[];
}

export type Period = "7d" | "30d" | "90d" | "custom";

// ---------------------------------------------------------------------------
// Customers / Products / Orders / Payments
// ---------------------------------------------------------------------------

export interface CustomerOut {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  segment: CustomerSegment;
  lifetime_value: string;
  first_order_at: string | null;
  last_order_at: string | null;
  created_at: string;
}

export type CustomerDetailOut = CustomerOut;

export interface ProductOut {
  id: string;
  name: string;
  category: string;
  price: string;
  inventory: number;
  margin_band: MarginBand;
  is_active: boolean;
  created_at: string;
}

export interface ProductPerformanceOut {
  product_id: string;
  total_quantity_sold: number;
  total_revenue: string;
  order_count: number;
  orders_last_30_days: number;
  orders_prior_30_days: number;
}

export interface RelatedProductOut {
  product: ProductOut;
  relation_type: "cross_sell" | "upsell" | "bundle";
  strength_score: string;
}

export interface OrderItemOut {
  id: string;
  product_id: string;
  product_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
}

export interface OrderOut {
  id: string;
  customer_id: string;
  status: OrderStatus;
  subtotal: string;
  discount_amount: string;
  shipping_amount: string;
  tax_amount: string;
  total: string;
  currency: string;
  completed_at: string | null;
  created_at: string;
}

export interface OrderDetailOut extends OrderOut {
  items: OrderItemOut[];
  payment_status: string | null;
}

export interface PaymentOut {
  id: string;
  order_id: string;
  status: PaymentStatus;
  amount: string;
  razorpay_order_id: string | null;
  razorpay_payment_id: string | null;
  razorpay_payment_link_id: string | null;
  created_at: string;
}

/**
 * Phase 14: the same deterministic FAILED-payment ranking the AI
 * agent's `get_recovery_opportunities` tool reads
 * (app/modules/payments/recovery.py), exposed over plain REST so the
 * Payments/Dashboard pages work identically with or without
 * AI_API_KEY configured. `recovery_score` is a ranking heuristic
 * (value + recency), never a probability or guarantee of recovery.
 */
export interface RecoveryOpportunityOut {
  payment_id: string;
  order_id: string;
  customer_id: string | null;
  customer_name: string | null;
  customer_segment: string | null;
  customer_lifetime_value: string | null;
  amount: string;
  failed_at: string;
  recovery_score: string;
}

// ---------------------------------------------------------------------------
// Campaigns / Offers
// ---------------------------------------------------------------------------

export interface CampaignOut {
  id: string;
  opportunity_id: string | null;
  name: string;
  type: CampaignType;
  budget: string;
  discount_percent: string | null;
  status: CampaignStatus;
  created_at: string;
}

export interface CampaignTargetOut {
  id: string;
  customer_id: string;
  status: CampaignTargetStatus;
  converted_order_id: string | null;
  created_at: string;
}

export interface OfferOut {
  id: string;
  campaign_id: string | null;
  code: string;
  discount_type: DiscountType;
  discount_value: string;
  max_uses: number | null;
  times_used: number;
  expires_at: string | null;
  created_at: string;
}

// ---------------------------------------------------------------------------
// Opportunities
// ---------------------------------------------------------------------------

export interface OpportunityOut {
  id: string;
  type: OpportunityType;
  title: string;
  affected_customer_ids: string[];
  affected_product_ids: string[];
  estimated_revenue: string;
  estimated_cost: string;
  estimated_roi: string | null;
  confidence: string;
  reasoning: string;
  recommended_action: Record<string, unknown>;
  risk_level: RiskLevel;
  status: ActionStatus;
  priority: OpportunityPriority;
  priority_score: string;
  supporting_metrics: Record<string, unknown>;
  evidence: Record<string, unknown>;
  created_at: string;
}

export interface OpportunitySummaryOut {
  total_opportunities: number;
  by_priority: Record<string, number>;
  by_type: Record<string, number>;
  by_status: Record<string, number>;
  total_estimated_revenue_impact: string;
  top_opportunities: OpportunityOut[];
}

// ---------------------------------------------------------------------------
// Policies (Phase 7)
// ---------------------------------------------------------------------------

export interface PolicyOut {
  id: string;
  max_discount_percent: string;
  max_campaign_budget: string;
  max_transaction_amount: string;
  approval_required: boolean;
  allowed_actions: string[];
  blocked_actions: string[];
  max_discount_amount: string;
  min_margin_percent: string;
  daily_budget: string;
  monthly_budget: string;
  allowed_segments: string[];
  cooldown_hours: number;
  max_outreach_attempts: number;
  updated_at: string;
}

export interface PolicySimulateRequest {
  action_type: PolicyActionType;
  customer_id?: string | null;
  product_id?: string | null;
  customer_segment?: CustomerSegment | null;
  discount_percent?: string;
  discount_amount?: string;
  estimated_cost?: string;
  margin_percent?: string | null;
}

export interface PolicySimulateResponse {
  decision: PolicyDecision;
  reasons: string[];
  policy_snapshot: Record<string, unknown>;
  evaluated_at: string;
}

// ---------------------------------------------------------------------------
// Execution (Phase 8)
// ---------------------------------------------------------------------------

export interface ExecutionPreviewRequest {
  action_type: PolicyActionType;
  customer_id?: string | null;
  product_id?: string | null;
  opportunity_id?: string | null;
  /**
   * Required (and ONLY valid) for action_type="payment_recovery": the
   * specific FAILED Payment this action targets. LIVE mode execution
   * creates a real Razorpay Test Mode Payment Link for this exact
   * payment.
   */
  payment_id?: string | null;
  customer_segment?: CustomerSegment | null;
  discount_percent?: string;
  discount_amount?: string;
  estimated_cost?: string;
  margin_percent?: string | null;
  mode?: ExecutionMode;
  idempotency_key?: string | null;
}

export interface ExecutionExecuteRequest {
  action_id: string;
  approved_by?: string | null;
}

export interface ActionOut {
  id: string;
  merchant_id: string;
  customer_id: string | null;
  product_id: string | null;
  opportunity_id: string | null;
  /** Set only for action_type="payment_recovery": the FAILED Payment this action targets. */
  payment_id: string | null;
  policy_id: string | null;
  action_type: PolicyActionType;
  mode: ExecutionMode;
  status: ActionExecutionStatus;
  discount_percent: string;
  discount_amount: string;
  estimated_cost: string;
  margin_percent: string | null;
  decision: PolicyDecision;
  decision_reasons: string[];
  policy_snapshot: Record<string, unknown>;
  idempotency_key: string | null;
  approved_by: string | null;
  approved_at: string | null;
  executed_at: string | null;
  failure_reason: string | null;
  /** Razorpay's own Payment Link id (e.g. "plink_..."), safe to display. */
  provider_reference_id: string | null;
  /** The Razorpay Test Mode Payment Link URL to share with the customer. */
  provider_payment_link_url: string | null;
  /** Razorpay's own Payment Link status (e.g. "created", "paid", "expired"). */
  provider_status: string | null;
  created_at: string;
  updated_at: string;
}

// ---------------------------------------------------------------------------
// Audit
// ---------------------------------------------------------------------------

export interface AuditLogOut {
  id: string;
  actor_type: ActorType;
  actor_id: string | null;
  event_type: string;
  entity_type: string;
  entity_id: string | null;
  request_id: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

// ---------------------------------------------------------------------------
// Agent
// ---------------------------------------------------------------------------

export interface ToolCallSummaryOut {
  tool_name: string;
  arguments: Record<string, unknown>;
  status: string;
  latency_ms: number;
}

export interface ChatResponseOut {
  session_id: string;
  message: string;
  tool_calls: ToolCallSummaryOut[];
  llm_available: boolean;
  iterations_used: number;
}

export interface AgentMessageOut {
  id: string;
  role: MessageRole;
  content: string;
  created_at: string;
}

export interface AgentSessionOut {
  id: string;
  user_id: string;
  started_at: string;
  ended_at: string | null;
}
