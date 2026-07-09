# Field Input, Source, Policy, and Schedule Notes

Date: 2026-04-06

## Purpose

Ghi lại các quyết định brainstorming đã chốt về:

- thu thập dữ liệu đầu vào theo field
- quản lý nguồn cung cấp theo field
- policy đi kèm field
- lịch giao hàng đầu ra để đồng bộ với hệ thống downstream

Tai lieu nay la ghi chu brainstorming da duoc thong nhat, chua phai implementation spec chi tiet.

## 1. Don vi nghiep vu trung tam

- `field` la don vi nghiep vu doc lap
- moi field tuong ung voi mot linh vuc noi dung cu the
- moi field phai duoc quan ly boi mot chu tri/nguoi quan ly field
- chu tri field chiu trach nhiem ve:
  - nguon dau vao
  - policy loc/uu tien/bien tap
  - lich giao output

## 2. Nguon du lieu theo field

Thong nhat mo hinh:

- moi `field` co bo nguon rieng
- khong xem nguon la tai san dung chung mac dinh giua cac field
- chu tri field tu tim nguon uy tin, nguon ngon, roi nhap vao he thong

Moi field co the co nhieu nguon, va moi nguon can co:

- `priority`
- `enabled` / `disabled`
- loai nguon
- cach thu thap
- ghi chu quan tri

## 3. Nhan dang va phan loai nguon

Moi nguon duoc nhap vao phai duoc xac dinh ro:

- `platform`
  - web
  - x
  - facebook
  - telegram
  - other_api

- `source_kind`
  - rss
  - news_section
  - website_entrypoint
  - direct_url_pattern
  - x_account
  - facebook_page
  - telegram_channel
  - api_provider
  - custom_feed

- `collection_method`
  - rss_then_crawl
  - crawl_listing_then_follow
  - direct_article_crawl
  - official_api_poll
  - official_api_stream
  - third_party_api_poll

Ly do:

- xac dinh dung cach lay du lieu
- tranh coi moi URL la cung mot loai
- cho phep he thong tu dong chon dung collector

## 4. Nguon third-party va nguon experimental

Thong nhat quan diem:

- cac nguon trung gian kieu `newdatas.io`, `twitterapi.com` co the dung
- nhung khong nen la nguon publish chinh
- chi nen coi la:
  - experimental
  - discovery
  - signal detection
  - fallback co kiem soat

Khuyen nghi van hanh:

- `Tier A`: official / stable
  - RSS chinh thuc
  - website/chuyen muc chinh thuc
  - official platform APIs

- `Tier B`: semi-official / controlled
  - aggregator co do tin cay va SLA ro hon

- `Tier C`: experimental / risky
  - third-party APIs
  - chi dung cho discovery
  - khong nen la nguon duy nhat de publish

Nguyen tac:

- nguon Tier C co the phat hien tin som
- nhung truoc khi publish, nen co nguon xac nhan hoac crawl lai tu nguon tin cay hon neu co the

## 5. Nen tang ho tro chinh thuc

Thong nhat dinh huong:

- he thong chi nen ho tro chinh thuc mot so platform co kiem soat

MVP khuyen nghi:

- RSS
- website / news section
- Telegram channel
- X account

Can than hoac de phase sau:

- Facebook
- third-party social APIs
- cac nen tang khong co connector on dinh

## 6. Policy la phan bat buoc cua field

Thong nhat:

- khi tao field, nguoi quan ly khong chi nhap ten/mo ta/nguon
- ma phai co luon policy cua field

Policy toi thieu gom:

- `content_filters`
- `priority_rules`
- `editorial_rules`

Ly do:

- neu khong co policy, he thong khong biet the nao la dung linh vuc
- se quay lai loi AI/coder tu doan rule, sai nghiep vu

Khuyen nghi trang thai field:

- field co the duoc tao o trang thai `draft`
- chi duoc `active` khi:
  - co it nhat 1 source enabled
  - co policy toi thieu
  - policy validate pass
  - lich giao hang hop le

