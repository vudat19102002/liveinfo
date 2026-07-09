# Economy Mode

`economy_mode` la che do xu ly tiet kiem chi phi cho field/package.

## Khi nao dung

Dung `economy_mode` khi:

- test field moi
- test policy/filter
- test bot, dashboard, DB flow
- can giam toi da chi phi AI trong qua trinh thu nghiem

Khong nen dung `economy_mode` khi:

- can noi dung bien tap chat luong cao de review/publish that
- can editorial rewrite bang model manh

## Khac biet giua hai mode

### Normal mode

- content filter: Claude Haiku
- summary: Claude Haiku
- editorial: Claude Sonnet
- recheck: Claude Haiku (neu can)

Phu hop cho:
- review that
- publish that

### Economy mode

- content filter: Claude Haiku
- summary: Claude Haiku
- editorial: Claude Sonnet
- editorial dung input ngan hon va max tokens thap hon
- recheck van theo quy tac chat luong hien tai

Phu hop cho:
- test nhanh
- test relevance
- test policy
- test pipeline voi chi phi thap hon nhung van giu chuan dau ra

## Cach chay bang Celery

### Economy mode

```bash
docker compose run --rm celery-worker \
  celery -A src.core.celery_app.celery_app call processors.process_package \
  --kwargs='{"package_id":1,"raw_limit":1,"top_limit":1,"economy_mode":true}'
```

### Normal mode

```bash
docker compose run --rm celery-worker \
  celery -A src.core.celery_app.celery_app call processors.process_package \
  --kwargs='{"package_id":1,"raw_limit":1,"top_limit":1}'
```

## Cach doc chi phi

Xem tong quan:

```bash
curl -s http://localhost:8000/ops/dashboard | python3 -m json.tool
```

Xem chi tiet theo stage/model:

```bash
curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool
```

## Khuyen nghi van hanh

- test/dev: uu tien `economy_mode`
- review/publish that: dung normal mode
- khi policy chua on: khong can dot Sonnet
- economy mode van bien tap, nhung bien tap voi ngan sach token chat hon
