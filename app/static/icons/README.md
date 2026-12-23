# Icons

This folder is the icon library for the MotoShop interface.

- **What is here:** 62 official [Lucide](https://lucide.dev) icons as individual SVG files
  (`activity.svg`, `wallet.svg`, `shopping-cart.svg`, …), plus `LICENSE-lucide.txt`.
  They were downloaded from the `lucide-static` npm package, version **1.95.0**
  (`https://unpkg.com/lucide-static@1.95.0/icons/<name>.svg`).
- **Format:** one icon per file, 24×24 `viewBox`, stroke-based, `stroke="currentColor"`,
  lowercase kebab-case file name. You can open any file directly in a browser to preview it.
- **How icons are used:** the `{% icon "name" "classes" %}` template tag
  (`apps/core/templatetags/ui_tags.py`) reads `static/icons/<name>.svg` and inlines its
  shapes into the page with the given classes, for example:

  ```django
  {% load ui_tags %}
  {% icon "wallet" "h-5 w-5 text-brand-600" %}
  ```

  Inlining lets every icon inherit the surrounding text colour. The tag applies the CSS
  classes and a `1.75` stroke width; the downloaded files keep Lucide's default `2`.
- **Adding an icon:** save the new SVG here as `<name>.svg` (for example from
  <https://lucide.dev/icons>), then use `{% icon "<name>" "h-4 w-4" %}` in a template.
  There is no Python list to edit and no CSS rebuild needed; files are read on each render.
- **Unknown names** (or typos) render nothing silently. `manage.py test` checks that every
  icon referenced in templates and sample data has a matching file here.
- **Licence:** Lucide is ISC licensed; some glyphs derive from Feather (MIT). See
  `LICENSE-lucide.txt` in this folder and `THIRD_PARTY_NOTICES.md` at the project root.
