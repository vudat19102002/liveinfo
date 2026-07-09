# Content Normalization Quality Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop CSS, `@font-face`, and other HTML boilerplate from reaching AI processing and manager-facing review queues while preserving the working collect -> process -> publish flow.

**Architecture:** Clean noisy HTML at acquisition time, then make the processor consume `normalized_text` first and skip obviously boilerplate-dominant content before any summary/editorial AI calls. This keeps the fix rooted at the source while adding a runtime guardrail.

**Tech Stack:** Python 3.11, Celery, SQLAlchemy async ORM, lxml, pytest

---

## File Map

- Modify: `src/acquisition/normalizer.py`
  - Add content-aware HTML extraction helpers.
  - Remove non-content nodes before extracting text.
  - Prefer article-like containers before generic fallback.
- Modify: `src/processors/pipeline.py`
  - Prefer `normalized_text` / `raw_text` over `raw_content`.
  - Add boilerplate detection heuristic and skip logic before AI stages.
- Modify: `tests/test_acquisition.py`
  - Add regression coverage for style/script/Kabala-like noisy pages.
- Modify: `tests/test_processors.py`
  - Add regression coverage for cleaned-field preference and boilerplate skip behavior.

### Task 1: Harden HTML normalization at acquisition time

**Files:**
- Modify: `src/acquisition/normalizer.py`
- Test: `tests/test_acquisition.py`

- [ ] **Step 1: Write the failing acquisition tests**

Add these tests near the existing `normalize_html_to_text` coverage in `tests/test_acquisition.py`:

```python
def test_normalize_html_to_text_ignores_style_and_script_blocks() -> None:
    html = """
        <html>
            <head>
                <style>@font-face { font-family: Roboto; }</style>
                <script>window.__BOOTSTRAP__ = true;</script>
            </head>
            <body>
                <article>
                    <h1>Tieu de</h1>
                    <p>Noi dung thuc te</p>
                </article>
            </body>
        </html>
    """

    text = normalize_html_to_text(html)

    assert text == "Tieu de\nNoi dung thuc te"


def test_normalize_html_to_text_prefers_article_container_over_page_boilerplate() -> None:
    html = """
        <html>
            <head>
                <style>
                    @font-face { font-family: Roboto; unicode-range: U+0000-00FF; }
                </style>
            </head>
            <body>
                <div class="site-shell">Trang chu | Chuyen muc | Dang nhap</div>
                <main>
                    <article>
                        <h1>Tu vi tuoi Than ngay 07/04/2026</h1>
                        <p>Cong viec tien trien on dinh.</p>
                        <p>Tai loc giu o muc can bang.</p>
                    </article>
                </main>
            </body>
        </html>
    """

    text = normalize_html_to_text(html)

    assert text == (
        "Tu vi tuoi Than ngay 07/04/2026\n"
        "Cong viec tien trien on dinh.\n"
        "Tai loc giu o muc can bang."
    )
```

- [ ] **Step 2: Run the acquisition tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest \
  tests/test_acquisition.py::test_normalize_html_to_text_ignores_style_and_script_blocks \
  tests/test_acquisition.py::test_normalize_html_to_text_prefers_article_container_over_page_boilerplate -q
```

Expected: both tests fail because `normalize_html_to_text()` still pulls boilerplate text into the output.

- [ ] **Step 3: Implement the minimal normalizer upgrade**

Update `src/acquisition/normalizer.py` with focused helpers like this:

```python
_NON_CONTENT_TAGS = {"head", "style", "script", "noscript", "template", "svg", "canvas"}
_PREFERRED_CONTAINER_XPATHS = (
    "//article",
    "//main",
    "//*[contains(@class, 'entry-content')]",
    "//*[contains(@class, 'post-content')]",
    "//*[contains(@class, 'article-content')]",
    "//*[contains(@class, 'post-body')]",
    "//*[contains(@class, 'article-body')]",
    "//*[contains(@class, 'content')]",
)


