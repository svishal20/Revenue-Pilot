"""
Pure unit tests for seed helpers — no database required. These are the
"can run without PostgreSQL" half of Phase 2's test requirement; the
"requires PostgreSQL" half lives in tests/db/ (marked with @pytest.mark.db).
"""
import random
from decimal import Decimal

from app.seed.utils import det_uuid, money


def test_det_uuid_is_deterministic_for_same_seed():
    rng1 = random.Random(42)
    rng2 = random.Random(42)
    assert det_uuid(rng1) == det_uuid(rng2)


def test_det_uuid_differs_across_seeds():
    rng1 = random.Random(1)
    rng2 = random.Random(2)
    assert det_uuid(rng1) != det_uuid(rng2)


def test_det_uuid_sequence_is_deterministic():
    """Multiple draws from the same seeded RNG must reproduce the same sequence."""
    seq1 = [det_uuid(random.Random(99)) for _ in range(1)]  # single draw, fresh seed each time == same value
    seq1_repeat = [det_uuid(random.Random(99)) for _ in range(1)]
    assert seq1 == seq1_repeat

    # A full multi-draw sequence from one continuing RNG must also match
    # an equivalent fresh RNG re-seeded the same way.
    rng_a = random.Random(99)
    sequence_a = [det_uuid(rng_a) for _ in range(5)]
    rng_b = random.Random(99)
    sequence_b = [det_uuid(rng_b) for _ in range(5)]
    assert sequence_a == sequence_b


def test_money_quantizes_to_two_decimals():
    assert money(10) == Decimal("10.00")
    assert money("10.005") == Decimal("10.01")  # ROUND_HALF_UP
    assert money(1234.5) == Decimal("1234.50")


def test_money_returns_decimal_type():
    result = money(99.99)
    assert isinstance(result, Decimal)
