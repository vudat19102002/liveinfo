# Field Setup Design

Date: 2026-04-07

## 1. Muc tieu

Thiet ke lai `field setup` theo huong:

- don gian, de su dung
- ho tro nguoi quan ly field cau hinh nguon, policy, lich
- he thong huong dan ro chot nao thieu, sai, hoac chua tot
- chi khoa cung o cac dieu kien toi thieu de van hanh dung
- giu chat luong dau ra va tranh over-engineering

Field setup khong phai la mot wizard cung. Day la mot khong gian cau hinh tong hop cho mot field.

## 2. Nguyen tac thiet ke

- `field` la don vi nghiep vu doc lap
- moi field co nguon rieng do chu tri field quan ly
- moi field phai co policy rieng
- moi field phai co schedule slots rieng
- he thong uu tien `khong publish` hon la `publish sai`
- nghi ngo chat luong thi dua vao manual review
- chi khoa cung mot so dieu kien cau hinh toi thieu

## 3. Cau truc field setup

Field setup gom 4 nhom cau hinh chinh va 1 nhom danh gia san sang:

### 3.1. Field Info

- `field_name`
- `field_code`
- `description`
- `owner` hoac `managing_team`
- `status`

Trang thai field:

- `draft`
- `active`
- `paused`
- `inactive`

### 3.2. Sources

Moi field co danh sach sources rieng. Moi source can co:

- `source_name`
- `platform`
  - `web`
  - `x`
  - `facebook`
  - `telegram`
  - `other_api`
- `source_kind`
  - `rss`
  - `news_section`
  - `website_entrypoint`
  - `direct_url_pattern`
  - `x_account`
  - `facebook_page`
  - `telegram_channel`
  - `api_provider`
  - `custom_feed`
- `collection_method`
  - `rss_then_crawl`
  - `crawl_listing_then_follow`
  - `direct_article_crawl`
  - `official_api_poll`
  - `official_api_stream`
  - `third_party_api_poll`
- `entry_value`
- `priority`
- `enabled`
- `trust_tier`
  - `A`
  - `B`
  - `C`
- `is_experimental`
- `notes`

#### Nguyen tac nguon

- chi source `enabled` moi duoc dung
- source phai co loai nguon va cach thu thap ro rang
- source third-party/experimental co the duoc luu va dung cho discovery
- source third-party/experimental khong nen la nguon publish chinh duy nhat

#### Nen tang ho tro chinh thuc trong MVP

- RSS
- website / news section
- Telegram channel
- X account

Facebook va social third-party APIs duoc xem la can than hoac de phase sau.

### 3.3. Policies

Moi field phai co policy rieng gom:

- `content_filters`
- `priority_rules`
- `editorial_rules`

Field runtime settings lien quan:

- `minimum_priority_score`
- `top_n_per_slot`
- `length_requirement` neu can

#### Policy validation

Can tach 2 muc:

- `structural validation`
  - dung schema
  - du cac nhom rule toi thieu
  - rule co cac truong bat buoc
  - severity hop le
  - order hop le
- `quality validation`
  - policy qua mong
  - thieu examples
  - thieu rule loai tru
  - rule mo ho

Trong do:

- `structural validation` la dieu kien toi thieu de active
- `quality validation` chi tao warning va suggestion

### 3.4. Schedule Slots

Field co nhieu `schedule slots`. Moi slot la mot moc giao hang rieng.

Moi slot can co:

- `slot_name`
- `is_active`
- `deadline_time`
- `timezone`
- `delivery_target`
- `requires_manual_review`
- `collection_window_hours`
- `collection_cutoff_minutes_before_deadline`
- `dedup_lookback_hours`

#### Logic thoi gian

He thong suy ra:

- `collection_end_at = deadline_at - cutoff`
- `collection_start_at = collection_end_at - collection_window`

Overlap giua cac slot la cho phep. He thong giai quyet trung lap bang dedup o tang selection/publish, khong ep cac collection window phai tach roi nhau.

#### Logic thoi gian hop le

Mot slot duoc xem la hop le khi:

- co `deadline_time`
- co `timezone`
- co `delivery_target`
- `collection_window_hours > 0`
- `collection_cutoff_minutes_before_deadline >= 0`
- suy ra duoc `collection_start_at` va `collection_end_at` nhat quan

### 3.5. Readiness / Validation

He thong phai danh gia toan bo field setup va tra ra ket qua de nguoi dung biet field da san sang hay chua.

Readiness panel gom:

