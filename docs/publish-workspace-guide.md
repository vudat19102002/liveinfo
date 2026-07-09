# Huong dan publish workspace

## 1. Muc tieu
Publish workspace giup nguoi quan ly xem cac bai approved chua publish va chu dong trigger publish cho tung field.

## 2. Cac thao tac chinh
- Xem danh sach bai approved chua publish
- Loc theo field
- Chay publish cho mot field
- Nhan ket qua publish ro rang

## 3. Quy tac
- Chi bai `approved` va chua `published` moi xuat hien trong workspace
- Publish action reuse engine publish hien co
- Neu khong co bai nao san sang, he thong tra message ro rang va khong coi la loi

## 4. API manager-facing
- `GET /publishes/approved`
- `GET /publishes/approved?field_id=<id>`
- `POST /publishes/{field_id}/run`