## 7. Schedule la phan loi cua field setup

Thong nhat:

- field khong chi co source va policy
- ma phai co `delivery schedule`

Vi downstream system can lay noi dung dung han, vi du:

- truoc 10:00 hang ngay

Nen field phai biet:

- deadline giao output
- tan suat giao
- giao cho he thong nao
- can review hay khong
- cac moc collect/process/review/publish de dap ung deadline

## 8. Khong dung mo hinh 1 field = 1 deadline co dinh

Thong nhat phan nang cap:

- mot field co the co nhieu moc giao hang
- khong phai luc nao cung la 1 moc/ngay

Vi du:

- 1 ngay 2 moc
- 2 ngay 1 moc
- theo thu trong tuan
- theo lich dac thu

Do do, mo hinh dung la:

- `field` co nhieu `schedule slots`

## 9. Schedule slot la don vi giao hang

Moi `schedule slot` la mot cam ket giao hang rieng.

Moi slot nen co toi thieu:

- `slot_name`
- `is_active`
- `timezone`
- `schedule_type`
  - daily
  - weekly
  - interval_days
  - custom
- `schedule_value`
- `delivery_deadline`
- `delivery_target`
- `requires_manual_review`
- `collect_offset_minutes`
- `process_offset_minutes`
- `review_cutoff_offset_minutes`
- `publish_offset_minutes`

Y nghia:

- field la don vi noi dung
- slot la don vi van hanh giao hang

## 10. Scheduler can nghi theo field + slot + occurrence

Khong nghi theo:

- field mot lan/ngay

Ma nghi theo:

- `field_id + slot_id + occurrence_time`

Vi moi slot se tao ra mot run window rieng:

- collect
- process
- review cutoff
- publish

## 11. Cach nhap lich khuyen nghi

Khong khuyen nghi:

- bat nguoi quan ly nhap cron thuan tu dau

Khuyen nghi:

- UI nhap theo business-friendly form
- he thong noi bo tu compile ra occurrence/cron

Lua chon schedule type nen co:

- hang ngay
- theo thu trong tuan
- moi N ngay
- tuy chinh nang cao

## 12. Validation field activation

Mot field chi nen duoc `active` khi du cac dieu kien:

- co it nhat 1 source enabled
- co policy toi thieu
- policy validate pass
- co it nhat 1 schedule slot active
- moi slot hop le ve timezone, deadline, target
- offsets hop le theo logic van hanh

## 13. Ket luan da chot

Thong nhat toan bo:

- `field` la don vi nghiep vu doc lap
- moi field co nguon rieng do chu tri field nhap
- nguon phai co loai nguon va cach thu thap ro rang
- third-party APIs chi nen la discovery/experimental, khong nen la nguon publish chinh
- policy la bat buoc khi field di vao van hanh
- schedule la bat buoc, va phai nam trong field setup
- field co nhieu `schedule slots`
- scheduler phai chay theo `field + slot + occurrence`

## 14. Buoc brainstorm tiep theo

Sang buoi lam viec tiep theo, huong di tu nhien nhat la:

1. thiet ke schema logic day du cua `schedule slot`
2. chot full `field setup structure`
   - field metadata
   - sources
   - policies
   - schedule slots
   - activation rules

## 15. Lam ro cac khai niem validation va target

### Policy validate

`policy validate` co nghia la he thong kiem tra policy cua field co hop le de dua vao van hanh hay khong.

Can tach ro 2 muc:

- `structural validation`
  - dung schema
  - du cac nhom rule toi thieu
  - moi rule co truong bat buoc
  - severity hop le
  - order hop le
- `quality validation`
  - rule co qua mo ho khong
  - thieu examples
  - thieu rule loai tru
  - policy qua mong

Thong nhat:

- `structural validation` moi la phan can de he thong khoa dieu kien chay
- `quality validation` chi nen la warning, khong nen khoa cung toan bo

