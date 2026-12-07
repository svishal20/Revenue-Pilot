-- Creates the separate test database used by @pytest.mark.db tests
-- (TEST_DATABASE_URL in .env.example) so it exists automatically when
-- running PostgreSQL via docker-compose.
CREATE DATABASE revenuepilot_test OWNER revenuepilot;
