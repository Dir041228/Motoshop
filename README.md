# MotoShop — Offline Motorcycle Shop Inventory & POS

Single-computer, fully offline inventory and cashier system for a motorcycle parts shop.
Built with **Django + SQLite + Django Templates + Tailwind CSS + vanilla JavaScript**.

> **Status: frontend scaffold (v0.1.0) — preview only.**
> All six pages are designed and interactive, but every number, table row and form on
> them is **sample display data**. There are no shop models, no migrations for business
> data, no cart logic, no stock deduction, no payment handling and no sales calculations
> yet. Those are the backend partner's work — see [`docs/BACKEND_INTEGRATION.md`](docs/BACKEND_INTEGRATION.md).

---

## 1. What is in the box

| Area | State |
| --- | --- |
| Six modules: Dashboard, Inventory, Cashier / POS, Sales History, Reports, Settings | Routed, rendered, styled |
| Global layout (`base.html`), dark sidebar, sticky topbar, footer | Done |
| Reusable components: stat cards, status badges, buttons, form fields, modals, tables, pagination, empty state, toast | Done |
| Local Tailwind CSS build (v4, CSS-first theme) | Done, compiled to `static/css/output.css` |
| Vanilla JS: off-canvas sidebar, accessible modals, toasts, preview form hooks, POS category chips | Done |
| Icon set: 62 official Lucide SVG files in `static/icons/`, inlined by `{% icon %}` (no icon font, no sprite request) | Done |
| Smoke tests (`manage.py test`) | 5 tests, passing |
| Models, business logic, real DB queries, checkout, stock movements, exports, printing | **Not started (by design)** |
| One-click desktop launcher | **Not started (by design)** — see §9 |

Everything is served from the local machine: **no CDN, no external fonts, no external
APIs, no JS framework, no Node server, no REST API, no build step at runtime.**

---

## 2. Stack

| Layer | Choice |
| --- | --- |
| Backend | Python 3.14 (tested with 3.14.8), Django 6.1.4 (MVT) |
| Database | SQLite at `database/db.sqlite3` (local file) |
| Templates | Django Templates (server-rendered HTML, template inheritance) |
| Styling | Tailwind CSS 4.3 (`@tailwindcss/cli`), compiled locally to one static file |
| Interactivity | Vanilla JavaScript (`static/js/main.js`, no dependencies) |
| Icons | 62 official Lucide SVG files in `static/icons/` (`lucide-static` v1.95.0, ISC / Feather MIT — see `THIRD_PARTY_NOTICES.md`), inlined by the `{% icon %}` tag |
| Fonts | Local system font stack (`Segoe UI`, `ui-sans-serif`, fallbacks) |
| Node.js | Build-time only, needed **only** when you change CSS or Tailwind classes |

---

## 3. Requirements

- **Python 3.12+** (project venv and Django 6.1.4 are already installed in `venv/` on this machine).
- **Node.js 20+** and npm — only to rebuild Tailwind CSS. Not needed to run the app.
- Windows, macOS or Linux. All commands below show Windows PowerShell (the project's
  primary target); macOS/Linux users replace `.\venv\Scripts\python.exe` with `venv/bin/python`.
- No internet connection is required after installation.

---

## 4. Quick start

Run everything from the repository root (`C:\Users\Dri\Documents\Motoshop`).

```powershell
# 1) Python dependencies (reuse the existing venv)
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) CSS toolchain (only needed if you change templates / Tailwind classes)
npm install

# 3) Compile Tailwind locally -> static/css/output.css
npm run build:css

# 4) Create/upgrade the local SQLite database (built-in Django tables only so far)
.\venv\Scripts\python.exe manage.py migrate

# 5) Start the development server
.\venv\Scripts\python.exe manage.py runserver
```

Open <http://127.0.0.1:8000/> in a browser.

| Page | URL |
| --- | --- |
| Dashboard | `/` |
| Inventory | `/inventory/` |
| Cashier / POS | `/cashier/` |
| Sales History | `/sales/` |
| Reports | `/reports/` |
| Settings | `/settings/` |
| Django admin | `/admin/` |

> `static/css/output.css` is committed, so steps 2–3 are **not** required just to look at
> the pages. Run them after editing any template, `static/css/input.css` or JS class names.