def _strip_non_content_nodes(root) -> None:
    for xpath in [
        "//head",
        "//style",
        "//script",
        "//noscript",
        "//template",
        "//svg",
        "//canvas",
    ]:
        for node in root.xpath(xpath):
            parent = node.getparent()
            if parent is not None:
                parent.remove(node)


def _score_candidate_container(node) -> tuple[int, int]:
    text = _collapse_text(node.text_content())
    usable_length = len(text)
    block_count = sum(1 for child in node.iterdescendants() if getattr(child, "tag", None) in _BLOCK_TAGS)
    return usable_length, block_count


def _pick_best_content_node(root):
    candidates = []
    for xpath in _PREFERRED_CONTAINER_XPATHS:
        candidates.extend(root.xpath(xpath))
    if not candidates:
        return root
    return max(candidates, key=_score_candidate_container)
```

Then make `normalize_html_to_text()` do this in order:

```python
candidate = raw_html.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
root = lxml_html.fromstring(candidate)
_strip_non_content_nodes(root)
content_root = _pick_best_content_node(root)
lines = _collect_block_text(content_root)
if not lines:
    lines = [_collapse_text(content_root.text_content())]
```

Keep the existing parser fallback that returns collapsed plain text when HTML parsing fails.

- [ ] **Step 4: Run the acquisition tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest \
  tests/test_acquisition.py::test_normalize_html_to_text_ignores_style_and_script_blocks \
  tests/test_acquisition.py::test_normalize_html_to_text_prefers_article_container_over_page_boilerplate -q
```

Expected: `2 passed`.

- [ ] **Step 5: Commit the acquisition cleanup checkpoint**

```bash
git add src/acquisition/normalizer.py tests/test_acquisition.py
git commit -m "fix: clean html boilerplate during acquisition"
```

### Task 2: Make processing prefer cleaned text and skip boilerplate-dominant content

**Files:**
- Modify: `src/processors/pipeline.py`
- Test: `tests/test_processors.py`

- [ ] **Step 1: Write the failing processor tests**

Add these tests in `tests/test_processors.py` near the existing HTML normalization test:

```python
@pytest.mark.asyncio
async def test_process_package_prefers_normalized_text_over_raw_content(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Normalized wins",
            url="https://example.com/normalized-wins",
            raw_content="@font-face { font-family: Roboto; } body { color: red; }",
            raw_text="@font-face { font-family: Roboto; } body { color: red; }",
            normalized_text="Noi dung da duoc lam sach",
            published_at=now - timedelta(minutes=30),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = RecordingClaudeClient()
    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result["saved"] == 1
    assert client.summarize_content == ["Noi dung da duoc lam sach"]
    assert client.edit_content == ["Noi dung da duoc lam sach"]


@pytest.mark.asyncio
async def test_process_package_skips_boilerplate_dominant_content_before_ai(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Noisy article",
            url="https://example.com/noisy-article",
            raw_content="@font-face { font-family: Roboto; unicode-range: U+0000-00FF; }",
            raw_text="@font-face { font-family: Roboto; unicode-range: U+0000-00FF; }",
            normalized_text="@font-face { font-family: Roboto; unicode-range: U+0000-00FF; }",
            published_at=now - timedelta(minutes=30),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = RecordingClaudeClient()
    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 1}
    assert client.summarize_content == []
    assert client.edit_content == []
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert processed == []
```

- [ ] **Step 2: Run the processor tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest \
  tests/test_processors.py::test_process_package_prefers_normalized_text_over_raw_content \
  tests/test_processors.py::test_process_package_skips_boilerplate_dominant_content_before_ai -q
```

Expected: failures showing the processor still reads `raw_content` first and still sends boilerplate content into the AI path.

- [ ] **Step 3: Implement the processor input preference and noise guardrail**

Update `src/processors/pipeline.py` with small focused helpers near `_normalize_article_text()`:

```python
_BOILERPLATE_MARKERS = (
    "@font-face",
    "font-family",
    "unicode-range",
    "font-display",
    "src:url(",
)


