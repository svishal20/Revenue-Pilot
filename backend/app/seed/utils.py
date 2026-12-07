"""
Small helpers shared by the seed script: deterministic UUID generation
from a seeded RNG (so re-running the seed with the same seed produces
byte-identical row content, not just matching row counts), and money
quantization so every monetary value is a proper 2-decimal Decimal.
"""
import uuid
from decimal import ROUND_HALF_UP, Decimal


def det_uuid(rng) -> uuid.UUID:
    """A UUID derived from a seeded random.Random instance — deterministic
    across runs given the same seed, unlike uuid.uuid4()."""
    return uuid.UUID(int=rng.getrandbits(128))


def money(value) -> Decimal:
    """Quantize any numeric value to a 2-decimal-place Decimal (INR paise)."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
