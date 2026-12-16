"""Tests for the December review fixes (config, auth, proxy and API details)."""
import pytest

from app import config


def test_csv_settings_ignore_spaces_and_empty_items(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", " http://a.test , http://b.test,, ")
    assert config.csv_list("CORS_ORIGINS", "") == ["http://a.test", "http://b.test"]


def test_numeric_setting_errors_name_the_variable(monkeypatch):
    monkeypatch.setenv("TILE_SIZE", "big")
    with pytest.raises(RuntimeError, match="TILE_SIZE must be a int"):
        config.number("TILE_SIZE", "1000")
    monkeypatch.setenv("MIN_BLUR", "4.5")
    assert config.number("MIN_BLUR", "45", float) == 4.5


@pytest.mark.parametrize("raw,expected", [("true", True), ("TRUE", True), (" 1 ", True), ("yes", True),
                                          ("on", True), ("false", False), ("0", False), ("", False)])
def test_flags_accept_common_true_values(monkeypatch, raw, expected):
    monkeypatch.setenv("SOME_FLAG", raw)
    assert config.flag("SOME_FLAG") is expected


def test_corrupted_password_hash_is_a_failed_login(client, accounts, db):
    from app.security import verify_password
    assert verify_password("Testing12345!", "not-a-bcrypt-hash") is False
    accounts["student"].password_hash = "plain-text-from-an-old-import"
    db.commit()
    r = client.post("/auth/login", json={"email": "student@example.invalid", "password": "Testing12345!"})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_failed_logins_are_limited_per_account(client, accounts):
    from app.routers import auth
    for i in range(auth.ACCOUNT_LIMIT):
        with auth._lock:
            auth._attempts.clear()  # pretend each guess comes from a new IP
        r = client.post("/auth/login", json={"email": "student@example.invalid", "password": f"wrong-{i}"})
        assert r.status_code == 401
    with auth._lock:
        auth._attempts.clear()
    blocked = client.post("/auth/login", json={"email": "student@example.invalid", "password": "Testing12345!"})
    assert blocked.status_code == 429
    other = client.post("/auth/login", json={"email": "other@example.invalid", "password": "Testing12345!"})
    assert other.status_code == 200


def _auth(user):
    from app.security import token
    return {"Authorization": "Bearer " + token({"sub": str(user.id)}, "access", 300)}


def test_forbidden_answers_carry_a_code(client, accounts):
    r = client.get("/users", headers=_auth(accounts["student"]))
    assert r.status_code == 403
    assert r.json()["detail"] == {"code": "ROLE_NOT_PERMITTED", "message": "Role not permitted"}
    assert "X-Error-Code" not in r.headers  # header stays reserved for auth failures


def test_health_answers_head(client):
    assert client.head("/health").status_code == 200
    assert client.head("/").status_code == 200
    assert client.get("/health").json()["status"] == "ok"


@pytest.mark.parametrize("cell", ["=1+1", " +SUM(A1)", "-2", "@cmd", "\tcalc", "\r=evil"])
def test_csv_cells_that_start_a_formula_are_escaped(cell):
    from app.services.reports import safe_cell
    assert safe_cell(cell) == "'" + cell


def test_csv_plain_values_are_untouched():
    from app.services.reports import safe_cell
    assert safe_cell("Rahim") == "Rahim" and safe_cell(42) == 42 and safe_cell("") == ""


def _teacher_headers(accounts):
    return _auth(accounts["teacher"])


def test_course_report_is_sorted_by_student_name(client, accounts, db):
    accounts["student"].name, accounts["other"].name = "Zara", "Abir"
    db.commit()
    r = client.get(f"/reports/course/{accounts['section'].id}?format=csv", headers=_teacher_headers(accounts))
    lines = r.content.decode("utf-8-sig").splitlines()
    assert [line.split(",")[0] for line in lines[1:]] == ["Abir", "Zara"]


@pytest.mark.parametrize("email", ["x@", "@x.com", "no-at-sign", "a@b", "a b@x.com", "a@.com."])
def test_invalid_emails_are_rejected(email):
    from app.schemas import valid_email
    with pytest.raises(ValueError):
        valid_email(email)


def test_valid_email_is_lowercased():
    from app.schemas import valid_email
    assert valid_email("Feroz@PUB.edu.bd") == "feroz@pub.edu.bd"


def test_empty_upload_is_rejected_clearly():
    import io
    from fastapi import HTTPException, UploadFile
    from starlette.datastructures import Headers
    from app.services.uploads import read_image
    empty = UploadFile(io.BytesIO(b""), headers=Headers({"content-type": "image/png"}))
    with pytest.raises(HTTPException) as info:
        read_image(empty)
    assert info.value.status_code == 422 and "empty" in info.value.detail


def test_security_headers_on_every_response(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["Referrer-Policy"] == "no-referrer"


def test_unknown_host_header_is_rejected(client):
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400


def test_request_body_over_limit_gets_413(client, monkeypatch):
    from app.main import settings as live
    monkeypatch.setattr(type(live), "max_request", 1024, raising=False)
    object.__setattr__(live, "max_request", 1024)
    try:
        r = client.post("/auth/login", content=b"x" * 2048, headers={"Content-Type": "application/json"})
        assert r.status_code == 413
    finally:
        object.__setattr__(live, "max_request", 66 * 1024 * 1024)


def test_registration_rate_limit(client):
    body = {"name": "N", "department": "CSE", "password": "Testing12345!"}
    codes = [client.post("/auth/register/student",
                         json={**body, "student_code": f"S{i}", "email": f"s{i}@pub.test"}).status_code
             for i in range(11)]
    assert codes[-1] == 429 and 429 not in codes[:10]


def test_login_email_is_case_insensitive(client, accounts):
    r = client.post("/auth/login", json={"email": "  Student@Example.INVALID ", "password": "Testing12345!"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "student"


def test_biometric_encryption_rejects_bad_vectors():
    import numpy as np
    from cryptography.fernet import Fernet, InvalidToken
    from app.security import decrypt_vector, encrypt_vector
    good = np.ones(512, dtype=np.float32)
    assert np.array_equal(decrypt_vector(encrypt_vector(good)), good)
    with pytest.raises(ValueError):
        encrypt_vector(np.ones(128))
    bad = good.copy(); bad[0] = np.nan
    with pytest.raises(ValueError):
        encrypt_vector(bad)
    other_key = Fernet(Fernet.generate_key()).encrypt(good.tobytes())
    with pytest.raises(InvalidToken):
        decrypt_vector(other_key)


def test_recognition_settings_must_be_ordered():
    from pydantic import ValidationError
    from app.schemas import SettingsIn
    SettingsIn(t_low=.3, t_high=.5)
    with pytest.raises(ValidationError):
        SettingsIn(t_low=.6, t_high=.5)


def test_session_times_need_an_offset_and_a_sane_length():
    from pydantic import ValidationError
    from app.schemas import SessionIn
    ok = SessionIn(section_id=1, starts_at="2026-12-16T09:00:00+06:00", ends_at="2026-12-16T10:00:00+06:00")
    assert ok.starts_at.hour == 3  # stored as naive UTC
    for start, end in (("2026-12-16T09:00:00", "2026-12-16T10:00:00"),
                       ("2026-12-16T09:00:00+06:00", "2026-12-16T08:00:00+06:00"),
                       ("2026-12-16T09:00:00+06:00", "2026-12-16T22:00:00+06:00")):
        with pytest.raises(ValidationError):
            SessionIn(section_id=1, starts_at=start, ends_at=end)


def test_csv_report_escapes_formula_names_end_to_end(client, accounts, db):
    accounts["student"].name = "=HYPERLINK(\"http://x\")"
    db.commit()
    r = client.get(f"/reports/course/{accounts['section'].id}?format=csv", headers=_teacher_headers(accounts))
    assert "'=HYPERLINK" in r.content.decode("utf-8-sig")


def _config(**changes):
    import dataclasses
    from cryptography.fernet import Fernet
    base = config.Config(jwt_secret="j" * 40, fernet_key=Fernet.generate_key().decode())
    return dataclasses.replace(base, **changes)


def test_upload_limit_cannot_exceed_request_limit():
    _config().validate()
    with pytest.raises(RuntimeError, match="MAX_UPLOAD_MB"):
        _config(max_upload=100 * 1024 * 1024, max_request=10 * 1024 * 1024).validate()


def test_liveness_and_face_size_settings_are_checked():
    with pytest.raises(RuntimeError, match="MINIFAS_THRESHOLD"):
        _config(minifas_threshold=80).validate()
    with pytest.raises(RuntimeError, match="MIN_FACE_SIZE"):
        _config(min_face_size=0).validate()


def test_config_rejects_shared_or_short_secrets():
    with pytest.raises(RuntimeError):
        _config(jwt_secret="short").validate()
    with pytest.raises(RuntimeError):
        cfg = _config()
        _config(jwt_secret=cfg.fernet_key + "x" * 0, fernet_key=cfg.fernet_key).validate()
    with pytest.raises(RuntimeError):
        _config(allowed_hosts=["*"]).validate()
    with pytest.raises(RuntimeError):
        _config(cors_origins=["*"]).validate()


def test_rate_limit_answers_carry_a_code(client, accounts):
    for i in range(10):
        client.post("/auth/login", json={"email": "student@example.invalid", "password": f"bad-{i}"})
    r = client.post("/auth/login", json={"email": "student@example.invalid", "password": "bad"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "RATE_LIMITED"
    assert r.headers["Retry-After"] == "60"


def test_successful_logins_do_not_count_toward_the_account_limit(client, accounts):
    from app.routers import auth
    for _ in range(auth.ACCOUNT_LIMIT + 2):
        with auth._lock:
            auth._attempts.clear()
        assert client.post("/auth/login", json={"email": "student@example.invalid",
                                                "password": "Testing12345!"}).status_code == 200


def test_account_limit_also_counts_unknown_emails(client):
    from app.routers import auth
    for i in range(auth.ACCOUNT_LIMIT):
        with auth._lock:
            auth._attempts.clear()
        client.post("/auth/login", json={"email": "ghost@pub.test", "password": f"guess-{i}"})
    with auth._lock:
        auth._attempts.clear()
    r = client.post("/auth/login", json={"email": "ghost@pub.test", "password": "guess"})
    assert r.status_code == 429  # same answer as a real account: no account enumeration
