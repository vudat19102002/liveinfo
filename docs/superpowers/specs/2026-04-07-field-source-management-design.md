# Field Source Management Design

Date: 2026-04-07

## 1. Muc tieu

Bo sung lop `Source Management` de nguoi quan ly field co the tu thao tac vong doi cua nguon du lieu ma khong can dev can thiep tay.

Pham vi cua feature nay:
- them source moi cho field
- xem danh sach source cua field
- sua source hien co
- bat/tat source
- xoa source
- cap nhat do uu tien va metadata lien quan
- hien thi feedback de nguoi dung biet source hop le hay dang co van de

Feature nay khong thay doi core engine thu thap. No chi bo sung manager-facing control plane cho `FieldSource` da co san.

## 2. Nguyen tac thiet ke

- giu don gian, khong bien thanh workspace qua nang
- tai su dung `validate_source()` hien co
- phan hoi bang ngon ngu de hieu, khong ky thuat
- cho phep admin override khi can
- chi khoa cung khi source khong du cau truc de he thong dung duoc
- warning voi nguon experimental / trust tier thap, khong chan mac dinh

## 3. User story

Nguoi quan ly field can lam duoc:
- them mot source RSS moi cho field
- sua source sai `collection_method` hoac `entry_value`
- tat mot source kem chat luong
- tang priority cho source quan trong
- xoa source khong dung nua
- nhin ro source nao dang bat, source nao dang experimental, source nao dang loi validate

## 4. Pham vi API

### 4.1. Danh sach source cua field
- `GET /fields/{field_id}/sources`
- Tra ve danh sach source cua field theo thu tu uu tien

### 4.2. Them source moi
- `POST /fields/{field_id}/sources`
- Nhan payload source va validate truoc khi luu
- Tra ve source vua tao + feedback validation neu co warning

### 4.3. Sua source
- `PATCH /fields/{field_id}/sources/{source_id}`
- Cho phep sua:
  - `source_name`
  - `platform`
  - `source_kind`
  - `collection_method`
  - `entry_value`
  - `priority`
  - `enabled`
  - `trust_tier`
  - `is_experimental`
  - `notes`
- Chay lai validation sau khi sua

### 4.4. Xoa source
- `DELETE /fields/{field_id}/sources/{source_id}`
- Xoa mem khong can; xoa han duoc phep trong pham vi feature nay vi source la control-plane config, khong phai output nghiep vu

### 4.5. Bat/tat source
Khong can route rieng neu `PATCH` da cho phep doi `enabled`. Giu API gon.

## 5. Du lieu va schema

Khong them bang moi. Tai su dung `FieldSource` hien co.

Can bo sung schema API rieng cho source management:
- `FieldSourceCreate`
- `FieldSourceUpdate`
- `FieldSourceOut`
- `FieldSourceListResponse` neu can
- `FieldSourceActionResponse` neu can thong diep don gian

## 6. Validation va feedback

Validation dua tren `validate_source()` da co.

### 6.1. Hard blockers
Block khi:
- thieu `source_kind`
- thieu `collection_method`
- `platform` khong duoc ho tro
- `entry_value` rong hoac chi toan khoang trang
- `source_name` rong

### 6.2. Warnings
Warning khi:
- source la `experimental`
- `trust_tier = C`
- field chi con 1 source dang bat sau khi sua/tat

### 6.3. Message huong nguoi dung
Theo dung van phong da chot:
- `Van de: ...`
- `Can lam: ...`
- `Luu y: ...`
- `Khuyen nghi: ...`
- `Goi y: ...`

## 7. Tich hop voi field setup workspace

`GET /fields/{field_id}/setup` da co `sources`. Sau feature nay:
- manager co the thao tac CRUD source bang API rieng
- `setup` tiep tuc la noi tong hop de xem ket qua sau khi thao tac
- readiness se thay doi theo source moi nhat ngay sau khi manager update source

Khong can doi shape lon cua `/setup` trong feature nay.

## 8. Error handling

- `404` neu field hoac source khong ton tai
- `400` neu payload khong hop le
- `409` neu co quy tac uniqueness bi vi pham neu co them rang buoc sau nay
- response loi nen ngan, ro, khong jargon

## 9. Testing

Can co test cho:
- them source hop le
- them source khong hop le
- sua source va thay doi validation state
- tat source
- xoa source
- list source theo field
- readiness field thay doi dung khi source bi tat/xoa

## 10. Ngoai scope

Khong lam trong feature nay:
- UI screen hoan chinh cho source management
- health-check thoi gian thuc cua tung source
- crawl test / preview data tu source
- source grouping hoac template source

## 11. Ket luan

Feature nay day `Source Management` tu muc `foundation` len muc `usable` cho manager.

Sau khi xong feature nay, manager se co day du tay cam de tu quan ly nguon cua field, va `Field Setup` se tien gan hon den muc `self-service hoan chinh`.