Chu the validate:

- `policy service` cua he thong
- khong phai operator validate bang tay

### Field co target dau ra hop le

`target dau ra hop le` co nghia la field/slot biet ro ket qua sau cung se giao cho dau:

- XML cho he thong nhan tin
- Telegram test channel
- internal API
- file export

Va target do:

- ton tai trong he thong
- dang enabled
- tuong thich voi kieu output can giao

Thong nhat dieu chinh:

- production field/slot nen co target hop le
- draft/test field co the cho phep warning thay vi khoa cung

### Delivery target trong schedule slot

`delivery_target` la dich den cua tung moc giao hang.

Y nghia:

- slot khong chi co deadline
- ma con chi ro den deadline do output se duoc giao cho target nao

### Logic thoi gian hop le

`logic thoi gian hop le` co nghia la cau hinh cua slot cho phep he thong suy ra mot cua so xu ly nhat quan:

- `collection_end_at = deadline_at - cutoff`
- `collection_start_at = collection_end_at - collection_window`

Va khong co mau thuan thoi gian ro rang, vi du:

- cutoff am
- collection window <= 0
- timezone thieu
- deadline rong
- collection_start sau collection_end

## 16. Dieu chinh Failure Handling

Thong nhat sua lai nguyen tac:

- neu `chac chan sai` thi reject/skip
- neu `nghi ngo chat luong` thi dua vao `manual review`
- khong nen tu dong reject tat ca chi vi nghi ngo

`Dung an toan` co nghia la:

- khong crash toan he thong
- khong publish output sai
- ghi log/canh bao
- danh dau run fail/skipped ro rang
- cho phep operator xu ly thu cong

## 17. Rut gon tu 11 nhom khoa cung xuong 4 nhom quy tac toi uu

Thong nhat rang bo 11 nhom khoa cung ban dau la qua nhieu va se lam he thong kho van hanh.

Phuong an toi uu hon la chia thanh 4 nhom quy tac chinh:

### 1. Activation prerequisites

Field/slot chi duoc chay khi:

- field active
- slot active
- co source enabled
- policy schema hop le
- schedule config hop le

### 2. Collection rules

- chi lay du lieu trong `collection window`
- dedup theo `lookback`
- chi dung source enabled/supported

### 3. Content quality gates

- hard block neu chac chan sai
- manual review neu nghi ngo
- chi auto publish khi du chuan

### 4. Failure handling

- loi cau hinh -> khong chay slot
- loi chat luong chac chan -> reject
- nghi ngo chat luong -> manual review
- loi van hanh -> canh bao + fallback thu cong

## 18. Ban chot cuoi cung: cai gi khoa cung, cai gi warning, cai gi manual review

### Hard requirements (khoa cung that su)

Chi nen khoa cung 5 dieu:

- field active
- slot active
- co it nhat 1 source enabled
- policy schema hop le
- schedule config hop le

### Warnings

Day la nhung dieu can canh bao nhung khong nen chan van hanh mac dinh:

- policy yeu hoac qua mong
- source experimental / tier thap
- target chua phai production
- overlap giua cac slot
- it nguon qua
- thieu examples trong policy

### Manual review gates

Day la nhung truong hop khong nen auto publish, nhung cung khong nen auto reject het:

- output nghi ngo chat luong
- soft warning
- do lien quan chua du chac
- bai den tu source tier thap nhung co kha nang hop le

## 19. Ket luan da duoc chot lai

Thong nhat cuoi cung:

- khong khoa qua nhieu
- khong bien he thong thanh kho van hanh
- chi khoa cung o cac dieu kien cau hinh toi thieu de co the chay dung
- quality nghi ngo thi dua vao manual review
- warning dung de giup quan ly/operator cai thien setup, khong phai de chan het van hanh

Day la ban ket luan cuoi cung cho phan `nguyen tac khoa cung` de dung cho cac buoc brainstorming tiep theo va dua vao tai lieu huong dan su dung sau nay.