def _preferred_article_content(raw_article: RawArticle) -> str:
    return (
        (raw_article.normalized_text or "").strip()
        or (raw_article.raw_text or "").strip()
        or (raw_article.raw_content or "").strip()
    )


def _looks_like_boilerplate(text: str) -> bool:
    lowered = text.lower()
    marker_hits = sum(1 for marker in _BOILERPLATE_MARKERS if marker in lowered)
    punctuation = sum(1 for char in text if char in "{};:@()[]")
    words = [word for word in text.split() if any(ch.isalpha() for ch in word)]
    return marker_hits >= 2 or (punctuation > max(len(words), 20) and marker_hits >= 1)
```

Then update the main processing loop to use the cleaner source and skip noisy content before filter/summary stages:

```python
source_content = _preferred_article_content(raw_article)
cleaned_content = _normalize_article_text(source_content)
if not cleaned_content or _looks_like_boilerplate(cleaned_content):
    skipped_count += 1
    continue
```

Also update the later fallback for selected candidates:

```python
cleaned_content = normalized_contents.get(
    raw_article.id,
    _normalize_article_text(_preferred_article_content(raw_article)),
)
```

- [ ] **Step 4: Run the processor tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest \
  tests/test_processors.py::test_process_package_prefers_normalized_text_over_raw_content \
  tests/test_processors.py::test_process_package_skips_boilerplate_dominant_content_before_ai -q
```

Expected: `2 passed`.

- [ ] **Step 5: Commit the processor guardrail checkpoint**

```bash
git add src/processors/pipeline.py tests/test_processors.py
git commit -m "fix: skip boilerplate-dominant processor inputs"
```

### Task 3: Run the targeted suite, then re-verify with field 40 real data

**Files:**
- Modify: `tests/test_acquisition.py`
- Modify: `tests/test_processors.py`
- Verify runtime against `src/acquisition/normalizer.py` and `src/processors/pipeline.py`

- [ ] **Step 1: Run the focused regression suite**

Run:

```bash
.venv/bin/python -m pytest tests/test_acquisition.py tests/test_processors.py -q
```

Expected: all acquisition and processor tests pass.

- [ ] **Step 2: Run lint on touched files**

Run:

```bash
.venv/bin/ruff check src/acquisition/normalizer.py src/processors/pipeline.py tests/test_acquisition.py tests/test_processors.py
```

Expected: `All checks passed!`

- [ ] **Step 3: Rebuild runtime services**

Run:

```bash
docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot
```

Expected: `app`, `celery-worker`, `celery-beat`, and `telegram-bot` restart on the new code.

- [ ] **Step 4: Trigger one fresh collect-and-process automation run**

Run:

```bash
docker exec liveinfo-app python3 -c "from src.automation.tasks import collect_and_process_active_packages; r = collect_and_process_active_packages.delay(); print(r.id)"
docker logs --since=3m liveinfo-celery-worker | tail -n 200
```

Expected worker evidence:
- the automation task is received
- article fetches succeed
- the task finishes without crashing
- newly processed clean articles go to `pending_review`
- obviously noisy rows are skipped instead of consuming summary/editorial stages

- [ ] **Step 5: Verify field 40 queue quality improved**

Run:

```bash
curl -s "http://localhost:8000/reviews/pending?field_id=40" | python3 -m json.tool
curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool
```

Expected:
- new field 40 `pending_review` items no longer show CSS or `@font-face` text in `summary` / `edited_content`
- field 40 cost growth reflects only content that actually passed the boilerplate guardrail

- [ ] **Step 6: Commit the verified batch**

```bash
git add src/acquisition/normalizer.py src/processors/pipeline.py tests/test_acquisition.py tests/test_processors.py
git commit -m "fix: clean collected article content before review"
```