### Fresh machine (no `venv` yet)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm install
npm run build:css
python manage.py migrate
python manage.py runserver
```

(`pip` is not on the global PATH on this machine — always go through `.\venv\Scripts\python.exe -m pip`.)

---

## 5. npm scripts

| Script | What it does |
| --- | --- |
| `npm run build:css` | Compiles `static/css/input.css` → `static/css/output.css` (minified). Run after changing templates/classes. |
| `npm run watch:css` | Same build in watch mode while developing. Stop with `Ctrl+C`. |

Tailwind v4 scans `templates/`, `apps/` and `static/js/` (declared with `@source` in
`input.css`). **Class names that Tailwind should generate must appear as literal text in
templates/CSS/Python class attributes** — never build them dynamically in JavaScript.

---

## 6. Environment variables (all optional)

Settings live in `config/settings.py` and have safe local defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | dev-only key | **Set before packaging/distributing.** |
| `DJANGO_DEBUG` | `True` | `0`/`false` disables debug mode. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1],testserver` | Comma-separated host list. |
| `DJANGO_TIME_ZONE` | `UTC` | e.g. `Asia/Manila` so "today's sales" matches the shop's clock later. |

---

## 7. Project structure

```text
Motoshop/
├── manage.py
├── requirements.txt              # Django==6.1.4 (keep minimal — offline runtime)
├── package.json / package-lock.json  # Tailwind CLI devDependencies + scripts (build-only)
├── README.md
├── .gitignore
├── config/
│   ├── settings.py               # apps, SQLite path, static dirs, env overrides
│   ├── urls.py                   # "/" + /inventory/ /cashier/ /sales/ /reports/ /settings/ /admin/
│   ├── asgi.py, wsgi.py
├── apps/
│   ├── core/                     # shared presentation helpers (no models, no business logic)
│   │   ├── templatetags/ui_tags.py   # {% icon %} tag (inlines static/icons/<name>.svg)
│   │   └── tests.py              # 5 smoke tests (routing, layout, local assets)
│   ├── dashboard/                # views.py: SAMPLE_* context  | templates/dashboard/index.html
│   ├── inventory/                # product list, add/edit/delete & stock modals
│   │   └── templates/inventory/partials/{product_form,stock_form}.html
│   ├── cashier/                  # POS layout, product cards, current-sale cart
│   ├── sales/                    # history table + receipt preview modal
│   │   └── templates/sales/partials/receipt_preview.html
│   ├── reports/                  # period filter, charts, top products, low stock
│   └── shop_settings/            # /settings/ (named "shop_settings" to avoid clashing with django.conf.settings)
├── templates/
│   ├── base.html                 # layout: sidebar + topbar + main + footer + toast container
│   ├── components/
│   │   ├── sidebar.html          # dark charcoal navigation, active state from resolver namespace
│   │   ├── topbar.html           # page title/subtitle, date, New Sale, bell, account chip
│   │   ├── stat_card.html        # KPI card (label, value, icon, tone, trend, hint)
│   │   ├── status_badge.html     # success | warning | danger | info | brand | neutral
│   │   ├── button.html           # link/button, variants & sizes, icons, data-* pass-through
│   │   ├── form_field.html       # static-mode inputs/selects/textareas + BoundField mode
│   │   ├── modal.html            # accessible dialog (message or body_template, footer actions)
│   │   ├── table.html            # generic data table from columns/rows structures
│   │   ├── pagination.html       # summary + page links
│   │   └── empty_state.html
│   └── pages/                    # reserved for shared, non-module pages (.gitkeep)
├── static/
│   ├── css/input.css             # Tailwind source: @theme tokens + @layer components
│   ├── css/output.css            # compiled stylesheet (committed — do not edit by hand)
│   ├── js/main.js                # sidebar, modals, toasts, preview hooks, POS chips
│   ├── images/{favicon.svg,logo-mark.svg}
│   ├── icons/                    # 62 Lucide SVG icons (activity.svg … x.svg), README.md, LICENSE-lucide.txt
│   ├── fonts/                    # reserved for future local fonts (.gitkeep)
├── theme/                        # design reference / exports (.gitkeep)
├── database/                     # .gitkeep; db.sqlite3 is created by `migrate` and gitignored
└── docs/
    ├── FRONTEND_GUIDE.md         # design system, components, JS hooks, how to add pages
    └── BACKEND_INTEGRATION.md    # URL map, context contracts, form/field rules, data shapes
```

---

## 8. How the placeholder works (and how to spot it)

- Each app's `views.py` contains clearly marked `SAMPLE_*` constants and sample option
  lists. Replace those with real context from models/services — the templates stay as they are.
- Cards fed by sample data carry a small **"Sample data"** chip; the footer says
  *"Frontend preview — sample data only, no database records yet."*
- Filters (`q`, `category`, `status`, `period`) are plain **GET forms**. Views echo the
  query string back as form state only — no filtering happens yet.
