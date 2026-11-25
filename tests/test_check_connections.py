from scripts.check_connections import (
    ConnectionSettings,
    check_database,
    check_jwt_secret,
    check_r2,
    check_redis,
    normalize_database_url,
)


def test_checks_reject_placeholders_without_network() -> None:
    empty = ConnectionSettings(
        _env_file=None,
        database_url="mysql+pymysql://user:password@localhost:4000/db",
        redis_url="",
        r2_account_id="your-r2-account-id",
        r2_access_key_id="your-r2-access-key-id",
        r2_secret_access_key="your-r2-secret-access-key",
        r2_bucket_name="smart-photo-curation",
        jwt_secret_key="change-me-in-production",
    )

    assert not check_database(empty).ok
    assert not check_r2(empty).ok
    assert not check_redis(empty).ok
    assert not check_jwt_secret(empty).ok


def test_checks_normalize_mysql_and_flag_mismatches() -> None:
    assert (
        normalize_database_url("mysql://u:p@host:4000/test")
        == "mysql+pymysql://u:p@host:4000/test"
    )

    cfg = ConnectionSettings(
        _env_file=None,
        database_url="postgresql://user:secret@host:5432/test",
        redis_url="https://example.upstash.io",
        jwt_secret_key="a-sufficiently-long-secret-key",
    )

    db_res = check_database(cfg)
    assert not db_res.ok
    assert "PostgreSQL" in db_res.detail

    redis_res = check_redis(cfg)
    assert not redis_res.ok
    assert "TCP/TLS" in redis_res.detail

    assert check_jwt_secret(cfg).ok
