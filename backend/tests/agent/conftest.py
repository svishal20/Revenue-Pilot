"""Raw-session fixtures for testing the agent service/tool layer directly (not via HTTP)."""
import uuid

import pytest
from sqlalchemy.orm import sessionmaker

DEMO_MERCHANT_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
DEMO_USER_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")


@pytest.fixture()
def db_session(seeded_test_db):
    Session = sessionmaker(bind=seeded_test_db, autoflush=False, autocommit=False, future=True)
    session = Session()
    try:
        yield session
    finally:
        session.close()
