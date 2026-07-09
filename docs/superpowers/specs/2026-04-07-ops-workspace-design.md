# Ops Workspace Design

## Goal
Nang Ops/Monitoring tu usable len self-service manager-facing.

## Scope
Bo sung workspace va action API cho manager:
- xem queue overview theo field
- xem readiness tong hop theo field
- trigger process cho mot field
- trigger publish cho mot field

## Design

### 1. Workspace APIs
- `GET /ops/queue-overview`
  - tra so bai `pending_review`, `approved`, `published`, `rejected` theo field
- `GET /ops/fields/readiness`
  - tra readiness tong hop cua tung field
  - gom `field_id`, `field_name`, `status`, `ready_for_activation`, `blockers_count`, `warnings_count`

### 2. Action APIs
- `POST /ops/fields/{field_id}/process`
- `POST /ops/fields/{field_id}/publish`

Action APIs enqueue task qua Celery:
- process -> `processors.process_package`
- publish -> `publishers.publish_package_approved`

Response tra:
- `message`
- `field_id`
- `task_id`

### 3. Reuse
Khong doi dashboard/cost summary hien tai. Chi bo sung lop self-service de manager nhin va trigger.

## Non-Goals
- khong them collect action trong batch nay
- khong lam live task status tracking
- khong doi metrics dashboard hien co
