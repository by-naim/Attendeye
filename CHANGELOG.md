# Changelog

## Unreleased — December 2026 review

### Security
- Real client IP behind nginx (`FORWARDED_ALLOW_IPS`), and nginx no longer forwards client-sent `X-Forwarded-For`.
- Per-account limit of 20 failed logins per 15 minutes.
- Corrupted password hashes answer 401 instead of 422.
- CSV cells starting with tab or CR are escaped.

### Fixed
- Comma-separated settings ignore spaces and empty items.
- Numeric settings name the variable when invalid; flags accept `1`, `yes`, `on`.
- Startup rejects `MAX_UPLOAD_MB > MAX_REQUEST_MB`, a percentage `MINIFAS_THRESHOLD` and zero face sizes.
- Emails need a domain; empty uploads get a clear 422.
- Reports sorted by student name; session report uses one query.

### Added
- `{code, message}` for 403 and 429 errors; `retryHint()` in the frontend.
- `HEAD /` and `HEAD /health`.
- Vendor chunks in the frontend build; `backend/requirements-dev.txt`; CI manual runs and cancellation.
- Tests: `test_review_hardening.py`, `review.test.js`.
