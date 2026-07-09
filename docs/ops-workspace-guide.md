# Huong dan ops workspace

## 1. Muc tieu
Ops workspace giup nguoi quan ly nhin nhanh tinh hinh queue theo field, readiness cua cac field, va chu dong trigger process/publish.

## 2. Cac thao tac chinh
- Xem queue overview theo field
- Xem readiness overview theo field
- Dua mot field vao hang doi process
- Dua mot field vao hang doi publish

## 3. Quy tac
- Queue overview chi tong hop cac trang thai `pending_review`, `approved`, `published`, `rejected`
- Readiness overview dung lai readiness engine cua field setup
- Action process/publish chi enqueue task, khong doi engine xu ly hien tai

## 4. API manager-facing
- `GET /ops/dashboard`
- `GET /ops/costs/summary`
- `GET /ops/queue-overview`
- `GET /ops/fields/readiness`
- `POST /ops/fields/{field_id}/process`
- `POST /ops/fields/{field_id}/publish`
