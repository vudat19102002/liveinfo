# UI Vietnamese Localization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Việt hoá toàn bộ text hiển thị trong `src/web/templates/**/*.html` mà không thay đổi bất kỳ logic HTML/Jinja2/HTMX nào.

**Architecture:** Đây là một content-only localization pass trên tầng template. Mọi thay đổi sẽ được giới hạn ở visible copy trong các template UI và ở các test chỉ khi test đang assert exact text cũ. Không đụng router, schema, service, hay wiring HTMX.

**Tech Stack:** FastAPI, Jinja2 templates, TailwindCSS, HTMX, pytest, ruff.

---

## File Map

**Modify templates:**
- `src/web/templates/base.html`
- `src/web/templates/ops/dashboard.html`
- `src/web/templates/reviews/queue.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/policy/workspace.html`
- `src/web/templates/publishes/workspace.html`
- `src/web/templates/partials/ops/*.html`
- `src/web/templates/partials/reviews/*.html`
- `src/web/templates/partials/fields/*.html`
- `src/web/templates/partials/policy/*.html`
- `src/web/templates/partials/publishes/*.html`

**Potential test updates if exact English strings are asserted:**
- `tests/test_ui_ops_dashboard.py`
- `tests/test_ui_reviews_queue.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_policy_workspace.py`
- `tests/test_ui_publishes_workspace.py`

### Task 1: Localize shell, dashboard, and review workspace copy

**Files:**
- Modify: `src/web/templates/base.html`
- Modify: `src/web/templates/ops/dashboard.html`
- Modify: `src/web/templates/partials/ops/health.html`
- Modify: `src/web/templates/partials/ops/top_metrics.html`
- Modify: `src/web/templates/partials/ops/queue_overview.html`
- Modify: `src/web/templates/partials/ops/cost_summary.html`
- Modify: `src/web/templates/reviews/queue.html`
- Modify: `src/web/templates/partials/reviews/list.html`
- Modify: `src/web/templates/partials/reviews/article_card.html`
- Modify: `src/web/templates/partials/reviews/reject_actions.html`
- Modify: `src/web/templates/partials/reviews/reject_form.html`
- Modify: `src/web/templates/partials/reviews/edit_drawer.html`
- Modify: `src/web/templates/partials/reviews/edit_drawer_empty.html`
- Test: `tests/test_ui_ops_dashboard.py`
- Test: `tests/test_ui_reviews_queue.py`

- [ ] **Step 1: Update visible copy in shell/dashboard/reviews templates**

Apply these kinds of text changes without touching structure or attributes:

```html
<!-- base.html -->
<div class="text-sm text-gray-500">Bảng điều khiển vận hành B2B</div>

<!-- ops/dashboard.html -->
<h1 class="text-2xl font-semibold tracking-tight text-gray-950">Ops Dashboard</h1>
<p class="mt-1 max-w-2xl text-sm text-gray-600">
  Theo dõi sức khỏe hệ thống, lưu lượng pipeline, trạng thái hàng đợi và chi phí AI trong một màn hình điều hành tập trung.
</p>

<!-- partials/reviews/edit_drawer_empty.html -->
<div class="text-sm text-gray-500">Chọn một bài viết để chỉnh sửa nội dung.</div>
```

- [ ] **Step 2: Update tests that assert exact rendered copy**

Adjust only string assertions, for example:

```python
assert "Chọn một bài viết để chỉnh sửa nội dung." in body
assert "Hàng đợi duyệt bài" in body or "Moderation Queue" in body
```

