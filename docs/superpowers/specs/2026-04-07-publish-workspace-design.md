# Publish Workspace Design

## Goal
Nang module publish/output delivery tu usable ky thuat len self-service manager-facing.

## Scope
Them workspace API va action publish cho manager:
- xem cac bai approved chua publish
- loc theo field
- trigger publish cho mot field
- nhan feedback ro rang sau khi publish

## Design

### 1. Workspace API
- `GET /publishes/approved`
- ho tro `field_id` query optional
- chi tra bai `approved` va `published_at IS NULL`
- thu tu: `package_id ASC`, `approved_at ASC NULLS LAST`, `id ASC`

Moi item tra:
- `id`
- `package_id`
- `raw_article_id`
- `title`
- `summary`
- `edited_content`
- `status`
- `approved_at`

### 2. Action API
- `POST /publishes/{field_id}/run`

Action nay reuse `publish_approved_articles_for_package()`.
Response tra:
- `message`
- `field_id`
- `result`
  - `published`
  - `files`
  - `failed`

Rule:
- field khong ton tai -> `404`
- khong co bai approved san sang -> `200` voi message ro rang, khong coi la loi

### 3. Reuse
Khong doi engine render XML, khong doi celery publish task. Chi them lop manager-facing de trigger va quan sat.

## Non-Goals
- khong lam XML preview UI
- khong lam publish history sau
- khong doi output format
