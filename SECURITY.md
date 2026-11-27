# Security

## Reporting
Please open a private security advisory on GitHub rather than a public issue.

## Controls implemented
| Area | Control | Where / test |
| --- | --- | --- |
| Authentication | Production mode requires `X-API-Key`; two roles (operator, reviewer); constant-time comparison; fails closed (503) if keys are not configured | `security.py`, `test_security.py` |
| Authorisation | Only the reviewer key may approve/reject drafts; demo helper endpoints return 404 in production | `test_only_reviewer_can_approve`, `test_demo_endpoints_hidden_in_production` |
| Demo exposure | Dev servers and Compose ports bind to 127.0.0.1 | `vite.config.ts`, `docker-compose.yml` |
| Webhook | `X-Webhook-Secret` required in production | `test_webhook_secret_required_in_production` |
| Unsubscribe | HMAC-SHA256 token per lead; GET is side-effect free; production refuses the demo key or keys < 16 chars | `test_signed_unsubscribe_link`, `test_production_rejects_demo_unsubscribe_secret` |
| Input validation | Pydantic schemas with `extra="forbid"`, length limits, 2 MB body limit, 5,000-row import limit, control-character stripping | `test_validation.py`, `test_body_size_limit` |
| Injection | SQLAlchemy parameterised queries; React escapes output; untrusted text never used as instructions | `test_sql_like_input_is_stored_as_data`, `test_injection_text_is_not_copied_into_template_draft` |
| Model output | JSON schema validation, no links / addresses / braces, fallback on failure; no lead email sent to the model | `test_bad_llm_output_falls_back_to_template` |
| Abuse | Per-IP sliding-window rate limit (default 240/min) | `test_rate_limit` |
| Headers | CSP `default-src 'none'` on API, nosniff, frame DENY, no-referrer, no-store; nginx CSP for the UI | `test_security_headers`, `frontend/nginx.conf` |
| Logging | JSON logs with request id, path (no query string), status, duration; emails and bearer tokens redacted; no bodies logged | `logging_setup.py`, `test_logs_redact_emails_and_tokens` |
| External writes | Only after human approval, via idempotent outbox, with timeouts and bounded retries; mock adapter by default | `test_nothing_reaches_crm_before_approval` |
| Secrets | Only from environment / git-ignored `.env`; `SecretStr`; gitleaks over full history in CI | `.github/workflows/ci.yml` |
| Least privilege | Container runs as non-root uid 10001; DB role owns only its own databases | `backend/Dockerfile` |

## Not implemented / out of scope
Per-user accounts and SSO, CSRF tokens (API is key-based, no cookies), distributed rate limiting, encryption at rest
beyond what PostgreSQL provides, data-retention jobs, DPIA / legal review of consent rules.
