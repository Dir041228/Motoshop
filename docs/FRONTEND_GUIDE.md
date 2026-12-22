# Frontend Guide

How to build and extend the MotoShop interface: design tokens, component library,
vanilla JS hooks, and the local Tailwind workflow. Backend data contracts live in
[`BACKEND_INTEGRATION.md`](BACKEND_INTEGRATION.md).

Everything here is **offline-first**: no CDN, no web fonts, no icon font, no framework,
no remote images. Only files under `static/` are used (icon files in `static/icons/`
are inlined into the HTML server-side by the `{% icon %}` tag).

---

## 1. Files the frontend developer owns

| Path | Contents |
| --- | --- |
| `templates/base.html` | Document shell, skip link, sidebar + topbar + main + footer, `#toast-container`, `{% block modals %}` |
| `templates/components/` | `sidebar.html`, `topbar.html`, `stat_card.html`, `status_badge.html`, `button.html`, `form_field.html`, `modal.html`, `table.html`, `pagination.html`, `empty_state.html` |
| `apps/<module>/templates/<module>/` | Page templates + modal bodies (`partials/`) |
| `static/css/input.css` | Tailwind source: theme tokens + component classes |
| `static/css/output.css` | Compiled output — **generated, commit it, never hand-edit** |
| `static/js/main.js` | All client-side behaviour (vanilla IIFE) |
| `static/icons/` | Icon library: 62 Lucide SVG files (`<name>.svg`), `README.md`, `LICENSE-lucide.txt` |
| `static/images/`, `static/fonts/` | Local images / reserved for fonts |
| `apps/core/templatetags/ui_tags.py` | `{% icon %}` tag that reads and inlines `static/icons/<name>.svg` |
| `theme/` | Design reference material |

Backend partner owns `config/`, app `views.py` / `urls.py`, and the future models,
forms, services. See §9 for the boundary.

---

## 2. Tailwind CSS workflow

Tailwind v4 is configured **in CSS** (`static/css/input.css`), not in a JS config file.

```css
@import "tailwindcss" source(none);
@source "../../templates";
@source "../../apps";
@source "../js";
```

```powershell
npm run build:css     # one-off minified build -> static/css/output.css
npm run watch:css     # rebuild on save while developing
```

Rules:

1. **Rebuild after every template change that introduces a Tailwind class** not already
   used somewhere in the project. `output.css` is committed and is the only stylesheet loaded.
2. **Class names must be literal.** Tailwind cannot see classes assembled at runtime in
   JavaScript (e.g. `"bg-" + tone + "-50"`) or interpolated in Python. For dynamic tones,
   use `{% if %}` branches with literal classes in templates (as in `stat_card.html`) or
   put the rule in `@layer components` in `input.css` (as with `.btn-primary`, `.badge-*`).
   `main.js` only toggles classes that already exist literally in the templates/JS.
3. Use `style="width: {{ value }}%"` / `height: …%` for data-driven chart bar sizes — never
   Tailwind classes for arbitrary numeric values.
4. Always include the `--minify` build (`npm run build:css`) in what you commit.

### Theme tokens (`@theme` in `input.css`)

| Token | Value / use |
| --- | --- |
| `brand-50 … brand-950` | Motorcycle orange accent. `brand-500` (`#f97316`) is the primary action colour; `brand-600` hover. |
| `ink-50 … ink-950` | Dark charcoal surfaces. `ink-900` (`#1a1c21`) sidebar, `ink-950` backdrop/strong dark. |
| `canvas` | `#f3f4f6` — light gray app background (`bg-canvas`). |
| `shadow-card` | Soft card elevation (`shadow-card`). |
| `shadow-sidebar` | Sidebar edge shadow. |
| `animate-fade-in` / `animate-modal-in` / `animate-toast-in` | Entrance animations with keyframes defined in `@theme`. |
| `font-sans` / `font-mono` | Local system stacks only (Segoe UI + fallbacks; Cascadia/Consolas mono). |

