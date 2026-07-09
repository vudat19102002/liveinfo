# Scale Architecture Rollout Checklist

Checklist nay dung de rollout an toan 5 phase hardening da trien khai cho LiveInfo:
- Phase 1: DB query pushdown + PgBouncer-ready DB access
- Phase 2: checkpoint/resume cho AI pipeline
- Phase 3: global Redis rate limiter + Celery autoretry
- Phase 4: dispatcher/staggered automation
- Phase 5: Telegram aggregated alerts

## 1. Truoc khi rollout

- Backup project va DB runtime
- Xac nhan container dang chay on dinh:
  - `docker compose ps`
- Xac nhan migration hien tai:
  - `docker exec liveinfo-app alembic current`

## 2. Bien moi can cau hinh

### Database / PgBouncer

- `DATABASE_URL`
- `DATABASE_URL_DIRECT`
- `DATABASE_URL_PGBOUNCER`
- `DATABASE_USE_PGBOUNCER`
- `DATABASE_POOL_PRE_PING`

Khuyen nghi:
- `DATABASE_URL_DIRECT` tro thang vao Postgres
- `DATABASE_URL_PGBOUNCER` tro vao service `pgbouncer`
- `DATABASE_USE_PGBOUNCER=true`
- `DATABASE_POOL_PRE_PING=true`

### AI rate limiting

- `AI_RATE_LIMIT_ENABLED`
- `AI_RATE_LIMIT_REDIS_URL`
- `AI_RATE_LIMIT_NAMESPACE`
- `AI_RATE_LIMIT_REQUESTS_PER_MINUTE`
- `AI_RATE_LIMIT_TOKENS_PER_MINUTE`

Khuyen nghi rollout dau:
- `AI_RATE_LIMIT_ENABLED=true`
- `AI_RATE_LIMIT_REDIS_URL=redis://redis:6379/0`
- `AI_RATE_LIMIT_NAMESPACE=liveinfo:claude`
- `AI_RATE_LIMIT_REQUESTS_PER_MINUTE=60`
- `AI_RATE_LIMIT_TOKENS_PER_MINUTE=120000`

Neu muon an toan hon o giai doan dau:
- giam RPM va TPM xuong muc thap hon roi tang dan theo quan sat thuc te

### Automation staggering

- `AUTOMATION_STAGGER_BASE_SECONDS`

Khuyen nghi:
- `AUTOMATION_STAGGER_BASE_SECONDS=1.0`

Neu so field tang nhanh:
- co the nang len `1.5` hoac `2.0`

### Telegram production mode

- `TELEGRAM_AGGREGATED_ALERTS_ONLY`
- `TELEGRAM_ALERT_INTERVAL_MINUTES`

Khuyen nghi production:
- `TELEGRAM_AGGREGATED_ALERTS_ONLY=true`
- `TELEGRAM_ALERT_INTERVAL_MINUTES=30`

## 3. Thu tu rollout khuyen nghi

### Buoc 1 - Cap nhat env

- Dien cac bien moi vao `.env`
- Neu chua san sang bat limiter/Telegram production mode ngay:
  - van nen dien gia tri truoc
  - co the de `AI_RATE_LIMIT_ENABLED=false`
  - co the de `TELEGRAM_AGGREGATED_ALERTS_ONLY=false`

### Buoc 2 - Rebuild va recreate

- `docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot pgbouncer`

### Buoc 3 - Apply migration

- `docker exec liveinfo-app alembic upgrade head`

### Buoc 4 - Verify service health

- `docker compose ps`
- `docker logs --since=3m liveinfo-app | tail -n 120`
- `docker logs --since=3m liveinfo-celery-worker | tail -n 120`
- `docker logs --since=3m liveinfo-pgbouncer | tail -n 120`

## 4. Runtime checks bat buoc sau rollout

### API

- `curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool`
- `curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool`

### Worker

Can thay worker register du task:
- `automation.collect_and_process_active_packages`
- `processors.process_package`
- `publishers.publish_approved`

### PgBouncer

Can thay:
- container `liveinfo-pgbouncer` healthy
- log khong con loi `wrong password type`

## 5. Cach bat tinh nang moi theo tung dot

### Dot 1 - Bat PgBouncer

- `DATABASE_USE_PGBOUNCER=true`
- verify API va worker doc/ghi DB binh thuong

### Dot 2 - Bat limiter

- `AI_RATE_LIMIT_ENABLED=true`
- theo doi:
  - `liveinfo-celery-worker`
  - `ops/costs/summary`
- neu thay retry nhieu hoac queue tre:
  - tang RPM/TPM
  - hoac giam `AUTOMATION_STAGGER_BASE_SECONDS`

### Dot 3 - Bat Telegram production mode

- `TELEGRAM_AGGREGATED_ALERTS_ONLY=true`
- verify:
  - `/pending` tren bot tra summary tong hop
  - thao tac chi tiet duoc day ve dashboard

## 6. Dau hieu rollout thanh cong

- `pytest -q` xanh tren codebase
- `ruff check` xanh
- migration len `head`
- app API tra du lieu duoc
- worker start binh thuong
- beat start binh thuong
- PgBouncer healthy va app ket noi duoc qua PgBouncer
- khong co vong lap retry bat thuong
- queue va chi phi van cap nhat binh thuong

## 7. Fallback neu can rollback nhanh

- tat PgBouncer:
  - `DATABASE_USE_PGBOUNCER=false`
- tat limiter:
  - `AI_RATE_LIMIT_ENABLED=false`
- tat Telegram aggregate mode:
  - `TELEGRAM_AGGREGATED_ALERTS_ONLY=false`
- recreate lai services:
  - `docker compose up -d --force-recreate app celery-worker celery-beat telegram-bot`

Rollback logic nghiep vu khong can go code ra khoi repo ngay; uu tien rollback bang config truoc.
