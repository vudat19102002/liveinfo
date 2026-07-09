# Review Workspace Design

## Goal
Nang module review/approve/reject tu usable len self-service manager-facing.

## Scope
Them API workspace va action cho manager:
- xem danh sach bai dang cho duyet
- loc theo field
- approve bai dang pending
- reject bai dang pending
- sua `edited_content` truoc khi publish

## Design

### 1. Workspace API
- `GET /reviews/pending`
- ho tro `field_id` query optional
- tra danh sach bai `pending_review` theo thu tu `package_id ASC, id ASC`
- moi item tra:
  - `id`
  - `package_id`
  - `raw_article_id`
  - `title`
  - `summary`
  - `edited_content`
  - `status`
  - `reject_reason`
  - `approved_at`

### 2. Action API
- `POST /reviews/{id}/approve`
- `POST /reviews/{id}/reject`
- `PATCH /reviews/{id}/content`

Rule:
- approve/reject chi ap dung cho bai `pending_review`
- edit khong ap dung cho bai `published`
- message tra ngan, ro, de hieu

### 3. Reuse
Khong doi engine process/publish. Chi them service/api manager-facing. Bot co the tiep tuc dung logic hien tai; refactor hop nhat service la optional batch sau.

## Non-Goals
- khong lam UI web
- khong doi workflow publisher
- khong doi bot commands trong batch nay
