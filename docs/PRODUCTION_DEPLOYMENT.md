# LEADFLOW AI — Production Deployment & Operations Guide

This guide covers zero/low-cost production deployment with full multi-tenant isolation, HTTPS cookies, encrypted credentials, and automated database backups.

## 1. Recommended Free / Low-Cost Architecture

- **Frontend (Next.js 16):** Deploy `frontend/` on **Vercel Hobby** (free tier).
  - Set `BACKEND_INTERNAL_URL=https://api.yourdomain.com` and `NEXT_PUBLIC_API_URL=https://api.yourdomain.com`.
  - All browser `/api/v1/*` calls proxy through Next.js on the same origin so HTTP-only cookies and CSRF tokens work seamlessly across browser sessions.
- **Backend + PostgreSQL 16 + n8n:** Deploy on an **Oracle Cloud Always Free ARM VM** (4 OCPUs, 24 GB RAM) or single-node Linux VPS using `docker-compose.yml` + `infra/caddy/Caddyfile`.

## 2. Mandatory Production Secrets

Generate independent cryptographic secrets (never reuse development values):
- `POSTGRES_PASSWORD`: 32+ random characters
- `N8N_ENCRYPTION_KEY`: 64 hex characters (preserve existing key when migrating existing n8n volumes!)
- `N8N_WEBHOOK_SECRET`: shared secret between Next.js `/api/inquiries` and n8n `Verify Webhook Auth`
- `INTERNAL_SERVICE_SECRET`: shared secret between n8n and FastAPI `X-Internal-Service-Secret`
- `CREDENTIAL_ENCRYPTION_KEY`: 32+ char key for `Fernet` encryption of workspace integration secrets
- `COOKIE_SECURE=true` and `COOKIE_SAMESITE=lax` over HTTPS

## 3. Reverse Proxy & TLS (Caddy)

Use `infra/caddy/Caddyfile` to terminate automatic Let's Encrypt TLS certificates and inject `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy`.

## 4. Backup & Restore Verification

Create a timestamped dump without locking:
```powershell
powershell -ExecutionPolicy Bypass -File .\infra\scripts\backup-postgres.ps1 -DbUser <DB_USER>
```

Test non-destructive restore against an isolated scratch database (`leadflow_backup_verify`):
```powershell
powershell -ExecutionPolicy Bypass -File .\infra\scripts\restore-postgres.ps1 -BackupFile .\infra\backups\leadflow-<ts>.sql -TargetDatabase leadflow_backup_verify -DbUser <DB_USER>
```

## 5. Pre-Launch Security Checklist

- [ ] `COOKIE_SECURE=true` in production `.env`
- [ ] `N8N_BASIC_AUTH_ACTIVE=true` (or restrict `:5678` behind Tailscale / SSH tunnel / Caddy IP allowlist)
- [ ] `CORS_ORIGINS` restricted strictly to production domain(s)
- [ ] Mailpit replaced with production SMTP credentials (Resend / Postmark / SES) in `.env` or per-agency `integrations`
- [ ] `alembic upgrade head` + `alembic check` clean before traffic cutover
