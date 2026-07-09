# LiveInfo Pipeline Design (Spec)

> **Goal:** Xây dựng pipeline LiveInfo 6 bước sản xuất tin tức, dùng stack yêu cầu: FastAPI async, Celery+Redis, PostgreSQL+SQLAlchemy 2.0+Alembic, LangGraph (AI discovery), Claude (AI processing), Perplexity/Grok (discovery), aiogram 3.x, Docker-compose. Đích: chạy dev trên Mac, deploy trên VPS với multi-container.

## Kiến trúc tổng quan
- **Kiểu:** Modular monolith, nhiều tiến trình (api, celery worker, celery beat, bot), chung codebase & DB/Redis. 
- **Giao tiếp:** FastAPI cung cấp API; Celery hàng đợi tác vụ (collect/process/publish); bot gọi service qua DB; publisher ghi file/XML. 
- **Dữ liệu:** Postgres với bảng đã có (packages, package_sources, raw_articles, processed_articles, user_standards). raw và processed tách biệt, trạng thái processed chỉ: `pending_review`, `approved`, `rejected`, `published`.
- **Logging:** structlog JSON, thêm contextvars: `package_id`, `raw_article_id`, `processed_article_id`, `task_id`.
- **Config:** Pydantic settings, đọc `.env`; khóa API: CLAUDE, PERPLEXITY, GROK, TELEGRAM, webhook CMS, đường dẫn XML output.

## Module & trách nhiệm
- `packages`: schemas, service, router; import Excel Step0; CRUD package_sources; cập nhật tiêu chí (collect_schedule, apply_standards, length_requirement, is_active).
- `collectors`: adapters RSS/Twitter/Bluesky/Newdatas; orchestrator kết hợp nguồn thủ công + AI-discovered; LangGraph workflow (discover_sources → rank_sources → persist_sources) dùng Perplexity/Grok; dedup và lọc 24h; lưu raw_articles.
- `processors`: pipeline Step3 (summarizer → standards_checker → editor → saver) chạy Celery; chọn top 3-4 bài/gói; lưu processed_articles; quản lý trạng thái.
- `bots`: aiogram bot cho manager: pending/approve/reject/edit/stats; whitelist chat id.
- `publishers`: render XML từ Jinja2 template (theo mẫu TTXVN) → ghi file vào thư mục output; webhook stub (TODO khi có endpoint); cập nhật state published.
- `utils`: filter 24h, relevance by keyword, idempotency helpers, error types.
- `core`: config, db, celery_app, logging_config; clients (Perplexity/Grok, Claude), LangGraph flows.

## Luồng nghiệp vụ 6 bước
1. **Step0: Import Excel** (`yeu cau.xlsx`)
   - Endpoint POST `/packages/import-excel?file_path=...` default path provided; đọc bằng openpyxl.
   - Map cột: `Nội dung gói tin` → package.name; `Nội dung` → package.description; upsert theo name; nếu thiếu mô tả => error.
   - Các trường phụ (collect_schedule/apply_standards/length_requirement/is_active) giữ giá trị cũ nếu upsert không cung cấp.
2. **Step1: Thu thập nguồn 24h + AI discovery**
   - Lấy package active, lấy sources thủ công (package_sources.is_active). 
   - LangGraph: node discover (Perplexity/Grok), node rank (score relevance với keywords), node persist (ghi package_sources.discovered_by_ai=true, source_type=ai_discovered, tránh trùng URL). 
   - Collectors theo source_type:
     - rss: feedparser; 
     - twitter: tweepy stub nếu thiếu token (log warning, skip); 
     - bluesky: atproto stub tương tự; 
     - newdatas: placeholder client, trả empty nếu thiếu key.
   - Lọc 24h theo published_at; lọc relevance theo keywords/description; dedup URL (unique index).
   - Lưu `raw_articles` (title, url, raw_content, published_at, source, source_type, package_ids array, metadata JSON).
