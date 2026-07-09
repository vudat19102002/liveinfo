# Huong dan policy workspace

## 1. Muc tieu
Policy workspace giup nguoi quan ly xem va sua policy theo tung phan nho ma khong can thao tac bang YAML.

## 2. Cac thao tac chinh
- Xem policy workspace cua field
- Sua field settings cua policy
- Them, sua, xoa content filter
- Them, sua, xoa priority rule
- Them, sua, xoa editorial rule
- Van giu cac API validate/import/export/test cho nhu cau ky thuat va admin

## 3. Quy tac
- Policy workspace khong thay the YAML import/export, ma bo sung lop thao tac manager-facing
- Rule duoc sua theo tung nhom rieng de de hieu va de kiem soat
- Summary trong workspace giup nhin nhanh policy dang thieu gi va con yeu o dau

## 4. API manager-facing
- `GET /fields/{field_id}/policy/workspace`
- `PATCH /fields/{field_id}/policy/field-settings`
- `POST /fields/{field_id}/policy/content-filters`
- `PATCH /fields/{field_id}/policy/content-filters/{rule_id}`
- `DELETE /fields/{field_id}/policy/content-filters/{rule_id}`
- `POST /fields/{field_id}/policy/priority-rules`
- `PATCH /fields/{field_id}/policy/priority-rules/{rule_id}`
- `DELETE /fields/{field_id}/policy/priority-rules/{rule_id}`
- `POST /fields/{field_id}/policy/editorial-rules`
- `PATCH /fields/{field_id}/policy/editorial-rules/{rule_id}`
- `DELETE /fields/{field_id}/policy/editorial-rules/{rule_id}`
