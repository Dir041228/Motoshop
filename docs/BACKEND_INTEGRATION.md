# Backend Integration Contract

This document is the hand-off between the frontend scaffold and the backend
implementation. It lists the routes, the **exact context keys and data shapes the
templates already consume**, the GET/POST parameters, validation rules and the
preview-only hooks that must be replaced.

> **Current state (v0.1.0):** every app's `views.py` returns `SAMPLE_*` constants. No shop
> models, migrations, queries, calculations or writes exist. The templates are finished and
> should not need structural changes once the contracts below are honored. If a context
> shape must change, update this document and the template in the same change.

---

## 1. Ground rules

1. **Server-rendered Django (MVT) only.** No REST/JSON API, no SPA, no Node backend.
   Responses are full HTML pages (POST → redirect → GET) or, optionally, HTML fragments
   rendered from existing partials for in-page updates (fetch → HTML partial). Never return
   JSON that duplicates template markup.
2. **Templates only display.** They must never calculate totals, taxes, stock values or
   statuses. Views/services pass **display-ready values** and plain numbers for bar sizes.
3. **Backend owns all truth:** validation, unique SKUs, price lookup, line totals, discount,
   tax, grand total, stock checks/deduction, receipt numbering, transaction atomicity,
   refunds, exports, backups.
4. **Money is passed as formatted strings** using the configured currency symbol from
   Settings, e.g. `"$24.50"`, `"-$5.00"`, `"$1,284.50"`. Numeric values for chart widths
   (`width`, `height`) are integers `0–100`. Use `Decimal` with `ROUND_HALF_UP` to 2 places.
5. **Status is mapped in the view** to a label + badge variant (and an icon name where
   applicable) — see §3.3. Templates render `status_badge.html` from `status_label` /
   `status_variant`.
6. **CSRF** is enabled globally. Every POST `<form>` must contain `{% csrf_token %}` (the
   existing preview forms already do). For fetch-based partial updates send the
   `X-CSRFToken` header read from the `csrftoken` cookie or a hidden
   `csrfmiddlewaretoken` input.
7. **Keep GET filters as GET.** Inventory, Cashier search, Sales History and Reports use
   plain GET forms; views read `request.GET` and echo values back as form state.
8. **Offline constraint:** no external services, no CDN, no remote fonts. New runtime
   Python packages need a strong reason (keep `requirements.txt` minimal).
9. **URL namespaces are fixed:** `dashboard`, `inventory`, `cashier`, `sales`, `reports`,
   `settings` (the Settings app lives in `apps/shop_settings/` and its URL namespace is
   `settings`; import the app as `apps.shop_settings`, never as top-level `settings`).

---

## 2. Where the sample data lives (replace these)

| App | File | Sample constants / lists |
| --- | --- | --- |
| dashboard | `apps/dashboard/views.py` | `SAMPLE_STATS`, `SAMPLE_SALES_CHART`, `SAMPLE_CATEGORIES`, `SAMPLE_RECENT_TRANSACTIONS`, `SAMPLE_LOW_STOCK_ITEMS` |
| inventory | `apps/inventory/views.py` | `SAMPLE_STATS`, `SAMPLE_PRODUCTS`, `SAMPLE_PAGINATION`, `CATEGORY_FILTER_OPTIONS`, `PRODUCT_CATEGORY_OPTIONS`, `STOCK_STATUS_OPTIONS`, `UNIT_OPTIONS`, `ADJUSTMENT_TYPE_OPTIONS`, `STOCK_PRODUCT_OPTIONS` |
| cashier | `apps/cashier/views.py` | `CATEGORIES`, `SAMPLE_PRODUCTS`, `SAMPLE_CART`, `PAYMENT_METHOD_OPTIONS` |
| sales | `apps/sales/views.py` | `SAMPLE_STATS`, `SAMPLE_TRANSACTIONS`, `PERIOD_FILTER_OPTIONS`, `STATUS_FILTER_OPTIONS`, `SAMPLE_PAGINATION`, `SAMPLE_RECEIPT` |
| reports | `apps/reports/views.py` | `PERIOD_OPTIONS`, `SAMPLE_STATS`, `SAMPLE_REVENUE_CHART`, `SAMPLE_CATEGORY_SALES`, `SAMPLE_TOP_PRODUCTS`, `SAMPLE_LOW_STOCK_ITEMS` |
| shop_settings | `apps/shop_settings/views.py` | `SAMPLE_SHOP`, `PAGE_SIZE_OPTIONS`, `SAMPLE_STORAGE` |

Option lists are passed from the view on purpose so templates never hard-code choices;
they can later come from `TextChoices` / model querysets in the same `[{value, label}]` shape.

Also remove the "Sample data" chips and update footer text when real data lands (frontend task, listed in §11).

---

## 3. Conventions

### 3.1 URL map

Existing (all `name="index"`):

| URL | Namespace / name | View |
| --- | --- | --- |
| `/` | `dashboard:index` | `apps.dashboard.views.index` |
| `/inventory/` | `inventory:index` | `apps.inventory.views.index` |
| `/cashier/` | `cashier:index` | `apps.cashier.views.index` |
| `/sales/` | `sales:index` | `apps.sales.views.index` |
| `/reports/` | `reports:index` | `apps.reports.views.index` |
| `/settings/` | `settings:index` | `apps.shop_settings.views.index` |
| `/admin/` | Django admin | built-in |

