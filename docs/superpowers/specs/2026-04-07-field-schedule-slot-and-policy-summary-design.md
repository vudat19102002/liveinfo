# Field Schedule Slot Management and Policy Summary Design

## Goal
Hoan thien 2 manh manager-facing con thieu de `field setup` tien sat muc self-service:
- CRUD `schedule slots` theo field
- bo sung `policy summary` trong `GET /fields/{id}/setup`

## Scope
Feature nay khong thay doi core engine collect/process/publish. Chi them lop thao tac va quan sat cho nguoi quan ly field.

## Design

### 1. Schedule Slot Management
Them API CRUD cho `schedule slots`:
- `GET /fields/{field_id}/slots`
- `POST /fields/{field_id}/slots`
- `PATCH /fields/{field_id}/slots/{slot_id}`
- `DELETE /fields/{field_id}/slots/{slot_id}`

Moi create/update deu dung lai `validate_slot()` de tra feedback ro rang:
- blocker -> `400` + `message` + `blockers`
- hop le -> `200` + `slot` + `validation`

Danh sach slot sap xep theo:
- `deadline_time ASC`
- `id ASC`

### 2. Policy Summary in Setup
Mo rong `GET /fields/{field_id}/setup` de tra them `policy_summary`.

`policy_summary` chi tong hop, khong thay the cac route policy hien co. No gom:
- `content_filters`
- `priority_rules`
- `editorial_rules`
- `missing_groups`
- `has_hard_block`
- `has_examples`
- `warnings`

Muc dich:
- manager nhin nhanh field dang co policy gi
- biet nhom nao thieu
- biet policy da co hard block va example chua

### 3. Readiness Integration
Khong tao readiness moi. Van dung readiness hien tai.
Thay doi slot/source/policy phai duoc phan anh qua `/setup` ngay lap tuc.

## Non-Goals
- Khong lam visual policy builder
- Khong thay doi state machine field
- Khong thay doi scheduler runtime
- Khong doi shape lon cua readiness
