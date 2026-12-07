"""
Importing every model module here ensures Base.metadata is fully
populated in one place — Alembic's env.py imports this module (via
app.db.base) so `alembic revision --autogenerate` sees every table.
"""
from app.models.action import Action  # noqa: F401
from app.models.agent import AgentAction, AgentMessage, AgentSession, AgentToolCall  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.campaign import Campaign, CampaignTarget, Offer  # noqa: F401
from app.models.customer import Customer  # noqa: F401
from app.models.merchant import Merchant, User  # noqa: F401
from app.models.opportunity import Opportunity  # noqa: F401
from app.models.order import Order, OrderItem  # noqa: F401
from app.models.payment import Payment  # noqa: F401
from app.models.payment_event import PaymentEvent  # noqa: F401
from app.models.policy import Policy  # noqa: F401
from app.models.product import Product, ProductRelation  # noqa: F401