Tailwind's default palette (`slate`, `emerald`, `amber`, `rose`, `sky`, `violet`) is used
for neutral text/borders and semantic states.

### Component classes (`@layer components`)

Prefer these over repeating long utility chains:

| Group | Classes |
| --- | --- |
| Cards | `.card`, `.card-header`, `.card-body`, `.card-footer`, `.card-title`, `.card-subtitle` |
| Buttons | `.btn` + variant `.btn-primary` \| `.btn-secondary` \| `.btn-ghost` \| `.btn-danger` \| `.btn-danger-soft` \| `.btn-dark` + size `.btn-sm` \| `.btn-md` \| `.btn-lg` \| `.btn-icon` \| `.btn-icon-sm` |
| Badges | `.badge` + `.badge-success` \| `.badge-warning` \| `.badge-danger` \| `.badge-info` \| `.badge-brand` \| `.badge-neutral`, optional `.badge-sm` |
| Forms | `.form-label`, `.form-input`, `.form-select`, `.form-textarea`, `.form-input-error`, `.form-help`, `.form-error` |
| Tables | `.data-table` (styles `thead th`, `tbody td`, hover, last-row border; first/last cell padding `pl-6`/`pr-6`) |
| Navigation | `.nav-link`, `.nav-link-active`, `.nav-section-label` |

Example: `<button class="btn btn-primary btn-md">…</button>` or
`<a class="btn btn-secondary btn-sm">…</a>`.

---

## 3. Template components

All components are included from other templates; load `{% load ui_tags %}` only in the
template that calls `{% icon %}` (each component loads it itself).

> **`only` keyword:** pass `only` in `{% include %}` so the component receives exactly the
> parameters you list and cannot accidentally depend on page context — **except** when
> including `modal.html` with `body_template`, because the nested partial needs the page
> context (see §4).

### 3.1 `stat_card.html`

```django
{% include "components/stat_card.html" with label="Today's Sales" value="$1,284.50" icon="wallet" tone="brand" trend="+12.4%" trend_direction="up" hint="Compared with yesterday" only %}
```

| Param | Values |
| --- | --- |
| `label`, `value` | Display strings (already formatted by the view) |
| `icon` | Any file name in `static/icons/` without `.svg` (e.g. `"wallet"`, `"triangle-alert"`) |
| `tone` | `brand`, `emerald`, `amber`, `sky`, `rose`, `slate` (icon tile colour) |
| `trend`, `hint` | Optional strings; omit to hide |
| `trend_direction` | `up`, `down`, `warning`, `neutral` |

Views usually pass a list `stats` of dicts with these keys and loop over it.

### 3.2 `status_badge.html`

```django
{% include "components/status_badge.html" with label="Paid" variant="success" dot=True only %}
{% include "components/status_badge.html" with label="Sample data" variant="neutral" size="sm" only %}
```

| Param | Values |
| --- | --- |
| `label` | Text |
| `variant` | `success`, `warning`, `danger`, `info`, `brand`, `neutral` (default) |
| `dot`, `icon` | `dot=True` prepends a coloured dot; `icon="name"` shows an inline icon instead |
| `size` | omit for default, `"sm"` for compact |

### 3.3 `button.html`

```django
{% include "components/button.html" with label="Add Product" icon="plus" variant="primary" size="md" data_modal_open="product-modal" only %}
{% include "components/button.html" with label="Export CSV" icon="download" variant="secondary" size="md" data_demo_toast="Preview only — exporting CSV will be connected by the backend." only %}
{% include "components/button.html" with href="/inventory/" label="View all" icon_right="arrow-right" variant="secondary" size="sm" only %}
{% include "components/button.html" with label="Close" aria_label="Close dialog" icon="x" icon_only=True size="sm" variant="ghost" only %}
```

- With `href` → renders `<a>`; without → renders `<button>`.
- Params: `label`, `href`, `type`, `variant` (`primary|secondary|ghost|danger|danger-soft|dark`),
  `size` (`sm|md|lg`), `icon`, `icon_right`, `icon_class`, `icon_only`, `id`, `name`, `value`,
  `title`, `aria_label`, `disabled`, `data_modal_open`, `data_modal_title`, `data_demo_toast`,
  `extra_class`.