- [ ] **Step 3: Run focused UI tests for dashboard and reviews**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py tests/test_ui_reviews_queue.py -q
```

Expected: PASS

### Task 2: Localize Field Setup workspace copy

**Files:**
- Modify: `src/web/templates/fields/setup.html`
- Modify: `src/web/templates/partials/fields/readiness_panel.html`
- Modify: `src/web/templates/partials/fields/sources_table.html`
- Modify: `src/web/templates/partials/fields/source_row.html`
- Modify: `src/web/templates/partials/fields/source_form.html`
- Modify: `src/web/templates/partials/fields/source_form_empty.html`
- Modify: `src/web/templates/partials/fields/slots_table.html`
- Modify: `src/web/templates/partials/fields/slot_row.html`
- Modify: `src/web/templates/partials/fields/slot_form.html`
- Modify: `src/web/templates/partials/fields/slot_form_empty.html`
- Test: `tests/test_ui_field_setup_workspace.py`

- [ ] **Step 1: Localize setup workspace labels, descriptions, placeholders, and empty-state copy**

Keep terms like `Field`, `Source`, `Slot`, `Policy` intact where they are domain-specific:

```html
<h1 class="text-2xl font-semibold tracking-tight text-gray-950">Thiết lập Field</h1>
<p class="mt-1 text-sm text-gray-600">Quản lý Readiness, Nguồn (Source) và các Mốc lịch (Schedule Slot) cho Field này.</p>
<input type="text" placeholder="Nhập tên Nguồn" />
<button type="button">+ Thêm Nguồn</button>
<button type="button">+ Thêm Mốc lịch</button>
```

- [ ] **Step 2: Update test expectations for localized setup copy**

```python
assert "Thiết lập Field" in body
assert "+ Thêm Nguồn" in body
assert "+ Thêm Mốc lịch" in body
```

- [ ] **Step 3: Run focused Field Setup UI tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

Expected: PASS

### Task 3: Localize Policy Engine workspace copy

**Files:**
- Modify: `src/web/templates/policy/workspace.html`
- Modify: `src/web/templates/partials/policy/snapshot.html`
- Modify: `src/web/templates/partials/policy/content_filters_section.html`
- Modify: `src/web/templates/partials/policy/content_filter_row.html`
- Modify: `src/web/templates/partials/policy/content_filter_form.html`
- Modify: `src/web/templates/partials/policy/content_filter_form_empty.html`
- Modify: `src/web/templates/partials/policy/priority_rules_section.html`
- Modify: `src/web/templates/partials/policy/priority_rule_row.html`
- Modify: `src/web/templates/partials/policy/priority_rule_form.html`
- Modify: `src/web/templates/partials/policy/priority_rule_form_empty.html`
- Modify: `src/web/templates/partials/policy/editorial_rules_section.html`
- Modify: `src/web/templates/partials/policy/editorial_rule_row.html`
- Modify: `src/web/templates/partials/policy/editorial_rule_form.html`
- Modify: `src/web/templates/partials/policy/editorial_rule_form_empty.html`
- Test: `tests/test_ui_policy_workspace.py`

- [ ] **Step 1: Localize Policy workspace copy while preserving Rule terminology**

```html
<h1 class="text-2xl font-semibold tracking-tight text-gray-950">Policy Engine</h1>
<p class="mt-1 text-sm text-gray-600">Quản lý Policy, Rule và Prompt biên tập cho Field này.</p>
<h2 class="text-base font-semibold text-gray-950">Content Filters</h2>
<button type="button">+ Thêm Rule</button>
<button type="button">Sửa</button>
<button type="button">Hủy</button>
```

- [ ] **Step 2: Update Policy UI test strings if needed**

```python
assert "Policy Engine" in body
assert "Content Filters" in body
assert "+ Thêm Rule" in body
```

- [ ] **Step 3: Run focused Policy UI tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected: PASS

### Task 4: Localize Publish workspace copy

**Files:**
- Modify: `src/web/templates/publishes/workspace.html`
- Modify: `src/web/templates/partials/publishes/groups_section.html`
- Modify: `src/web/templates/partials/publishes/field_group.html`
- Modify: `src/web/templates/partials/publishes/feedback.html`
- Test: `tests/test_ui_publishes_workspace.py`

- [ ] **Step 1: Localize Publish workspace copy and keep `Field`/`XML` terminology intact**

```html
<h1 class="text-2xl font-semibold tracking-tight text-gray-950">Khu vực Xuất bản</h1>
<p class="mt-1 max-w-3xl text-sm text-gray-600">
  Kích hoạt luồng sinh XML cho các bài viết đã duyệt, được nhóm theo từng Field để vận hành chính xác hơn.
</p>
<span>Xuất bản Field này</span>
<h2 class="text-2xl font-semibold tracking-tight text-gray-950">Không còn bài nào chờ xuất bản</h2>
```

- [ ] **Step 2: Update publish UI test expectations if they depend on exact text**

```python
assert "Khu vực Xuất bản" in body
assert "Xuất bản Field này" in body
assert "Không còn bài nào chờ xuất bản" in body
```

- [ ] **Step 3: Run focused Publish UI tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_publishes_workspace.py -q
```

Expected: PASS

### Task 5: Full verification and repo hygiene

**Files:**
- Verify: `src/web/templates/**/*.html`
- Verify: `tests/test_ui_*.py`

- [ ] **Step 1: Run all UI-focused tests together**

Run:

```bash
.venv/bin/python -m pytest \
  tests/test_ui_ops_dashboard.py \
  tests/test_ui_reviews_queue.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_ui_policy_workspace.py \
  tests/test_ui_publishes_workspace.py -q
```

Expected: PASS

- [ ] **Step 2: Run full regression suite**

Run:

```bash
.venv/bin/python -m pytest -q
```

Expected: PASS

- [ ] **Step 3: Repo hygiene cleanup**

Run:

```bash
find src tests -type d -name '__pycache__' -prune -exec rm -rf {} +
```

Expected: no output

- [ ] **Step 4: Post-clean verification**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py tests/test_ui_reviews_queue.py tests/test_ui_field_setup_workspace.py tests/test_ui_policy_workspace.py tests/test_ui_publishes_workspace.py -q
```

Expected: PASS