Recommended additions (names are suggestions; add them in each app's `urls.py`):

| Module | Method | URL | Suggested name | Purpose |
| --- | --- | --- | --- | --- |
| inventory | POST | `/inventory/products/create/` | `inventory:product_create` | Create product |
| inventory | GET/POST | `/inventory/products/<int:pk>/edit/` | `inventory:product_edit` | Prefill (optional) / update product |
| inventory | POST | `/inventory/products/<int:pk>/delete/` | `inventory:product_delete` | Archive/delete product |
| inventory | POST | `/inventory/products/<int:pk>/stock/` | `inventory:stock_adjust` | Record stock movement |
| cashier | GET | `/cashier/?q=&category=` | `cashier:index` | Product search / category filter |
| cashier | POST | `/cashier/cart/add/` | `cashier:cart_add` | Add product to cart |
| cashier | POST | `/cashier/cart/update/` | `cashier:cart_update` | Change quantity |
| cashier | POST | `/cashier/cart/remove/` | `cashier:cart_remove` | Remove line |
| cashier | POST | `/cashier/cart/clear/` | `cashier:cart_clear` | Empty cart |
| cashier | POST | `/cashier/cart/hold/` | `cashier:cart_hold` | Park current cart (optional) |
| cashier | POST | `/cashier/checkout/` | `cashier:checkout` | Complete sale |
| sales | GET | `/sales/<int:pk>/receipt/` | `sales:receipt` | Receipt detail (page or partial) |
| sales | GET | `/sales/export/` | `sales:export` | CSV of filtered transactions |
| reports | GET | `/reports/export/` | `reports:export` | CSV of report tables |
| reports | GET | `/reports/print/` | `reports:print` | Print-friendly report view (optional) |
| settings | POST | `/settings/save/` | `settings:save` | Persist shop profile |
| settings | POST | `/settings/backup/` | `settings:backup` | Create SQLite backup |

### 3.2 Pagination & filters

- Query parameters: inventory `q`, `category`, `status`, `page`; sales `q`, `period`, `status`, `page`; POS `q` (and optionally `category`); reports `period`.
- In templates, pagination renders `previous_url` / `next_url` as given (use `""` to disable) and builds page-number links as `?page=<n>`. Keep it simple for the first version (a single `page` parameter); if you want filter-preserving page links, update `components/pagination.html` to accept a query prefix or pass URLs.
- `pagination` shape:

```python
{
    "summary": "Showing 1–8 of 248 products",   # display string
    "current": 1,                                 # int
    "pages": [1, 2, 3, "ellipsis", 31],          # ints and "ellipsis"
    "previous_url": "",                           # "" or "?page=1"
    "next_url": "?page=2",
}
```

- Use the `page_size` from Shop Settings (options `10`, `25`, `50`) for inventory/sales tables.

### 3.3 Status → label / variant / icon mapping

| Domain | Value | `status_label` | `status_variant` | Notes |
| --- | --- | --- | --- | --- |
| Stock | `in_stock` | `In Stock` | `success` | `stock > reorder_level` |
| Stock | `low_stock` | `Low Stock` | `warning` | `0 < stock <= reorder_level` |
| Stock | `out_of_stock` | `Out of Stock` | `danger` | `stock == 0` |
| POS stock pill | `ok` / `low` / `out` | `"24 in stock"` / `"3 in stock"` / `"Out of stock"` | success / warning / danger (template maps `stock_state`) | `available = stock_state != 'out'` |
| Transaction | `paid` | `Paid` | `success` | |
| Transaction | `pending` | `Pending` | `warning` | e.g. unpaid/transfer awaiting confirmation |
| Transaction | `refunded` | `Refunded` | `neutral` | |
| Payment method | `cash` | `Cash` | icon `banknote` | |
| Payment method | `card` | `Card` | icon `credit-card` | |
| Payment method | `transfer` | `Mobile Transfer` (option label `Mobile / Bank Transfer`) | icon `wallet` | |

Icon names must exist as SVG files in `static/icons/<name>.svg` (use the file name without
`.svg`, lowercase kebab-case; see `static/icons/README.md`); unknown names render nothing.
Stat-card icon tones: `brand`, `emerald`, `amber`, `sky`, `rose`, `slate`.
Stat-card `trend_direction`: `up`, `down`, `warning`, `neutral` (no icon). Omit `trend`
or `hint` to hide them.

### 3.4 Generic table structure (`templates/components/table.html`)

Used by Dashboard "Recent Transactions" and Reports "Top Selling Products". Keep this shape:

```python
{
    "columns": [{"label": "Receipt"}, {"label": "Amount", "align": "right"}],  # align optional: right|center
    "rows": [
        {"cells": [
            {"text": "TX-2026-0086", "class": "whitespace-nowrap font-mono text-xs font-semibold text-slate-900"},
            {"text": "$83.48", "align": "right", "class": "whitespace-nowrap font-semibold tabular-nums text-slate-900"},
            {"badge": "Paid", "badge_variant": "success", "badge_dot": True},
        ]},
    ],
    "empty_message": "No transactions recorded yet today.",
}
```

Cell keys: `text` (string), optional `class`, optional `align` (`right`/`center`), **or**
`badge` + `badge_variant` + `badge_dot` to render `status_badge.html`. `class` values must
be literal Tailwind classes already present in the compiled CSS (the sample strings in the
`SAMPLE_RECENT_TRANSACTIONS` / `SAMPLE_TOP_PRODUCTS` blocks are safe to reuse).

### 3.5 Flash messages → toast bridge

`base.html` does not yet render `django.contrib.messages`; toasts are raised by `main.js`.
When views start redirecting with `messages.success(request, "…")`, add this once in
`templates/base.html` (frontend/backend agreement):

```django
{% if messages %}
  <script>
    document.addEventListener("DOMContentLoaded", function () {
      {% for message in messages %}
        window.motoToast("{{ message|escapejs }}", "{% if message.level_tag == 'error' %}danger{% elif message.level_tag == 'success' %}success{% elif message.level_tag == 'warning' %}warning{% else %}info{% endif %}");
      {% endfor %}
    });
  </script>
{% endif %}
```

(`window.motoToast(message, tone)` is already exposed by `static/js/main.js`; tones: `info`, `success`, `warning`, `danger`.)

### 3.6 Full-page POST vs HTML partials

- **Default (least moving parts):** classic `<form method="post">` → validate → PRG redirect
  to the module index with a flash message. `main.js` needs no changes.
- **In-page updates (recommended later for POS cart):** `main.js` currently has **no**
  `fetch` helper. If you add one, have the Django view return a rendered HTML partial
  (e.g. the cart card, the product grid, the receipt body using `receipt_preview.html`) and
  swap it into the DOM; on validation errors return the partial with an error banner or
  status 422 + HTML. Send `X-CSRFToken`; do not introduce a JSON API.
- For modal bodies returned via fetch, update the modal title/subtitle as well.

---

## 4. Feature contracts

### 4.1 Product listing (Inventory page)

**Route:** `GET /inventory/` → `apps.inventory.views.index`
**Template:** `apps/inventory/templates/inventory/index.html` (extends `base.html`)

**GET parameters**

| Param | Values | Meaning |
| --- | --- | --- |
| `q` | free text | Case-insensitive match on product name **or** SKU (`icontains`). Trim; empty = no filter. |
| `category` | category slug (`parts`, `accessories`, `oils`, …) or `""` | Category slug; `""` = all |
| `status` | `""`, `in_stock`, `low_stock`, `out_of_stock` | Stock-state filter |
| `page` | int | 1-based page number |

**Context**

| Key | Type | Notes |
| --- | --- | --- |
| `page_title` | str | `"Inventory"` |
| `page_subtitle` | str | `"Manage motorcycle parts, accessories and engine oils."` |
| `stats` | list of 4 stat cards | `{label, value, icon, tone, trend, trend_direction, hint}` — Total Products, Stock Value (Σ `price × stock` at selling price), Low Stock Items (count `stock <= reorder_level`, includes out-of-stock), Out of Stock (count `stock == 0`) |
| `products` | list of product dicts | Shape below; ordering: name asc (or as designed) |
| `filters` | `{q, category, status}` | Echo of GET values (already done) so the toolbar keeps state |
| `category_filter_options` | `[{value, label}]` | First entry `{"value": "", "label": "All categories"}` |
| `stock_status_options` | `[{value, label}]` | `""` All stock levels, `in_stock`, `low_stock`, `out_of_stock` |
| `product_category_options` | `[{value, label}]` | For the product modal select; first entry is placeholder `{"value": "", "label": "Select category"}`; values are category slugs |
| `unit_options` | `[{value, label}]` | `pcs`, `bottles`, `pairs`, `sets`, `liters` |
| `adjustment_type_options` | `[{value, label}]` | `in`, `out` |
| `stock_product_options` | `[{value, label}]` | `{"value": "", "label": "Select a product"}` + one per product: `{"value": <product pk>, "label": "Name · SKU"}` (currently sample values are SKUs — switch to PKs) |
| `pagination` | dict | See §3.2 |

**Product item shape (`products[]`)**

```python
{
    "id": 1,                         # add for edit/stock/delete actions (new key, needed by backend)
    "name": "Brake Pad Set – Front", # str
    "sku": "BRK-1001",               # str, unique
    "category": "Parts",             # display label
    "category_key": "parts",         # slug: drives product/category colour (parts → sky, accessories → violet, else brand)
    "icon": "wrench",                # any file name in static/icons/ (recommended: per-category default icon)
    "price": "$24.50",               # formatted selling price
    "stock": 3,                      # int
    "unit": "pcs",                   # display unit
    "reorder_level": 8,              # int
    "status_label": "Low Stock",     # see §3.3
    "status_variant": "warning",
}
```

Template also renders `{% empty %}` → `components/empty_state.html`, so an empty `products`
list is handled. The rich table requires `.data-table` rows; keep the same keys.

---

### 4.2 Product creation

**Trigger:** `Add Product` button (`data-modal-open="product-modal"`) in the Product List header.
**Modal:** `components/modal.html` (`modal_id="product-modal"`, title "Add Product", `size="lg"`,
`confirm_form="product-form"`, footer button `Save Product` submits the form by id).
**Body partial:** `apps/inventory/templates/inventory/partials/product_form.html`
**Suggested endpoint:** `POST /inventory/products/create/` (`inventory:product_create`)

**Form fields** (names are final — they match a Django `ProductForm` cleanly)

| Field | HTML type | Required | Validation |
| --- | --- | --- | --- |
| `name` | text | yes | non-empty, ≤ 120 chars, trimmed |
| `sku` | text | yes | non-empty, ≤ 32 chars, normalized uppercase, **unique** (case-insensitive); unique error on `sku` |
| `category` | select | yes | must be an existing/active category slug (or FK pk if you change option values in the view — then update `product_category_options` values accordingly) |
| `price` | number (`step=0.01`, `min=0`) | yes | `Decimal`, ≥ 0, max 2 decimal places |
| `reorder_level` | number (`min=0`, `step=1`) | yes | integer ≥ 0 |
| `stock_quantity` | number (`min=0`, `step=1`) | yes | integer ≥ 0; initial stock → also create a `StockMovement(type="in", reason="Opening stock")` so the audit trail starts from zero |
| `unit` | select | yes | one of `pcs`, `bottles`, `pairs`, `sets`, `liters` |
| `description` | textarea | no | free text |

**Behaviour**

- On success: create product (and opening stock movement) in `transaction.atomic()`, then
  redirect to `inventory:index` with `messages.success(request, "Product “<name>” added.")`.
- On validation error: re-render the inventory page (or a partial containing the form) with
  the bound form; render fields with BoundField mode
  (`{% include "components/form_field.html" with field=form.name only %}`) so per-field
  errors show, or pass `error="…"` to the static-mode includes. Keep the modal open with
  `aria-hidden="false"` / without `hidden` and its title "Add Product".
- Client-side HTML5 constraints (`required`, `min`, `step`) already exist as a first line of
  defence — re-validate everything server-side.
- Remove `data-demo-form` / `data-demo-message` from the `<form>` and set
  `action="{% url 'inventory:product_create' %}"` (keep `method="post"` and `{% csrf_token %}`).
- The "Preview only" note at the bottom of the partial should become the error summary or
  be removed.

---

### 4.3 Product editing

**Trigger:** per-row pencil button in the inventory table
(`data-modal-open="product-modal"` + `data-modal-title="Edit Product"` in the preview).
**Suggested endpoint:** `POST /inventory/products/<int:pk>/edit/` (`inventory:product_edit`) — optionally also `GET` returning the pre-filled `product_form.html` partial.

**Recommended wiring (server-rendered, no extra JS)**

1. Render the edit dialog per product inside `{% block modals %}` (loop over `products`):
   `modal_id="edit-product-{{ product.id }}"`, title `Edit Product`, subtitle
   `"Update details for {{ product.name }} ({{ product.sku }})."`, `body_template` =
   `inventory/partials/product_form.html`, `confirm_form="product-form-{{ product.id }}"`.
2. In the partial, set the form `id` / `action` and pre-fill values from a `product` dict
   (`{% include "components/form_field.html" with name="name" value=product.name … %}` or
   BoundField from `ProductForm(instance=product)`). Add a hidden `product_id` if using one
   shared view.
3. Row pencil button: `data-modal-open="edit-product-{{ product.id }}"` (drop
   `data-modal-title` override, or keep it if you prefer one shared modal).
4. For a single shared modal instead, add a small fetch-based prefill (frontend JS): click
   → `GET /inventory/products/<pk>/edit/` → replace body HTML + set form action. Both
   approaches satisfy the design.

**Fields & validation:** same table as §4.2 with these differences:

- `sku` unique **excluding the current product**.
- **`stock_quantity` should not be editable here** once a product exists — stock changes go
  through Stock adjustment (§4.4) so every change is audited. Remove/disable that field in
  the edit variant of the partial (frontend tweak) or make the form ignore it on update.
- `category` option values must match the product's current category.

**Behaviour:** on success redirect to `inventory:index` with success flash
(`"Product “<name>” updated."`); on error re-render with errors, keeping the modal visible.

**Delete (adjacent feature):** confirm modal `delete-modal` currently uses `confirm_toast`.
Replace with a real `POST /inventory/products/<int:pk>/delete/` form (`confirm_form` + a
hidden form whose `action`/CSRF token is set per row, or per-row delete modals). Prefer
**archiving** (`is_active=False`) or `on_delete=PROTECT` from `TransactionItem` so historical
receipts keep resolving; never hard-delete sold products. Success → redirect with flash.

---

### 4.4 Stock adjustment

**Trigger:** per-row sliders button (`data-modal-open="stock-modal"`).
**Modal:** `modal_id="stock-modal"`, title "Adjust Stock", `confirm_form="stock-form"`,
footer button "Save Adjustment".
**Body partial:** `apps/inventory/templates/inventory/partials/stock_form.html`
**Suggested endpoint:** `POST /inventory/products/<int:pk>/stock/` (`inventory:stock_adjust`)

**Form fields**

| Field | Type | Required | Validation |
| --- | --- | --- | --- |
| `product` | select | yes | existing active product PK (switch option values from SKU to PK; pre-select the row's product when opened from that row) |
| `adjustment_type` | select | yes | `in` (received/added) or `out` (damaged, returned, correction) |
| `quantity` | number (`min=1`, `step=1`) | yes | positive integer ≥ 1 |
| `reason` | textarea | optional (recommended required for `out`) | free text, ≤ 255 chars |

**Behaviour (inside `transaction.atomic()`)**

1. Lock/read the product (`select_for_update()`), compute `new_stock = stock ± quantity`.
2. For `out`: if `quantity > product.stock_quantity`, return a validation error on
   `quantity` (`"Cannot remove more than the 3 units in stock."`) — stock must never go negative.
3. Update `product.stock_quantity = new_stock` (use `F()` expressions if not locked) and
   create a `StockMovement(product, adjustment_type, quantity, reason, created_at, created_by)`.
   Consider storing `stock_before` / `stock_after` for reporting.
4. Redirect to `inventory:index` with success flash
   (`"Stock adjusted for Brake Pad Set – Front: +5 (now 8)."`).
5. Inventory stats, status badges, dashboard low-stock list and POS availability all derive
   from the updated stock — nothing else to sync manually.

The modal can be rendered per product (pre-selected `product` + `action`), or one shared
modal with the row's product chosen by the cashier — if shared, the backend must still
verify the posted product/stock. Remove `data-demo-form` / `data-demo-message` from the
partial's `<form>` when wiring.

---

### 4.5 Product search (Cashier / POS)

**Route:** `GET /cashier/?q=…` (optional `&category=<slug>`) → `apps.cashier.views.index`
**Template:** `apps/cashier/templates/cashier/index.html`

**GET parameters**

| Param | Meaning |
| --- | --- |
| `q` | Case-insensitive match on product name or SKU; empty = all sellable products. Echoed as `search_query` in the search input. |
| `category` | Optional: category slug; `""` / `all` = all categories. |

**Context**

| Key | Type | Notes |
| --- | --- | --- |
| `page_title`, `page_subtitle` | str | `"Cashier / POS"`, `"Select products, build the cart and complete the sale."` |
| `search_query` | str | `request.GET.get("q", "")` |
| `categories` | `[{key, label}]` | First entry `{"key": "all", "label": "All products"}`; then category slugs/labels (`parts`, `accessories`, `oils`) |
| `products` | list of product-card dicts | Shape below; includes out-of-stock products (shown disabled) |
| `cart` | cart dict | See §4.6 |
| `payment_method_options` | `[{value, label}]` | `cash` → "Cash", `card` → "Card", `transfer` → "Mobile / Bank Transfer" |

**Product card shape (`products[]`)**

```python
{
    "id": 1,                           # add: needed for the Add/Update/Remove forms
    "name": "Brake Pad Set – Front",
    "sku": "BRK-1001",
    "category": "Parts",               # display label
    "category_key": "parts",           # slug; drives tile colour and data-product-category
    "icon": "wrench",                  # file name in static/icons/ (no .svg)
    "price": "$24.50",                 # formatted selling price
    "stock_text": "3 in stock",        # badge text: "N in stock" or "Out of stock"
    "stock_state": "low",              # "ok" (stock > reorder_level) | "low" (1..reorder_level) | "out" (0)
    "available": True,                 # False when stock_state == "out" → template renders a disabled "Unavailable" button
}
```

**Category chips:** today the chips are `<button data-category-filter="<key>">` filtered
client-side by `main.js` (preview only). Either:

- **Keep the JS preview filter** (fine for a shop catalog that fits on one screen): the
  server returns all matching products for `q`; chips just hide cards. The count element
  `[data-product-count]` is updated by JS.
- **Move to server filtering** (recommended if the catalog grows): render the chips as
  links/buttons pointing to `?q={{ search_query }}&category=<key>` (a GET form/link), set
  `aria-pressed="true"` and the active classes for the selected category from the view
  (`active_category`), and render only the filtered `products`. Remove the JS data
  attributes from the chips/cards or leave them (harmless if all rendered cards match).

**Out-of-stock rule:** `available=False` cards must also be rejected server-side in
`cart_add` (never rely on the disabled button).

---

### 4.6 Cart management

**Storage:** server-side session cart, e.g. `request.session["pos_cart"] = {"items": {"<product_id>": qty}, "customer_name": "…"}`. Prices, names and stock are **always re-read from the database** when building `cart`; the session only stores product ids and quantities. Never accept prices or totals from the client.

**Suggested POST endpoints** (all CSRF-protected, all redirect back to `cashier:index` or
return the re-rendered cart/product partial):

| Endpoint | POST fields | Rules |
| --- | --- | --- |
| `cashier:cart_add` | `product_id` (int), optional `quantity` (default 1) | Product must exist, be active and have `stock > 0`. New quantity = current cart qty + quantity; must be `<= product.stock_quantity` (otherwise error flash: `"Only 3 units of Brake Pad Set – Front are in stock."`). |
| `cashier:cart_update` | `product_id`, `quantity` (int ≥ 0) | `0` removes the line; otherwise must be `1 <= quantity <= product.stock_quantity`. |
| `cashier:cart_remove` | `product_id` | Remove the line (no error if already absent). |
| `cashier:cart_clear` | — | Empty the cart (keep/clear customer name as designed). Triggered from confirm modal `clear-cart-modal` — replace its `confirm_toast` with a real form submit. |
| `cashier:cart_hold` (optional) | — | Save a snapshot of the cart (`HeldSale`: customer name, lines, timestamp) and clear the session cart; a "resume held sale" list is a separate future UI. If not implemented yet, remove or disable the Hold Sale button. |

Also store `customer_name` (input `name="customer_name"`, optional, ≤ 100 chars) as part of
the checkout form; if you keep it outside the checkout `<form>` in the markup, wrap the
cart footer (customer, payment method, Charge, Hold) in the POST form or submit it via the
checkout form using the `form="checkout-form"` attribute.

**Cart context shape (`cart`)** — exactly what the template renders:

```python
{
    "items": [
        {
            "product_id": 2,                # add: needed for update/remove forms
            "name": "Engine Oil 10W-40 (1L)",
            "sku": "OIL-2004",
            "category": "Engine Oils",
            "category_key": "oils",
            "icon": "droplet",             # file name in static/icons/ (no .svg)
            "unit_price": "$12.75",         # formatted current selling price
            "quantity": 4,                  # int
            "line_total": "$51.00",         # formatted round(unit_price * quantity, 2)
        },
        # …
    ],
    "item_count": 6,                        # total units = Σ quantity (badge: "<item_count> items")
    "subtotal": "$154.50",                  # Σ line_total
    "discount": "-$5.00",                   # formatted, with leading "-" when > 0; "$0.00" when none
    "tax": "$7.48",                         # formatted tax amount
    "total": "$156.98",                     # subtotal − discount + tax
}
```

**Calculation rules (server-side, single source of truth):**

- `line_total = round(unit_price × quantity, 2)` (Decimal, `ROUND_HALF_UP`).
- `subtotal = Σ line_total`.
- `discount`: amount ≥ 0 and ≤ subtotal. (Sample shows a fixed `$5.00` discount; decide the
  business rule — e.g. optional discount input at checkout or a promo/settings value — and
  apply it in both cart preview and checkout.)
- `taxable = subtotal − discount`; `tax = round(taxable × tax_rate, 2)`; `total = taxable + tax`.
  The sample uses 5% (`(154.50 − 5.00) × 5% = 7.475 → 7.48`); the true rate should come from
  a single setting constant.
- Quantities in the cart are capped by current stock at every add/update, and re-checked at
  checkout.
- If a cart line's product was archived or deleted, drop it from the rebuilt cart.
- **Empty cart:** `items: []`, `item_count: 0`, all totals `"$0.00"`. The frontend should add
  a `components/empty_state.html` block in the cart list for `{% empty %}`; backend just
  passes the empty structures and disables checkout (Charge button) when empty.

**UI elements the backend will wire (see §11 for the hook removals):** Add buttons on
product cards (`data-demo-toast`), quantity −/+ and remove buttons in the cart
(`data-demo-toast`), Clear (opens `clear-cart-modal`), payment method `<select
name="payment_method">`, Charge button (`data-demo-toast`), Hold Sale button
(`data-demo-toast`), and the optional customer name input.

---

### 4.7 Checkout

**Suggested endpoint:** `POST /cashier/checkout/` (`cashier:checkout`)
**CSRF required.** Wrap the cart's checkout controls in a `<form method="post" action="{% url 'cashier:checkout' %}">` with `{% csrf_token %}` (or associate inputs via the `form` attribute).

**POST fields**

| Field | Required | Validation |
| --- | --- | --- |
| `customer_name` | no | ≤ 100 chars; blank → stored as empty and displayed as `"Walk-in Customer"` on receipts/history. |
| `payment_method` | yes | one of `cash`, `card`, `transfer`. |
| `amount_tendered` | only for `cash` | Decimal ≥ `total` (2 dp). For `card`/`transfer` ignore or set equal to `total`. |
| `discount` | no (if you expose a discount input) | Decimal ≥ 0, ≤ subtotal. |

**Server-side steps (all inside `transaction.atomic()`):**

1. Rebuild the cart from the session and DB; reject if empty (`"Your cart is empty."`).
2. Lock each product row (`select_for_update()`), verify `is_active` and
   `product.stock_quantity >= line.quantity` for every line. On shortage, abort with a
   field/non-field error and do **not** deduct anything.
3. Compute `unit_price` (current DB price), `line_total`, `subtotal`, `discount`, `tax`,
   `total` using the rules in §4.6 — never trust totals from the page.
4. Validate payment: for `cash`, `amount_tendered >= total`; `change = amount_tendered − total`
   (for non-cash, tendered = total, change = `$0.00`).
5. Generate a unique receipt number: `TX-<year>-<sequence>` (e.g. `TX-2026-0087`; zero-pad
   to 4 digits; sequence resets per calendar year in the shop's local timezone; enforce a
   DB `unique=True` and retry on collision).
6. Create `Transaction` (`receipt_number`, `created_at`, cashier if auth exists or null,
   `customer_name`, `payment_method`, `status="paid"`, totals, `amount_tendered`, `change`,
   `tax_rate`) and `TransactionItem` snapshots (`product` FK PROTECT, `product_name`, `sku`,
   `unit_price`, `quantity`, `line_total`). Snapshots keep old receipts immutable when
   prices/names change later.
7. Deduct stock (`product.stock_quantity -= quantity`) and create one `StockMovement` per
   line (`adjustment_type="out"`, `quantity`, `reason="Sale TX-2026-0087"`).
8. Clear the cart from the session (keep nothing, or keep customer name if you prefer).
9. Redirect to the receipt — e.g. `sales:receipt` for the new transaction, or back to
   `cashier:index` with a success flash `"Sale TX-2026-0087 completed — $156.98."` and the
   receipt dialog available. Printing is a separate step (`Print Receipt` in the receipt modal).

**Errors:** re-render the cashier page with the cart intact, an error summary (or a toast via
the flash bridge in §3.5), and the invalid field highlighted. Double-submit protection:
disable the Charge button on submit (frontend) and, ideally, ignore a duplicate submission
of an already-processed cart (e.g. the cart is cleared inside the same transaction).

**Not in scope yet:** partial payments, split payment, card terminal integration, refunds
and exchanges (the data model should allow a `status="refunded"` update and stock-in
movement later).

---

### 4.8 Transaction history & receipt preview

**Route:** `GET /sales/` → `apps.sales.views.index`
**Template:** `apps/sales/templates/sales/index.html`, receipt body
`apps/sales/templates/sales/partials/receipt_preview.html`, modal `receipt-modal`.

**GET parameters**

| Param | Values | Meaning |
| --- | --- | --- |
| `q` | free text | Match receipt number or customer name (case-insensitive, `icontains`). |
| `period` | `today` (default), `7d`, `30d`, `all` | `today` = current local date; `7d` = last 7 days including today; `30d` = last 30 days; `all` = no date bound. Invalid/missing → `today`. Echoed back in `filters.period`. |
| `status` | `""`, `paid`, `pending`, `refunded` | Filter by status. |
| `page` | int | 1-based page (size from Settings `page_size`). |

**Context**

| Key | Type | Notes |
| --- | --- | --- |
| `page_title`, `page_subtitle` | str | `"Sales History"`, `"Review completed transactions, payments and receipts."` |
| `stats` | 4 stat-card dicts | Today's Revenue (Σ today's paid totals), Today's Transactions (count today), Average Sale (today's revenue ÷ today's transactions, `"$0.00"` when none), Refunded (Σ refunded today / count in `trend`). Always computed for **today** regardless of the `period` filter. |
| `transactions` | list of transaction rows | Shape below; newest first. |
| `filters` | `{q, period, status}` | Echo of GET values. |
| `period_options` | `[{value, label}]` | today/7d/30d/all (already defined) |
| `status_options` | `[{value, label}]` | "" All statuses, paid, pending, refunded |
| `pagination` | dict | §3.2 — summary uses filtered count, e.g. `"Showing 1–8 of 86 transactions"` |
| `receipt` | receipt dict | Currently one sample receipt; see below for wiring per-row receipts. |

**Transaction row shape (`transactions[]`)**

```python
{
    "id": 86,                                   # add: for the receipt link/url
    "receipt": "TX-2026-0086",                  # str
    "datetime": "Today, 10:42 AM",              # display string, local time ("Today, HH:MM AM/PM" for today; "Dec 21, 2026 · 4:05 PM" otherwise)
    "customer": "Walk-in Customer",             # or the stored name
    "items": "5 items",                          # f"{Σ qty} item" if 1 else f"{Σ qty} items"
    "payment": "Cash",                          # payment method label
    "payment_icon": "banknote",                 # banknote | credit-card | wallet (see §3.3)
    "amount": "$83.48",                         # formatted transaction total
    "status_label": "Paid",                     # §3.3
    "status_variant": "success",
}
```

**Receipt preview dict (`receipt`)**

```python
{
    "number": "TX-2026-0086",
    "datetime": "Today, 10:42 AM",              # or full date-time string
    "cashier": "Shop Staff",                    # user name or "Shop Staff"
    "customer": "Walk-in Customer",
    "shop_name": "MotoShop Motorcycle Supply",  # from Shop Settings
    "shop_address": "142 Rider's Avenue, Unit 4",   # single line is fine; newlines render if you keep them
    "shop_phone": "(555) 014-2280",
    "items": [
        {"name": "Brake Pad Set – Front", "qty": 1, "unit_price": "$24.50", "line_total": "$24.50"},
        # qty is int, prices formatted strings
    ],
    "subtotal": "$79.50",
    "discount": "$0.00",                        # with "-" if > 0, matching the cart convention
    "tax": "$3.98",
    "total": "$83.48",
    "payment_method": "Cash",
    "amount_tendered": "$100.00",               # hide/zero for non-cash if desired
    "change": "$16.52",
    "footer": "Thank you for your purchase. Ride safe!",   # from Shop Settings receipt_footer
}
```

**Per-row receipts:** the preview opens one shared `receipt-modal` whose body is the
`receipt_preview.html` partial. To show the clicked transaction:

- *Pure MVT option:* render one modal per transaction row in a `{% for %}` inside
  `{% block modals %}` (unique `modal_id="receipt-modal-{{ tx.id }}"`, `title="Receipt Preview"`,
  `subtitle="Receipt {{ tx.receipt }}"`, `receipt=tx.receipt_dict`), and point each row's
  View button at its own modal id. Keep the partial unchanged.
- *Fetch option:* row View button carries `data-receipt-url="{% url 'sales:receipt' tx.id %}"`;
  `GET /sales/<int:pk>/receipt/` returns the rendered partial (plus optional title info);
  frontend JS injects it into `#receipt-modal` before opening. A full page at the same URL
  can serve printing (`?print=1`).
- The `Print Receipt` footer button is currently a demo toast; replace with `window.print()`
  on a dedicated print view or a small print stylesheet for the modal body.

**CSV export:** replace the header Export button's demo toast with a link to
`{% url 'sales:export' %}` + the current query string; the view returns
`text/csv` (`Content-Disposition: attachment; filename="sales-2026-12-22.csv"`) with one row
per filtered transaction (receipt, datetime ISO, customer, items count, payment, amount,
status). No external library needed (`csv` module).

---

### 4.9 Dashboard statistics

**Route:** `GET /` → `apps.dashboard.views.index`
**Template:** `apps/dashboard/templates/dashboard/index.html`

**Context**

| Key | Type | Structure & calculation rules |
| --- | --- | --- |
| `page_title`, `page_subtitle` | str | `"Dashboard"`, `"Overview of today's shop activity."` |
| `stats` | 4 stat cards | `{label, value, icon, tone, trend, trend_direction, hint}` — see below |
| `sales_chart` | dict | Sales Overview bar chart |
| `categories` | list | Inventory by Category breakdown |
| `recent_transactions` | generic table dict | §3.4 |
| `low_stock_items` | list of 5 items | Low Stock Alerts list |

**`stats` (4 cards, in this order)**

| Label | Value | Icon / tone | Sample trend & hint |
| --- | --- | --- | --- |
| Today's Sales | Σ `total` of transactions with `status="paid"` created today (local timezone) | `wallet` / `brand` | trend `"+12.4%"` (`up`) vs yesterday at the same cut-off or full day; hint `"Compared with yesterday"` |
| Total Products | count of active products | `package` / `sky` | trend `"6 new"` (`neutral`) — e.g. added this week; hint `"Across parts, accessories and oils"` |
| Low Stock Items | count of active products with `stock <= reorder_level` (includes out-of-stock) | `triangle-alert` / `amber` | trend `"Attention"` (`warning`); hint `"At or below their reorder level"` |
| Total Transactions | count of today's transactions (all statuses) | `receipt-text` / `emerald` | trend `"+8.2%"` (`up`); hint `"Compared with yesterday"` |

Omit `trend` when there is nothing meaningful to show. Keep the Low Stock definition
identical on Dashboard, Inventory stats and Reports (same queryset helper).

**`sales_chart`**

```python
{
    "period": "Last 7 days",
    "total": "$6,480.00",              # formatted Σ of day amounts (sample days sum exactly to this)
    "change": "+9.8%",                 # vs previous 7 days (or omit/empty if no baseline)
    "change_note": "vs. previous 7 days",
    "days": [                          # oldest → newest; 7 entries ending today
        {"label": "Mon", "amount": "$650", "height": 54, "peak": False},
        # height: int 0–100 = round(amount / max_amount * 100); max day = 100 and peak=True (rendered dark)
        # amount: compact formatted label for the tooltip/aria (e.g. "$1,200")
    ],
}
```

If every day is zero: `height: 0`, `peak: False`, `total: "$0.00"`, `change: ""`.

**`categories`**

```python
[
    {"name": "Motorcycle Parts", "products": "142 products", "share": "57%", "width": 57, "tone": "brand"},
    {"name": "Accessories", "products": "68 products", "share": "28%", "width": 28, "tone": "sky"},
    {"name": "Engine Oils", "products": "38 products", "share": "15%", "width": 15, "tone": "emerald"},
]
```

- One entry per category with product counts; `width` = integer share of total products
  (0–100, shares need not sum to exactly 100 after rounding); `tone` cycles
  `brand`, `sky`, `emerald` in order (keep literal tone names).
- `products` shows a singular/plural label; `share` is the formatted percent.

**`recent_transactions`** — latest 5 transactions (today's first; fall back to latest overall
if none today), generic table shape with columns:
`Receipt`, `Customer`, `Items` (center), `Amount` (right), `Status`, `Time` (right).
Row cells as in `SAMPLE_RECENT_TRANSACTIONS`: mono receipt, customer (`"Walk-in"` for empty
customer names on the dashboard), `"N items"` / `"1 item"`, formatted amount, badge, time
`"10:42 AM"`. `empty_message`: `"No transactions recorded yet today."`

**`low_stock_items`** — up to 5 products at or below reorder level, most urgent first
(stock ascending, out-of-stock first):

```python
{
    "name": "Oil Filter – Universal",
    "sku": "FLT-3002",
    "icon": "settings",           # file name in static/icons/ (category default icon)
    "tone": "rose",               # "rose" for Out of Stock, "amber" for Low Stock (drives tile colour)
    "stock": "0 left",            # short display string ("N left")
    "status_label": "Out of Stock",
    "status_variant": "danger",
}
```

---

### 4.10 Reports

**Route:** `GET /reports/?period=week|month|quarter|year` → `apps.reports.views.index`
**Template:** `apps/reports/templates/reports/index.html`

**GET parameters**

| Param | Values | Meaning |
| --- | --- | --- |
| `period` | `week`, `month`, `quarter`, `year` | Default and fallback: `month`. Already validated in the view. |

**Context**

| Key | Type | Structure & rules |
| --- | --- | --- |
| `page_title`, `page_subtitle` | str | `"Reports"`, `"Sales performance and inventory insights at a glance."` |
| `period` | str | Validated period value (drives the select's `selected_value`) |
| `period_options` | `[{value, label}]` | week/month/quarter/year (already defined) |
| `period_label` | str | Human label of the range, e.g. `"December 2026"`, `"Q4 2026"`, `"2026"` |
| `stats` | 4 stat cards | Gross Sales (Σ paid totals in period), Transactions (count), Average Sale (gross ÷ transactions, `"$0.00"` if none), Items Sold (Σ quantities) — with vs-previous-period trend percentages where available (omit `trend`/`hint` otherwise) |
| `revenue_chart` | dict | See below |
| `category_sales` | list | `{name, note, amount, share, width, tone}` per category — revenue share of gross sales; `tone` cycles `brand`, `sky`, `emerald`; `width` = integer percent; `amount` formatted; `note` short description (can be a static category description) |
| `top_products` | generic table dict | Columns: `#` (rank `"01"`, `"02"` …), `Product`, `Category`, `Units` (right), `Revenue` (right); top 5 by revenue desc; cell classes as in `SAMPLE_TOP_PRODUCTS`; `empty_message`: `"No products sold in this period."` |
| `low_stock_items` | list | Current low-stock items (not period-bound): `{name, sku, stock_text, status_label, status_variant}` — `stock_text` e.g. `"0 left · reorder at 10"`; ordered most urgent first; limit 5–10 |

**`revenue_chart`**

```python
{
    "title": "Revenue Trend",
    "subtitle": "Weekly gross sales for the selected period",   # adapt wording to the bucket size
    "total": "$12,480.00",       # = gross sales stat = Σ bars
    "average": "$2,496.00",      # total ÷ number of bars ("$0.00" if no bars)
    "best": "$3,650.00",         # highest bar amount
    "bars": [                    # chronological
        {"label": "Week 1", "amount": "$1,820", "height": 50, "peak": False},
        # height: int 0–100 scaled to the largest bucket (largest = 100, peak=True → dark bar)
    ],
}
```

Suggested buckets (document yours in code): `week` → 7 daily bars (`Mon`…`Sun` or dates),
`month` → weeks `Week 1`…`Week 5`, `quarter` → 3 monthly bars, `year` → 12 monthly bars.
For empty periods return zero-height bars or an empty list plus `"$0.00"` values — the
template handles empty values gracefully.

**Exports:** the header buttons `Export CSV` and `Print` are demo toasts today. Wire
`reports:export` (GET with `?period=…`, returns `text/csv`) and either `window.print()` on a
print-optimised view or `reports:print`. No third-party libraries.

---

### 4.11 Shop settings

**Route:** `GET /settings/` → `apps.shop_settings.views.index` (namespace `settings`, app `apps.shop_settings`)
**Template:** `apps/shop_settings/templates/shop_settings/index.html`

**Context**

| Key | Type | Notes |
| --- | --- | --- |
| `page_title`, `page_subtitle` | str | `"Settings"`, `"Shop profile, inventory preferences and local data."` |
| `shop` | dict (below) | Current values, pre-filled into the form inputs |
| `page_size_options` | `[{value, label}]` | `"10"`, `"25"`, `"50"` (values as strings to match the select) |
| `storage` | `{database_path, mode, last_backup, app_version}` | `database_path` display `"database/db.sqlite3"`, `mode` `"SQLite · single computer"`, `last_backup` e.g. `"Never"` / `"Dec 22, 2026 · 9:15 PM"`, `app_version` from a single constant |

**`shop` dict & form field names** (already aligned with the template)

| Form field `name` | `shop` key | Validation |
| --- | --- | --- |
| `shop_name` | `name` | required, ≤ 120 chars |
| `shop_phone` | `phone` | optional, ≤ 40 chars |
| `shop_email` | `email` | optional, valid email |
| `shop_address` | `address` | optional, ≤ 255 chars (textarea, newlines allowed) |
| `currency` | `currency` | required, 1–3 chars (e.g. `$`, `₱`, `KSh`); used by every money formatter |
| `receipt_footer` | `receipt_footer` | optional, ≤ 120 chars |
| `low_stock_threshold` | `low_stock_threshold` | integer ≥ 0 — default reorder level for products without their own |
| `page_size` | `page_size` | one of `"10"`, `"25"`, `"50"` |

**Saving:** the form is currently `method="post" data-demo-form` (no `action`). Add
`action="{% url 'settings:save' %}"`, remove `data-demo-form` / `data-demo-message`, and
render errors via `form_field` BoundField mode (field names `shop_name`, `shop_phone`,
etc.) or static-mode `error=` strings. Store the profile as a singleton row
(`ShopSettings.load()` → `pk=1`) and create it lazily with defaults. Success → PRG redirect
to `settings:index` with a success flash (`"Settings saved."`). The Reset button can stay a
plain reset to the last saved values (it already resets the form to server-rendered values).

**Currency symbol** feeds all formatted money strings (dashboard, inventory, POS, receipts,
reports) through one helper (e.g. `format_money(amount, currency=None,
negative=False)`).

**Backup:** the "Back up database" button is a demo toast. `POST /settings/backup/` (CSRF)
should create a consistent copy using Python's `sqlite3.Connection.backup()` (not a raw
file copy while the DB is in use) into e.g. `database/backups/motoshop-YYYYMMDD-HHMMSS.sqlite3`
and redirect back with a flash; `storage.last_backup` reflects the newest backup. If
download is wanted, return the file as an attachment instead. Restoring is out of scope for
now. **Storage** panel values in the template are display-only; the "Local SQLite database"
row shows the database path.

---

## 5. Suggested data model (non-prescriptive sketch)

Use `apps/inventory/models.py` for catalog, `apps/sales/models.py` for transactions, and
`apps/shop_settings/models.py` for settings; add `apps/cashier/` only for held sales (if
implemented). Keep stock movements and transactions in the same SQLite database so checkout
can be one atomic transaction.

```text
Category        name, slug (unique), icon (file name in static/icons/, optional), description?, is_active
Product         name, sku (unique, uppercase), category FK PROTECT, price Decimal(10,2),
                stock_quantity PositiveInteger default 0, reorder_level PositiveInteger default 0,
                unit choices(pcs, bottles, pairs, sets, liters), description Text blank,
                is_active Bool default True, created_at, updated_at
StockMovement   product FK PROTECT, adjustment_type choices(in, out), quantity PositiveInteger,
                stock_before/stock_after PositiveInteger, reason CharField blank,
                created_at, created_by FK user null
Transaction     receipt_number CharField unique, created_at, cashier FK user null,
                customer_name CharField blank, payment_method choices(cash, card, transfer),
                status choices(paid, pending, refunded), subtotal, discount, tax, total,
                amount_tendered, change, tax_rate Decimal (snapshot)
TransactionItem transaction FK CASCADE related_name="items", product FK PROTECT,
                product_name, sku, unit_price Decimal(10,2), quantity PositiveInteger,
                line_total Decimal(12,2)
HeldSale        (optional) customer_name, items as related lines or JSON snapshot, created_at
ShopSettings    singleton: name, phone, email, address, currency, receipt_footer,
                low_stock_threshold, page_size, tax_rate (if configurable), last_backup_at
```

Notes:

- Money: `DecimalField(max_digits=12, decimal_places=2)`; quantities: `PositiveIntegerField`;
  round with `Decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`.
- Use a shared helper/queryset method for **stock status** and **low-stock ordering** so all
  pages agree.
- `receipt_number` generation inside the checkout transaction: count/sequence per year with
  a unique constraint and retry, or a dedicated counter row.
- Timezone: `USE_TZ=True`; `TIME_ZONE` comes from `DJANGO_TIME_ZONE` (default `UTC` — set it
  to the shop's zone, e.g. `Asia/Manila`, so "today" boundaries are local). Always compute
  "today" with `timezone.localdate()` / `timezone.localtime()`.
- No shop-app migrations exist yet; create them with `manage.py makemigrations` when models
  are added, then `manage.py migrate`. `database/db.sqlite3` is gitignored.

---

## 6. Removing the preview hooks (checklist)

`static/js/main.js` intercepts these hooks. Replace them module by module; no changes to
`main.js` are required for classic full-page forms (keep `data-modal-*` attributes).

| File | What to change |
| --- | --- |
| `apps/inventory/templates/inventory/partials/product_form.html` | Remove `data-demo-form` / `data-demo-message`; add `action`; add hidden id for edit; remove the "Preview only" note. Field names unchanged. |
| `apps/inventory/templates/inventory/partials/stock_form.html` | Same; switch `product` option values to PKs; pre-select the row's product. |
| `apps/inventory/templates/inventory/index.html` | Add/edit/delete/stock actions: per-row edit/stock modals or fetch prefill; delete modal `confirm_toast` → real form (`confirm_form`) posting to `product_delete`; remove "Sample data" chip from the card header. |
| `apps/cashier/templates/cashier/index.html` | Add button → POST form to `cart_add`; qty −/+, remove → POST forms to `cart_update` / `cart_remove`; Clear modal → form to `cart_clear`; Charge & Hold → POST (`checkout`, `cart_hold`) inside the checkout `<form>` with `customer_name`, `payment_method`; remove `data-demo-toast`s; decide chips (keep JS preview filter or server `?category=`); remove "Sample data" chip; add empty-cart state. |
| `apps/sales/templates/sales/index.html` | Row View → per-row receipt modal or fetch `sales:receipt`; Export button → link to `sales:export`; receipt "Print Receipt" `confirm_toast` → real print; remove "Sample data" chip. |
| `apps/reports/templates/reports/index.html` | Export CSV → link to `reports:export` with `?period=`; Print → `window.print()` / print view; period select already GET; remove "Sample data" chip. |
| `apps/shop_settings/templates/shop_settings/index.html` | Form: remove `data-demo-form` / `data-demo-message`, add `action="{% url 'settings:save' %}"`; Backup button → POST form to `settings:backup`; use BoundField fields or `error=` strings. |
| `templates/components/topbar.html` | Bell and account chip `data-demo-toast`s → real notification/account behaviour or leave static. |
| `templates/base.html` | Add the flash-message → toast bridge (§3.5) if using `django.contrib.messages`. Footer text ("Frontend preview — sample data only…") → real copy. |
| `apps/core/tests.py` | Keep routing/asset tests; update assertions that look for sample numbers/chips; add tests for each new endpoint. |

Rule of thumb: **an element keeps `data-demo-toast` only while its feature is still
preview-only.**

---

## 7. Acceptance checklist for the backend hand-off

- [ ] `.\venv\Scripts\python.exe manage.py check` and `manage.py test` pass.
- [ ] Every sample constant in §2 is removed or replaced by real context; no "Sample data" chips remain.
- [ ] Product CRUD works with server-side validation; SKU uniqueness is enforced; deleting/archiving keeps old receipts readable.
- [ ] Stock adjustments are audited and cannot make stock negative; opening stock is recorded.
- [ ] GET filters (`q`, `category`, `status`, `period`, `page`) actually filter; form state is preserved; empty results show the existing empty states.
- [ ] Cart totals, discount, tax and grand total are computed on the server; client-supplied prices/totals are ignored.
- [ ] Checkout is atomic, re-checks stock, deducts stock, writes `Transaction` + `TransactionItem` + `StockMovement`, generates unique receipt numbers, clears the cart, and blocks double submits.
- [ ] Receipt preview shows the clicked transaction (per-row modal or fetch partial); Shop Settings values appear on the receipt.
- [ ] Dashboard and Reports statistics are computed from the same helpers and agree with Inventory (low stock counts, stock statuses) and Sales History (revenue/totals).
- [ ] Money formatting uses the Settings currency everywhere and `ROUND_HALF_UP`.
- [ ] CSV export, backup and print hooks are wired (or their buttons are removed).
- [ ] Timezone: "today" uses the shop's local timezone (`DJANGO_TIME_ZONE`), not UTC dates.
- [ ] New tests cover creation validation, stock adjustment, search, cart operations, checkout stock deduction, receipt/history filters and statistics.

---

## 8. Deployment / packaging notes (for later)

- Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0` and `DJANGO_ALLOWED_HOSTS` for the packaged app.
- Run `collectstatic` (outputs to `staticfiles/`) if serving static files through a production server; for the planned local launcher, `runserver --noreload` (or a small local WSGI server) with `DEBUG=0` works if `staticfiles` is served or `DEBUG` static serving is replaced.
- SQLite file lives in `database/db.sqlite3`; back it up with the Settings backup feature. Never commit it.
- Node.js is not needed at runtime; only `static/css/output.css` is served.
- Everything must keep working with no network connection.
