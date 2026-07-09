# Observability And Integration Hardening Design

## Goal

Tang do tin cay van hanh cho cac thay doi scale architecture da hoan tat bang 2 huong bo sung:
- them observability co cau truc o cac diem nong de debug va theo doi runtime de hon
- them integration tests bao ve cac luong moi quan trong nhat truoc khi rollout rong hon

Scope nay khong doi logic nghiep vu cot loi. Muc tieu la lam cho he thong de quan sat hon, de chan doan hon, va kho bi regress hon.

## Why This Batch Exists

Sau 5 phase scale hardening, he thong da co:
- DB query pushdown
- checkpoint/resume trong AI pipeline
- Redis rate limiter + Celery autoretry
- dispatcher/staggered automation
- Telegram aggregated production mode

Nhung hien tai van con hai khoang trong:
- observability chua du sau de debug nhanh khi runtime co van de
- integration tests chua khoa du sat cac giao diem giua dispatcher, checkpointing, va limiter

Batch nay se giai quyet dung hai khoang trong do, khong mo rong scope sang metrics platform hay dashboard moi.

## Non-Goals

Khong lam trong batch nay:
- khong them he thong metrics rieng nhu Prometheus/Grafana
- khong them bang DB moi chi de observability
- khong doi giao dien dashboard
- khong doi business rules cua collect/process/review/publish
- khong them end-to-end browser tests

## Recommended Approach

Chon huong can bang:
- them structured logs tai 4 diem nong
- them integration tests o 3 giao diem de cao
- tai su dung logging va test patterns da co trong repo

Ly do chon huong nay:
- du manh de tang chat luong he thong
- scope gon, it rui ro
- khong day du an vao mot phase observability qua lon

## System Design

### 1. Automation Dispatch Observability

Tai `src/automation/tasks.py` se them log co cau truc cho toan bo chu ky dispatch:
- `automation.dispatch_started`
  - `packages_checked`
  - `packages_with_new_raw`
  - `collected`
- `automation.dispatch_package`
  - `package_id`
  - `countdown`
  - `dispatch_index`
- `automation.dispatch_completed`
  - `dispatched_packages`

Muc tieu la khi nhin log, van hanh co the tra loi duoc:
- automation cycle nay co bao nhieu field co raw moi
- package nao duoc dispatch
- countdown co dang dan mong tai dung nhu ky vong hay khong

### 2. Pipeline Checkpoint Observability

Tai `src/processors/pipeline.py` se them log co cau truc cho checkpoint lifecycle:
- `processor.processing_record_created`
  - `package_id`
  - `raw_article_id`
- `processor.resume_from_checkpoint`
  - `package_id`
  - `raw_article_id`
  - `processing_stage`
- `processor.summary_checkpoint_saved`
- `processor.standards_checkpoint_saved`
- `processor.edit_checkpoint_saved`
- `processor.processing_finalized`
  - `status`
  - `reject_reason` neu co

Muc tieu la khi task bi retry hoac output khong nhu y, minh biet ro:
- no dang tao moi hay resume
- no dung lai o stage nao
- no finalize thanh pending_review hay rejected

### 3. Claude Rate Limit Observability

Tai `src/processors/clients/claude.py` se them log co cau truc cho limiter va provider mapping:
- `claude.rate_limit_acquired`
  - `stage`
  - `model`
  - `estimated_request_tokens`
- `claude.rate_limit_exhausted`
  - `stage`
  - `model`
  - `estimated_request_tokens`
- `claude.provider_429_mapped`
  - `stage`
  - `model`

Muc tieu la tach bach ro 2 truong hop:
- het quota do limiter noi bo
- bi 429 tu provider ben ngoai

### 4. Task-Level Retry Observability

Tai `src/processors/tasks.py` se them log nhe cho retry-related path:
- `processor.task_started`
- `processor.task_rate_limited`
- `processor.task_finished`

Khong can hook sau vao retry internals cua Celery. Chi can co du dau vet de doc worker logs va ghep voi task id.

## Integration Test Design

### A. Automation Dispatch Integration

Them file `tests/test_automation_dispatch_integration.py` de khoa:
- collect result co 0 package -> khong dispatch
- collect result co nhieu package -> dispatch dung package ids
- countdown tang dan theo `automation_stagger_base_seconds`
- jitter hook duoc goi nhung khong pha monotonicity

Muc tieu la bao ve behavior cua dispatcher thay vi chi test tung ham rieng le.

### B. Pipeline Observability + Resume Integration

Them file `tests/test_pipeline_observability.py` de khoa:
- resume tu `summary_done` khong goi summarize lai
- resume tu `standards_done` khong goi standards lai
- stage duoc update dung thu tu
- finalize log/status dung voi pending_review va rejected

Khong can assert text log day du tung chu. Chi can assert logging path duoc kich hoat bang monkeypatch logger hoac recorder nhe.

### C. Claude Rate Limit Integration

Them file `tests/test_claude_rate_limit_integration.py` de khoa:
- limiter duoc goi truoc provider request
- khi limiter deny -> raise `RateLimitExceeded` truoc khi goi provider
- khi provider tra 429 -> map thanh `RateLimitExceeded`

Muc tieu la chan regression o giao diem quota va provider.

## Error Handling

- Observability khong duoc lam thay doi business outcome
- Logging khong duoc nuot exception nghiep vu
- Tests moi phai on dinh, khong phu thuoc random that
- Jitter trong tests phai duoc monkeypatch thanh gia tri co dinh

## File Plan Preview

Se can sua:
- `src/automation/tasks.py`
- `src/processors/pipeline.py`
- `src/processors/clients/claude.py`
- `src/processors/tasks.py`

Se can them test moi:
- `tests/test_automation_dispatch_integration.py`
- `tests/test_pipeline_observability.py`
- `tests/test_claude_rate_limit_integration.py`

Co the mo rong nhe:
- `tests/test_processor_tasks.py`

## Verification Plan

Can xanh cac nhom sau:
- focused tests moi cho dispatch / pipeline / claude limiter
- regression tests hien co cho processors, automation, processor tasks
- full `pytest -q`
- `ruff check` tren toan bo file da cham

## Rollout Impact

Batch nay la low-risk rollout:
- khong doi external API contract
- khong doi schema DB
- khong doi deployment topology
- chu yeu tang log va test coverage

Neu co issue, rollback rat de:
- revert code logging/test moi
- khong can migration rollback
