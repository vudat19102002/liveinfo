# LiveInfo UI/UX Design & Implementation Guidelines

> **FOR AI AGENTS (CODEX / COPILOT):** This is the strict constitution for building the Web UI of the LiveInfo project. You MUST adhere to every rule in this document when generating UI code. Do not hallucinate external frontend frameworks.

## 1. Tech Stack (Strictly Enforced)

- **Backend/Routing:** FastAPI (Python).
- **Templating Engine:** Jinja2.
- **Styling:** TailwindCSS (via CDN for now, strictly utility-first).
- **Interactivity/AJAX:** HTMX (`hx-get`, `hx-post`, `hx-target`, `hx-swap`).
- **Icons:** Heroicons or SVG directly embedded.

**CRITICAL BANS:**
- **DO NOT** use React, Vue, Svelte, or Next.js.
- **DO NOT** write custom Vanilla JavaScript unless absolutely necessary for simple UI toggles (e.g., closing a modal). Rely on HTMX for server communication.
- **DO NOT** create custom `.css` files. 100% of styling MUST be done using Tailwind utility classes in the HTML.

## 2. Design Language & Philosophy

LiveInfo is a **B2B SaaS / Enterprise Control Plane**. The design must reflect this:

- **Clean & Data-Dense:** Prioritize screen real estate for data (Tables, Queues, Forms). Avoid oversized padding or unnecessary whitespace.
- **Minimalist Aesthetics:** Use a light, neutral color palette (e.g., Tailwind's `bg-gray-50`, `bg-white`, `border-gray-200`).
- **Typography:** Use sans-serif fonts. Ensure text contrast is high. Use `text-sm` for most table data to keep it compact.

### Semantic Color Coding
You MUST use the following color associations for statuses across the entire app:
- **🟢 Green (`green-100` bg, `green-800` text):** Positive states (`active`, `approved`, `published`, `ready`).
- **🟡 Yellow/Orange (`yellow-100` bg, `yellow-800` text):** Warning or waiting states (`paused`, `pending_review`, `soft_warning`).
- **🔴 Red (`red-100` bg, `red-800` text):** Negative or blocked states (`rejected`, `hard_block`, `not_ready`, `inactive`).
- **⚪ Gray (`gray-100` bg, `gray-800` text):** Neutral states (`draft`, `not_attempted`).

## 3. UI Component Architecture (Jinja2)

Even though we don't use React, we MUST build UI in a component-driven way using Jinja2 features:

1. **Base Layout:** Use `{% extends "base.html" %}` for all pages. The base layout must contain the Navigation bar and load the Tailwind/HTMX scripts.
2. **Reusable Snippets:** Use `{% include "components/..." %}` for shared UI parts (e.g., a standard form input, a status badge).
3. **HTMX Partials:** When responding to an HTMX request (e.g., approving an article), return ONLY the HTML partial needed to update the DOM, not the entire page. Place these partials in a `templates/partials/` directory.

## 4. Key Workspaces to Build

### A. Ops Dashboard (`/ui/` or `/ui/ops`)
- The landing page. Display high-level metrics (Total fields, pending reviews, published articles).
- Show cost summaries and system health.
- **APIs:** `/ops/dashboard`, `/ops/queue-overview`.

### B. Moderation Queue (`/ui/reviews`)
- A 2-column or list-view layout showing articles in `pending_review`.
- Display the AI-generated `summary` and `edited_content` clearly.
- Include action buttons (Approve, Reject, Edit).
- **HTMX Action:** Clicking "Approve" should send `hx-post="/reviews/{id}/approve"` and visually remove the item from the queue instantly (`hx-swap="outerHTML"`, `hx-target="closest .article-card"`).

### C. Field Setup Workspace (`/ui/fields/{id}/setup`)
- A settings dashboard for a specific Field.
- Show the **Readiness Panel** prominently at the top (listing blockers/warnings).
- Sections for managing:
  1. Field Sources (List + Add Form).
  2. Schedule Slots (List + Add Form).

### D. Policy Engine Workspace (`/ui/fields/{id}/policy`)
- Interface to manage LLM rules without editing YAML.
- Sections: Content Filters (Hard block/Warning), Priority Rules, Editorial Rules.
- Forms must support inputting `instruction_text`, `examples_positive`, etc.

### E. Publish Workspace (`/ui/publishes`)
- List `approved` articles waiting to be published.
- Include a button to manually trigger publish (`hx-post="/publishes/{field_id}/run"`).

## 5. Agent Workflow for UI Tasks

When instructed to build a UI feature, follow these steps sequentially:
1. **Identify the API:** Ensure the FastAPI backend route exists to serve the data or handle the action.
2. **Build the Jinja2 Template:** Create the HTML structure using Tailwind.
3. **Wire HTMX:** Add `hx-*` attributes for dynamic actions.
4. **Update FastAPI Router:** Add a route in `src/web/ui_router.py` that returns a `TemplateResponse` mapping to the newly created HTML.