- For buttons inside a `<form>` or using other attributes, write the `<button class="btn …">` directly.

### 3.4 `form_field.html`

**Static mode** (frontend/placeholder) — full control from the template:

```django
{% include "components/form_field.html" with name="q" label="Search products" type="search" icon="search" value=filters.q placeholder="Search by name or SKU…" autocomplete="off" only %}

{% include "components/form_field.html" with name="category" label="Category" type="select" options=category_filter_options selected_value=filters.category only %}

{% include "components/form_field.html" with name="price" label="Selling price" type="number" prefix="$" placeholder="0.00" step="0.01" min_value="0" required=True only %}
```

| Param | Notes |
| --- | --- |
| `name`, `label`, `id` | `id` defaults to `name`; labels are linked with `for` |
| `type` | `text` (default), `email`, `tel`, `number`, `date`, `search`, `password`, `select`, `textarea` |
| `value` | Initial value (text input / textarea) |
| `options`, `selected_value` | For `select`: list of `{"value", "label"}` |
| `placeholder`, `hint`, `error` | `error` replaces `hint` and adds `.form-input-error` |
| `required`, `disabled`, `readonly` | Booleans |
| `icon` / `prefix` / `suffix` | Leading icon or text, trailing text (adds padding automatically) |
| `min_value`, `max_value`, `step`, `maxlength`, `autocomplete`, `rows` | HTML attributes |
| `input_class`, `wrapper_class` | Extra classes |

**BoundField mode** (backend forms):

```django
{% include "components/form_field.html" with field=form.name only %}
```

Renders the label, widget, `help_text` and per-field errors. Give widgets the right class
in `forms.py`, e.g. `widget=forms.TextInput(attrs={"class": "form-input"})`
(`form-select` for `Select`, `form-textarea` for `Textarea`).

> In static mode errors are passed as a plain string per field. When you need per-field
> errors from a Django form, switch to BoundField mode — this is the intended bridge.

### 3.5 `modal.html`

Accessible dialog: `role="dialog"`, `aria-modal`, labelled title, backdrop click to close,
Escape to close, Tab focus trap, focus restore, body scroll lock.

**Simple message / confirm dialog** (pass `only`):

```django
{% include "components/modal.html" with modal_id="delete-modal" title="Delete Product?" message="This will permanently remove the product from the inventory. This action cannot be undone." icon="trash-2" tone="danger" size="sm" confirm_label="Delete Product" confirm_variant="danger" confirm_icon="trash-2" confirm_toast="Preview only — deleting products will be enabled when the backend is connected." only %}
```

**Rich dialog with a form partial** — **do NOT pass `only`** (the partial needs the page context):

```django
{% include "components/modal.html" with modal_id="product-modal" title="Add Product" subtitle="Register a new item in the shop catalog." icon="package-plus" tone="brand" size="lg" body_template="inventory/partials/product_form.html" confirm_label="Save Product" confirm_form="product-form" confirm_icon="save" %}
```

| Param | Notes |
| --- | --- |
| `modal_id` | **Required**, unique per page; triggers use `data-modal-open="<id>"` |
| `title`, `subtitle`, `icon` | Header content; `icon` is optional |
| `tone` | `brand` (default), `danger`, `warning`, `success` — colours the header icon tile |
| `size` | `sm` (`max-w-md`), `md` (`max-w-lg`, default), `lg` (`max-w-2xl`), `xl` (`max-w-4xl`) |
| `message` | Plain-text body for simple dialogs |
| `body_template` | Template path rendered as the body (form partial) |
| `hide_footer`, `hide_cancel` | Booleans |
| `cancel_label` | Defaults to `Cancel` |
| `confirm_label`, `confirm_variant`, `confirm_icon` | Footer primary action |
| `confirm_form` | Renders `<button type="submit" form="<id>">` so the footer submits the body's form |
| `confirm_href` | Renders an `<a>` instead (navigation) |
| `confirm_toast` | Demo only: confirm button closes the modal and raises this toast |