- Preview-only interactions are marked with data attributes handled by `static/js/main.js`:

  | Attribute | Behaviour today | Backend action |
  | --- | --- | --- |
  | `data-demo-form` on a `<form>` | Blocks submit, closes the modal, shows an info toast (`data-demo-message`) | Remove the attribute, set `action`/`method`, render a real Django form |
  | `data-demo-toast="…"` on a button | Shows an info toast | Replace with a real link/button/form |
  | `data-modal-open` / `data-modal-close` | Opens/closes modal dialogs | Keep — behaviour stays useful |
  | `data-category-filter` / `data-product-category` | Client-side preview filter of POS cards | Replace with server-side filtering or keep as progressive enhancement |

- Sample numbers are intentionally consistent across pages (e.g. `TX-2026-0086` =
  5 items = `$83.48`; the POS cart totals `$156.98`). They are **illustrations only**.

---

## 9. Future desktop launcher (not implemented yet)

The project is laid out so a small launcher can later be added **without restructuring**:

1. It would start `manage.py runserver 127.0.0.1:<port> --noreload` (or waitress) using the
   bundled Python environment.
2. Wait until the port responds, then open the system browser at `http://127.0.0.1:<port>/`.
3. Optionally stop the server when the launcher window closes.

Preparation already in place: single settings module, SQLite file in `database/`, compiled
static assets in `static/`, no Node.js at runtime, `STATIC_ROOT` defined for
`collectstatic`, env-overridable secret/debug/hosts/timezone. Nothing is packaged yet.

---

## 10. Tests

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py test
```

`apps/core/tests.py` currently holds 5 smoke tests: each module's URL renders inside
`base.html` with sidebar/topbar, all sidebar links exist, filter query strings are
accepted, compiled assets exist on disk, and pages reference local assets only.

---

## 11. Who works on what

### Frontend developer

| File / folder | Why |
| --- | --- |
| `templates/base.html`, `templates/components/*` | Layout and reusable components |
| `apps/<module>/templates/<module>/**` | Page markup, modals, partials |
| `static/css/input.css` (+ rebuild `static/css/output.css`) | Theme tokens and component classes |
| `static/js/main.js` | Sidebar, modals, toasts, progressive enhancements |
| `static/icons/` | Icon library — one SVG file per icon (`<name>.svg`); add or replace files here, use them with `{% icon "<name>" "h-5 w-5" %}` |
| `static/images/`, `static/fonts/` | Local visual assets |
| `apps/core/templatetags/ui_tags.py` | `{% icon %}` tag that inlines files from `static/icons/` |
| `theme/` | Design reference |
| `docs/FRONTEND_GUIDE.md` | Conventions and recipes |

### Backend developer

| File / folder | Why |
| --- | --- |
| `config/settings.py`, `config/urls.py` | Settings, installed apps, root URL map |
| `apps/<module>/models.py`, `migrations/`, `services.py`, `forms.py`, `admin.py` (to be created) | Data model and business rules |
| `apps/<module>/views.py` | Replace `SAMPLE_*` with real querysets/context; handle POST |
| `apps/<module>/urls.py` | Module routes (create/edit/adjust/checkout/receipt/export…) |
| `apps/inventory/templates/inventory/partials/*`, `apps/sales/templates/sales/partials/receipt_preview.html`, `apps/shop_settings/templates/shop_settings/index.html` | Remove `data-demo-form` / demo toasts and wire real forms (coordinate with frontend on markup) |
| `apps/core/tests.py` + new tests | Update/expand tests once real data replaces sample data |
| `database/`, `requirements.txt` | SQLite file, runtime dependencies |
| `docs/BACKEND_INTEGRATION.md` | Contracts for every context variable and endpoint |

---

## 12. Documentation

- **[docs/FRONTEND_GUIDE.md](docs/FRONTEND_GUIDE.md)** — design tokens, component
  parameters with copy-paste examples, JS hooks, how to add a page, Tailwind workflow.
- **[docs/BACKEND_INTEGRATION.md](docs/BACKEND_INTEGRATION.md)** — URL map, exact template
  context contracts, GET/POST parameters, validation rules, data shapes for product
  listing/creation/editing, stock adjustments, product search, cart, checkout, transaction
  history, dashboard statistics, reports and settings.

---

## 13. Not implemented yet (on purpose)

- Models/migrations for products, categories, stock movements, sales, settings.
- Cart logic, price/tax/discount calculation, stock deduction, payment, refunds.
- Receipt persistence, printing, CSV export, database backup.
- Staff accounts/roles, authentication on shop pages.
- Desktop launcher / packaging.
