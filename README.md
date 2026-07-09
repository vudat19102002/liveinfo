# LiveInfo Pipeline

## Khởi chạy dev nhanh
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -q '.[dev]'
alembic upgrade head
cp .env.example .env  # chỉnh biến môi trường
docker compose up -d postgres redis
docker compose up app celery-worker celery-beat telegram-bot
```

## Biến môi trường chính
- DATABASE_URL (vd: postgresql+asyncpg://postgres:postgres@postgres:5432/liveinfo)
- CELERY_BROKER_URL, CELERY_RESULT_BACKEND (redis)
- Claude: CLAUDE_API_KEY, CLAUDE_MODEL_SUMMARY, CLAUDE_MODEL_EDITOR
- Discovery: PERPLEXITY_API_KEY, GROK_API_KEY
- Telegram: TELEGRAM_BOT_TOKEN, TELEGRAM_MANAGER_CHAT_IDS (comma-separated IDs)
- CMS: CMS_OUTPUT_DIR (vd /app/output/xml), CMS_WEBHOOK_URL (tùy chọn, webhook POST {file_path})

## Lịch Celery mặc định
- collect_all_active_packages: mỗi 30 phút
- process_all_ready_packages: mỗi 30 phút
- publish_approved: mỗi 60 phút

## Bot Telegram
Chạy container `telegram-bot` hoặc:
```bash
TELEGRAM_BOT_TOKEN=... TELEGRAM_MANAGER_CHAT_IDS=123,456 \
DATABASE_URL=... CELERY_BROKER_URL=redis://... CELERY_RESULT_BACKEND=redis://... \
python -m src.bots.bot
```

## Xuất bản XML
- File output tại CMS_OUTPUT_DIR, tên `package_<id>_<YYYYMMDDHHMM>.xml`, share volume `cms_output` trong docker-compose.
- Webhook (nếu đặt CMS_WEBHOOK_URL) sẽ POST JSON `{ "file_path": "..." }`.

## Kiểm thử
```bash
. .venv/bin/activate
pytest -q
```

## Cảnh báo
- langchain_core cảnh báo Pydantic v1 trên Python 3.14 (bỏ qua được); nếu cần sạch, dùng Python 3.11/3.12 hoặc thêm filterwarnings đã cấu hình trong pytest.