- `overall_status`
- `blockers`
- `warnings`
- `suggestions`

Readiness duoc danh gia o 2 cap:

- field-level
- slot-level

## 4. Mo hinh van hanh field setup

Field setup khong dung wizard cung. Nguoi dung thao tac tren mot man hinh tong hop gom:

- Field Info
- Sources
- Policies
- Schedule Slots
- Readiness

Nguoi dung co the:

- luu `draft` bat cu luc nao
- sua tung nhom cau hinh doc lap
- xem readiness bat cu luc nao
- chi duoc `activate` khi du dieu kien toi thieu

## 5. Quy tac san sang va kich hoat

### 5.1. Hard requirements

Chi khoa cung 5 dieu kien:

- field o trang thai co the kich hoat
- co it nhat 1 source `enabled`
- policy `structural validation` hop le
- co it nhat 1 slot `active`
- schedule config hop le

Neu thieu mot trong cac dieu kien tren:

- field khong duoc chuyen sang `active`
- he thong phai chi ro field dang thieu gi

### 5.2. Warnings

Warnings khong chan active mac dinh, vi du:

- chi co 1 source
- source dang la experimental
- policy qua mong
- thieu examples
- overlap giua cac slot

### 5.3. Manual review gates

Khong auto publish nhung cung khong auto reject:

- output nghi ngo chat luong
- soft warning
- bai den tu source tier thap
- do lien quan chua du chac

## 6. Failure handling

### 6.1. Loi cau hinh

Neu thieu dieu kien chay toi thieu:

- khong chay slot
- khong publish
- ghi log / canh bao
- cho phep operator xu ly thu cong neu can

### 6.2. Loi chat luong

- neu chac chan sai -> `reject` hoac `skip`
- neu nghi ngo -> dua vao `manual review`

He thong khong nen auto reject tat ca chi vi nghi ngo.

## 7. Source support policy

Nguon duoc chia tier:

- `Tier A`: official / stable
- `Tier B`: semi-official / controlled
- `Tier C`: experimental / risky

Nguon `Tier C`:

- co the dung cho discovery
- khong nen la nguon publish chinh duy nhat
- can duoc gan nhan ro rang trong field setup

## 8. Messaging va phan hoi cho nguoi dung

He thong phai phan hoi theo ngon ngu don gian, de hieu, khong ky thuat.

Mau message:

- blocker:
  - `Van de: ...`
  - `Can lam: ...`
- warning:
  - `Luu y: ...`
  - `Khuyen nghi: ...`
- suggestion:
  - `Goi y: ...`

Nguyen tac:

- noi ro van de gi
- noi ro nguoi dung nen lam gi tiep
- tranh tu ky thuat nhu `schema`, `runtime`, `invalid`

## 9. Field status model

### `draft`

- field dang duoc cau hinh
- co the chua day du
- khong chay production

### `active`

- field da du dieu kien toi thieu
- scheduler co the chay
- output co the giao downstream

### `paused`

- field da tung hoat dong
- hien tam dung
- giu nguyen cau hinh

### `inactive`

- field khong con van hanh binh thuong
- neu muon quay lai chay that, can validate lai

Slot chi can 2 trang thai:

- `active`
- `inactive`

## 10. Quy tac readiness panel

Readiness panel la co che ho tro nguoi dung, khong phai cong chan vo cam.

No phai tra loi duoc:

- field da san sang kich hoat chua
- neu chua thi thieu gi
- neu da chay thi con diem nao nen cai thien

Readiness panel can the hien:

- `overall_status`
- danh sach `blockers`
- danh sach `warnings`
- danh sach `suggestions`

## 11. Huong dan van hanh tong quat

Nguoi quan ly field can duoc huong dan ro:

- field can nhap nhung gi
- source nao duoc ho tro
- policy nao la bat buoc
- schedule slot can nhap gi
- field active khi nao
- khi nao he thong chan active
- khi nao he thong dua vao manual review

## 12. Ngoai scope cua spec nay

Spec nay chua di vao:

- data model chi tiet o cap DB schema
- API contract chi tiet
- UI layout cu the
- implementation order

Nhung da du de chuyen sang implementation planning.

## 13. Ket luan

Field setup duoc thiet ke theo huong:

- don gian trong cau hinh
- ro rang trong readiness va phan hoi
- khoa cung it, warning va manual review nhieu hon
- giu chat luong dau ra la uu tien chinh

Day la ban thiet ke chinh thuc de chuyen sang implementation plan o buoc tiep theo.