3. **Step2: Lưu raw** (đã trong Step1): luôn chỉ raw, không lẫn processed.
4. **Step3: AI Processing**
   - Input: raw_articles mới (chưa có processed cho package) hoặc queue theo package.
   - Pipeline:
     1) summarize: Claude Haiku/Sonnet (config chọn); 
     2) standards_check: nếu package.apply_standards true -> dùng user_standards.active; fail => status rejected + reject_reason; 
     3) editor: viết lại 2-3 câu, tôn trọng length_requirement nếu có; 
     4) save: ghi processed_articles với status pending_review, standards flags, length_chars.
   - Chọn top 3-4 bài tốt nhất/package (score by recency + relevance length) để pending_review; còn lại bỏ qua/đánh dấu skipped (không lưu processed) để tránh spam.
   - Celery tasks: `process_package(package_id)`, `process_all_ready_packages` (quét packages active, có raw mới).
5. **Step4: Telegram Review**
   - Bot commands: `/pending`, `/approve <id>`, `/reject <id> <reason>`, `/edit <id> <text>`, `/stats`.
   - Authorization: whitelist chat_ids từ env; nếu không hợp lệ -> từ chối.
   - Approve -> status approved + approved_at; Reject -> status rejected + reason; Edit -> update edited_content, giữ audit fields (updated_at trong DB via onupdate, nếu cần thêm cột audit sau này).
6. **Step5: XML Publish**
   - Chọn processed_articles status approved, chưa published; render Jinja2 template theo mẫu TTXVN (fields: UpdatePlugContent, CelltickParserVersion, BeforeTheClickMessage, RegularBTCMessage, Index, Content, Menu...).
   - Ghi file vào thư mục output (`settings.cms_output_dir`), tên file theo pattern `package_<id>_<YYYYMMDDHHMM>.xml`.
   - Webhook: stub client, nếu cấu hình endpoint sẽ POST file; nếu chưa có, bỏ qua và log TODO.
   - Thành công -> status published + published_at; lỗi -> log + giữ state (retry thủ công/beat task).

## Celery & lịch
- Tasks: `collect_package`, `collect_all_active_packages`, `process_package`, `process_all_ready_packages`, `publish_approved`.
- Beat: cấu hình mặc định chạy `collect_all_active_packages` mỗi 30p, `process_all_ready_packages` mỗi 30p lệch pha, `publish_approved` mỗi 1h (config được).
- Idempotency: lock theo (package_id, task type) bằng Redis setex hoặc DB advisory lock; collectors dedup URL.

## Schema & migration
- Schema hiện đủ; có thể cần thêm trường `updated_at` cho processed_articles? (đang có created/approved/published). Tạm giữ nguyên, dùng commit_on_update trên ORM nếu cần. Không thêm bảng mới ở bước này.

## Ngoại vi & client
- Claude: dùng anthropic SDK, timeout, retry, model từ settings (summary/editor).
- Perplexity/Grok: HTTP client với timeout/retry, schema trả về danh sách URL+title+score.
- LangGraph: graph đơn giản 3 node cho discovery; chạy async trong Step1.
- Telegram: aiogram 3.x, polling hoặc webhook (dev: polling). Bot chạy container riêng hoặc chung worker (khuyến nghị container riêng nhưng tùy VPS).

## Xử lý lỗi & logging
- Exception classes: ValidationError, ExternalAPIError, PersistenceError, DuplicateError.
- Mỗi task bắt lỗi, log context (package_id/raw_article_id/task_id) với structlog; không nuốt lỗi ngầm; Celery retry với backoff cho lỗi tạm thời (HTTP 5xx/timeouts).

## Kiểm thử
- Pytest + pytest-asyncio. 
- Test case chính: import Excel upsert; 24h filter; raw dedup; orchestrator happy path; AI standards skip & reject; top 3-4 selection; bot handlers state update; XML render & publish transition.

## Deploy
- Dev (Mac): `docker compose up postgres redis`, chạy uvicorn + celery local hoặc dùng compose full; mount volume output.
- Prod (VPS): `docker compose -f docker-compose.yml up -d`; env chuẩn; volumes: postgres_data, output xml bind to /var/lib/liveinfo/xml (ví dụ). Healthcheck đã có; cấu hình restart unless-stopped.

