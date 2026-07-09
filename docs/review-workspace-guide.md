# Huong dan review workspace

## 1. Muc tieu
Review workspace giup nguoi quan ly tu xem bai dang cho duyet va thuc hien cac thao tac approve, reject, edit noi dung.

## 2. Cac thao tac chinh
- Xem danh sach bai dang cho duyet
- Loc bai cho duyet theo field
- Duyet bai dang pending
- Tu choi bai dang pending
- Sua `edited_content` truoc khi publish

## 3. Quy tac
- Chi bai `pending_review` moi duoc approve hoac reject
- Bai `published` khong duoc sua nua
- Message he thong phai ngan, ro, de hieu

## 4. API manager-facing
- `GET /reviews/pending`
- `GET /reviews/pending?field_id=<id>`
- `POST /reviews/{id}/approve`
- `POST /reviews/{id}/reject`
- `PATCH /reviews/{id}/content`