Include modals inside `{% block modals %}` in the page template (see `base.html`).

Trigger attributes: `data-modal-open="product-modal"`, optional `data-modal-title="Edit Product"`
(overrides the title while open and restores it on close), optional `data-modal-autofocus`
on an element inside the body to choose initial focus.

### 3.6 `table.html` (generic table)

```django
{% include "components/table.html" with columns=recent_transactions.columns rows=recent_transactions.rows empty_message=recent_transactions.empty_message only %}
```

```python
recent_transactions = {
    "columns": [{"label": "Receipt"}, {"label": "Amount", "align": "right"}],  # align: right|center|left
    "rows": [
        {"cells": [
            {"text": "TX-2026-0086", "class": "font-mono text-xs font-semibold text-slate-900"},
            {"text": "$83.48", "align": "right", "class": "font-semibold tabular-nums text-slate-900"},
            {"badge": "Paid", "badge_variant": "success", "badge_dot": True},
        ]},
    ],
    "empty_message": "No transactions recorded yet today.",
}
```

A cell renders `components/status_badge.html` when it has a `badge` key, otherwise its
`text`. `class` is appended to the `<td>`.

For rich rows (product thumbnails, row action buttons, custom cells) write a semantic
table manually with `class="data-table"` inside `<div class="overflow-x-auto">` and use
`status_badge.html` / `icon` in cells — the shared look comes from `.data-table` CSS.
Examples: `apps/inventory/templates/inventory/index.html`, `apps/sales/templates/sales/index.html`.

### 3.7 `pagination.html`

```django
{% include "components/pagination.html" with summary=pagination.summary current=pagination.current pages=pagination.pages previous_url=pagination.previous_url next_url=pagination.next_url only %}
```

- `pages`: list of page numbers and the string `"ellipsis"`, e.g. `[1, 2, 3, "ellipsis", 31]`.
- `previous_url` / `next_url`: empty string/falsy disables the arrow.
- Page number links are generated as `?page=<n>`; if other filters are active, the view
  should keep the summary in sync (and may extend the component to accept a query prefix).

### 3.8 `empty_state.html`

```django
{% include "components/empty_state.html" with icon="package" title="No products found" description="Try a different search term or add your first product." only %}
```

For empty table bodies use it inside the `{% empty %}` row as done in the inventory table.

### 3.9 `icon` tag

```django
{% load ui_tags %}
{% icon "shopping-cart" "h-5 w-5" %}
```

Second argument = CSS classes (defaults to `h-5 w-5`). Unknown names render nothing.

**How icons work:** every icon is a real SVG file in `static/icons/<name>.svg`
(official Lucide icons, saved from `lucide-static` v1.95.0). The tag reads the file,
strips the outer `<svg>` wrapper and license comment, and inlines the inner shapes in a
new `<svg>` with `stroke="currentColor"`, your classes and a `1.75` stroke width. Because
the icon is inlined, it inherits the text colour of its surroundings (`text-sky-600`,
`text-white`, …) and needs no icon font, sprite or network request.

**To add a new icon:**

