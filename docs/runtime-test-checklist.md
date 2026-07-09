# Runtime Test Checklist

## Muc tieu
Checklist nay dung de van hanh va test runtime an toan, tranh 2 loai loi:

- loi do DB runtime chua migrate du
- loi do scheduler tu dong gay nhieu khi dang nghiem thu tay

---

## 1. Dieu kien bat buoc truoc moi vong test runtime

### 1.1. Xac nhan schema DB da len dung version
Chay:

```bash
docker exec liveinfo-app alembic current
```

Neu chua o `head`, chay ngay:

```bash
docker exec liveinfo-app alembic upgrade head
```

Chi khi `alembic current == head` moi duoc bat dau test nghiep vu.

### 1.2. Xac nhan service chinh dang song
Chay:

```bash
docker compose ps
curl -s http://localhost:8000/ops/dashboard | python3 -m json.tool
```

Can co it nhat:

- `app` up
- `celery-worker` up
- `postgres` healthy
- `redis` healthy

---

## 2. Hai mode test runtime

### Mode A - Manual runtime test
Dung khi muon nghiem thu tung thao tac manager-facing cho ro rang:

- field setup
- policy
- activate
- review
- manual publish
- ops trigger

Quy tac:

- DB phai migrate du
- tam dung `celery-beat`
- trigger bang tay qua API/ops

Lenh:

```bash
docker compose stop celery-beat
```

Ly do:

- tranh collect/process/publish tu dong chen ngang
- tranh response va state cuoi bi lech thoi diem
- de quy trach ket qua cho dung action vua bam

### Mode B - Automation runtime test
Dung khi muon xem he thong chay nhu production:

- scheduler tu collect
- scheduler tu process
- scheduler tu publish

Quy tac:

- DB phai migrate du
- `celery-beat` bat
- chap nhan task dinh ky tu chay
- phai quan ly pham vi field cho chat de tranh dot token va chi phi

Lenh:

```bash
docker compose start celery-beat
```

---

## 3. Quy tac van hanh migration

Migration runtime la gating condition, khong phai buoc tuy chon.

Neu code da co model/route moi ma DB runtime chua migrate:

- API moi co the tra `500`
- worker co the fail giua chung
- readiness/workspace co the doc sai hoac khong doc duoc

Quy tac cung:

- truoc khi test runtime: `alembic current`
- neu chua head: `alembic upgrade head`
- chua migrate du => khong test nghiep vu

---

## 4. Quy tac van hanh scheduler

`celery-beat` la bo scheduler tu dong. Trong he thong hien tai, no gui cac task:

- `collectors.collect_all_active_packages`
- `processors.process_all_ready_packages`
- `publishers.publish_approved`

Tac dong khi BAT `celery-beat`:

- he thong tu dong collect dinh ky
- he thong tu dong process dinh ky
- he thong tu dong publish dinh ky

Tac dong khi TAT `celery-beat`:

- mat automation dinh ky
- nhung app API, worker, review, publish tay, ops trigger van hoat dong

Noi ngan:

- tat beat khong lam he thong chet
- chi tat che do tu dong

---

## 5. Checklist cho Manual runtime test

1. `docker exec liveinfo-app alembic current`
2. neu can: `docker exec liveinfo-app alembic upgrade head`
3. `docker compose stop celery-beat`
4. `docker compose ps`
5. `curl -s http://localhost:8000/ops/dashboard | python3 -m json.tool`
6. thuc hien flow manager-facing can test
7. doi chieu:
   - API response
   - DB state
   - worker log
   - queue overview
8. xong vong test, neu muon tra he thong ve mode tu dong:

```bash
docker compose start celery-beat
```

---

## 6. Checklist cho Automation runtime test

1. `docker exec liveinfo-app alembic current`
2. neu can: `docker exec liveinfo-app alembic upgrade head`
3. xac nhan field nao duoc phep chay tu dong
4. `docker compose start celery-beat`
5. theo doi:
   - `docker logs liveinfo-celery-beat`
   - `docker logs liveinfo-celery-worker`
   - `/ops/dashboard`
   - `/ops/queue-overview`
   - `/ops/costs/summary`
6. danh gia:
   - task co chay dung field khong
   - co dot token/chi phi ngoai y muon khong
   - co publish ngoai y muon khong

---

## 7. Nguyen tac kien truc can nho

- khong test runtime khi migration chua du
- khong tron Manual mode va Automation mode trong cung mot vong nghiem thu
- khong chap nhan nhieu ma khong biet no den tu dau
- neu can quan sat thu cong cho ro, tat beat
- neu can xem he thong nhu production, bat beat nhung phai kiem soat pham vi field
