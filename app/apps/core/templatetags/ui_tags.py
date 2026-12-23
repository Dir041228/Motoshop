"""
Reusable presentation template tags.

Usage in any template:
    {% load ui_tags %}
    {% icon "shopping-cart" "h-5 w-5" %}

Icons are official Lucide SVG files stored in ``static/icons/<name>.svg``
(downloaded from the ``lucide-static`` package, v1.95.0, ISC License; some
glyphs derive from Feather, MIT). See ``static/icons/LICENSE-lucide.txt`` and
``THIRD_PARTY_NOTICES.md`` at the project root for the licence texts.

The ``icon`` tag reads the requested SVG file and inlines its shapes into the
page, so icons:
  * need no internet connection, icon font, or sprite request,
  * inherit the surrounding text colour via ``stroke="currentColor"``,
  * are sized and coloured with the CSS classes passed as the second argument.

Adding a new icon
-----------------
1. Save a 24x24 stroke icon as ``static/icons/<name>.svg`` using a lowercase,
   hyphenated file name (for example Lucide's SVG for that icon).
2. Use it in a template: ``{% icon "<name>" "h-4 w-4" %}``.

Nothing else is required — there is no Python icon list to edit. Files are
read on each render, so adding or replacing an SVG takes effect immediately.
"""

import re
from pathlib import Path

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

# <project root>/static/icons — the single place where icon SVGs live.
ICON_DIR = Path(__file__).resolve().parents[3] / "static" / "icons"

# Lowercase kebab-case only: blocks path traversal ("../") and stray files.
_ICON_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_LEADING_COMMENT_RE = re.compile(r"^\s*<!--.*?-->\s*", re.DOTALL)
_SVG_BLOCK_RE = re.compile(r"<svg\b[^>]*>(.*?)</svg>", re.DOTALL)


def _read_icon_markup(name: str) -> str | None:
    """Return the inner shapes of ``static/icons/<name>.svg`` (or ``None``)."""
    if not _ICON_NAME_RE.fullmatch(name):
        return None
    try:
        text = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    except OSError:
        return None
    text = _LEADING_COMMENT_RE.sub("", text, count=1)
    match = _SVG_BLOCK_RE.search(text)
    if not match:
        return None
    return match.group(1).strip()


@register.simple_tag
def icon(name: str, css_class: str = "h-5 w-5"):
    """Render an inline SVG icon from ``static/icons/<name>.svg``.

    Example: ``{% icon "search" "h-4 w-4" %}``. Unknown names render nothing
    instead of breaking the page. The shapes inside the file are kept as
    downloaded; the wrapper attributes (classes, ``currentColor`` and the
    slightly lighter 1.75 stroke used across the design) are applied here.
    """
    body = _read_icon_markup(name)
    if body is None:
        return ""
    return format_html(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" '
        'fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" '
        'stroke-linejoin="round" class="{}" aria-hidden="true" focusable="false">{}</svg>',
        css_class,
        mark_safe(body),  # noqa: S308 - local, trusted static asset
    )