1. Download the SVG (e.g. from <https://lucide.dev/icons>) and save it as
   `static/icons/<name>.svg` — lowercase, hyphenated name, 24×24 `viewBox`, stroke-based.
2. Use it anywhere: `{% icon "<name>" "h-4 w-4" %}`.

There is no Python list to edit: the folder *is* the library, and files are read on each
render, so adding or replacing an SVG takes effect immediately. The full list of available
names is simply the files in `static/icons/` (see also `static/icons/README.md`).

> The toast glyphs in `static/js/main.js` (info, success, warning, danger, close) are tiny
> inline strings because each toast needs its own colour; they use the same shapes as
> `static/icons/{info,circle-check,triangle-alert,circle-alert,x}.svg`.

### 3.10 Global chrome

`sidebar.html` and `topbar.html` are included once in `base.html`; pages do not include
them. Each view supplies `page_title` and `page_subtitle` (used by the topbar and the
`<title>` block). The active sidebar entry is computed from
`request.resolver_match.namespace`, so every page must be routed under its app's namespace
(`dashboard`, `inventory`, `cashier`, `sales`, `reports`, `settings`).

---

## 4. JavaScript hooks (`static/js/main.js`)

One IIFE, no dependencies, no build step. Attach nothing inline — use these attributes:

| Hook | Element | Behaviour |
| --- | --- | --- |
| `data-sidebar-toggle` | button in topbar | Opens/closes the off-canvas sidebar below `lg` (1024px); `aria-expanded` updated |
| `data-sidebar-close` | sidebar close button, overlay | Closes the drawer |
| `data-sidebar-link` | sidebar links | Closes the drawer after navigating on small screens |
| `data-modal` | root of `modal.html` | Marks a dialog root |
| `data-modal-open="<id>"` | any clickable | Opens the dialog with that id; supports `data-modal-title="Override"` |
| `data-modal-close` | any clickable | Closes the nearest dialog |
| `data-modal-backdrop` | backdrop / scroll area | Clicking it closes the dialog |
| `data-modal-autofocus` | element inside dialog | Preferred initial focus target |
| `data-demo-form` | `<form>` | **Preview only:** blocks submit, resets the form and closes the dialog, shows `data-demo-message` toast. Remove when wiring a real endpoint. |
| `data-demo-message` | on the demo form | Toast text |
| `data-demo-toast="message"` | any clickable | Shows a toast (add `data-demo-tone="success|warning|danger|info"`, default `info`). Preview only. |
| `data-category-filter="<key>"` | POS chip | Preview-only client-side filter of product cards |
| `data-product-category="<key>"` | POS product card | Category matched by the chips (`all` shows everything) |
| `data-product-count` | element | Updated with visible card count (`"N products"`) |

Global API:

```js
window.motoToast("Sale saved.", "success"); // tones: info (default), success, warning, danger
```

Keyboard: `Escape` closes the topmost modal, or the mobile sidebar when open; `Tab` /
`Shift+Tab` cycle inside an open modal.

Modals can be nested in code; the focus trap uses the topmost one. On close, `main.js`
restores the original modal title and resets a `data-demo-form` inside it.

The POS category chips are a **presentation preview**. When the backend takes over product
search/filtering, remove `data-category-filter` / `data-product-category` / `data-product-count`
(or leave them as harmless progressive enhancement if the card list is still rendered fully).

---

## 5. Adding a page, modal or filter

### New page in an existing module

1. Add the view in `apps/<module>/views.py` returning `render(request, "<module>/<name>.html", context)`
   with `page_title` and `page_subtitle`.
2. Add the route in `apps/<module>/urls.py` (`app_name` already set) — sidebar highlighting
   works automatically for any route in that namespace.
3. Create `apps/<module>/templates/<module>/<name>.html`:

```django
{% extends "base.html" %}
{% load ui_tags %}

{% block title %}Inventory · Low Stock{% endblock %}

{% block content %}
  <div class="space-y-6">
    {# cards / tables #}
  </div>
{% endblock %}

{% block modals %}
  {# components/modal.html includes (omit "only" when body_template is used) #}
{% endblock %}
```

### New module (separate app)

Create `apps/<name>/` with `apps.py`, `urls.py` (`app_name = "<name>"`), `views.py`,
`templates/<name>/index.html`; register `"apps.<name>.apps.<Name>Config"` in
`config/settings.py`; mount it in `config/urls.py` with a namespace; add a link to
`templates/components/sidebar.html`. Because `@source "../../apps"` is declared, new
templates are scanned by Tailwind automatically on the next build.

### Layout conventions

- Page root inside `{% block content %}`: `<div class="space-y-6">`.
- Summary cards: `grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4`, looped `stat_card` includes.
- Cards: `<section class="card">` with `.card-header`, body, `.card-footer`.
- Page width is capped at `max-w-[1600px]` by `base.html`.
- Tables: wrap in `<div class="overflow-x-auto">`; rich tables add a `min-w-[…]` so columns
  stay readable on narrow screens.
- Sample-data cards carry `{% include "components/status_badge.html" with label="Sample data" variant="neutral" size="sm" only %}`
  next to the card title — remove those chips when real data replaces the samples.

---

## 6. Gotchas checklist

- **Django comments:** `{# … #}` is single-line only. For multi-line comments use
  `{% comment %}…{% endcomment %}` (a multi-line `{# #}` leaks text or breaks rendering).
- **`only` + `body_template`:** never combine them on the modal include.
- **Rebuild CSS** (`npm run build:css`) after adding Tailwind classes, otherwise they will
  not exist in `output.css`.
- **No dynamic class strings** in JS/Python for Tailwind classes (see §2).
- **Forms marked `data-demo-form`** will not navigate — that is intended until the backend
  endpoint exists. Remove the attribute and set `action` + `method="post"` to wire it.
- **`request.resolver_match.namespace`** drives sidebar highlighting — keep `app_name` and
  the `include(..., namespace=...)` consistent.
- **Icons** are looked up as `static/icons/<name>.svg` by exact lowercase kebab-case name;
  a typo renders nothing silently. `manage.py test` checks that every icon referenced in
  templates and sample data has a matching file.
- Charts use inline `style="height: …%"` / `style="width: …%"` from view-provided numbers.
- `static/css/output.css` is generated; do not edit it by hand.

---

## 7. Accessibility & UX baseline

- Skip link ("Skip to main content") is the first focusable element in `base.html`.
- Sidebar: `aria-label`, `aria-current="page"` on the active entry, toggle exposes
  `aria-expanded`; drawer closes with Escape.
- Modals: `role="dialog"`, `aria-modal="true"`, `aria-labelledby` on the title, focus moves
  inside on open, Tab is trapped, focus returns to the trigger on close, background scroll locked.
- Toasts: container is `aria-live="polite"`; each toast has `role="status"` and a labelled
  dismiss button; auto-dismisses after ~4.6 s.
- Forms: every field is linked to its label; required fields get a visual `*`;
  errors use text + icon, not colour alone.
- Tables: use `<th scope="col">` and `aria-label` on action icon buttons (e.g. `aria-label="Edit {{ product.name }}"`).
- Motion: animations are short; the sidebar's ping dot respects `motion-reduce:hidden`.

---

## 8. Previews / sample data on the frontend

While the pages are a preview:

- Views expose `SAMPLE_*` constants (`stats`, `products`, `transactions`, `cart`, charts …)
  and the templates read only those context keys. Keeping the key names stable lets the
  backend swap the source without template edits.
- Money is passed as **display strings** (e.g. `"$12.75"`, `"-$5.00"`) because the currency
  symbol is configurable in Settings. Width/height numbers for charts are plain integers
  0–100 with their formatted labels alongside.
- Inventory product names may wrap; avoid `truncate` inside list rows where names carry
  model/variant info (see dashboard/reports low-stock lists) — allow `leading-snug` wrapping.

---

## 9. Frontend ↔ backend boundary

| Concern | Owner |
| --- | --- |
| HTML structure, Tailwind classes, component params, JS behaviour | Frontend |
| Context variable names/shapes consumed by templates | Agreed contract in `BACKEND_INTEGRATION.md` (backend fills them, frontend consumes) |
| Queries, validation, calculations, stock deduction, transaction safety, receipts | Backend |
| Removing `data-demo-form` / demo toasts and attaching real URLs, CSRF, form actions | Backend (frontend reviews markup/classes) |
| Formatting money/number strings for display | Backend (views/services) using the Settings currency |
| Adding new UI states (empty, error, loading) | Frontend |

When the backend changes a context shape, update `docs/BACKEND_INTEGRATION.md` and the
matching template in the same change.
