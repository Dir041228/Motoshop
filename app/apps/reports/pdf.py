"""Local, offline PDF report rendering with WeasyPrint.

Everything needed for PDF output stays on the computer:

* report data comes from the existing Report view helpers and the local
  SQLite database,
* fonts are local files in ``app/static/fonts/`` (Noto Sans / Noto Sans Mono),
* the WeasyPrint engine and its Pango/GTK DLLs are part of ``runtime/``,
* a restricted URL fetcher rejects HTTP(S) and any file outside the font
  folder, so rendering cannot load remote resources.

PDF bytes are kept in memory. WeasyPrint copies ``@font-face`` fonts into a
temporary folder; that folder is removed after each render.
"""

from __future__ import annotations

import os
import re
import shutil
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from django.conf import settings
from django.template.loader import render_to_string
from django.utils.text import get_valid_filename

REPORT_TYPE = "Sales-Inventory-Report"
REPORT_TYPE_LABEL = "Sales and Inventory Report"
MAX_FILENAME_LENGTH = 120

FONT_FILES = {
    "regular": "NotoSans-Regular.ttf",
    "bold": "NotoSans-Bold.ttf",
    "mono": "NotoSansMono-Regular.ttf",
}


class PDFGenerationError(Exception):
    """Raised when a PDF report cannot be produced."""


def configure_weasyprint_runtime() -> Path | None:
    """Point WeasyPrint at the bundled Windows DLLs and fontconfig file.

    The variables must exist before ``weasyprint`` is imported because its
    text module loads Pango/GTK DLLs at import time. On non-Windows computers
    the system libraries are used and nothing is changed.
    """
    gtk_dir = Path(settings.PROJECT_ROOT) / "runtime" / "gtk"
    if os.name == "nt" and (gtk_dir / "bin").is_dir():
        bin_dir = str(gtk_dir / "bin")
        entries = [
            entry
            for entry in os.environ.get("WEASYPRINT_DLL_DIRECTORIES", "").split(";")
            if entry
        ]
        if bin_dir not in entries:
            entries.insert(0, bin_dir)
            os.environ["WEASYPRINT_DLL_DIRECTORIES"] = ";".join(entries)
        fonts_conf = gtk_dir / "etc" / "fonts" / "fonts.conf"
        if fonts_conf.is_file() and not os.environ.get("FONTCONFIG_FILE"):
            os.environ["FONTCONFIG_FILE"] = str(fonts_conf)
        return gtk_dir
    return None


def font_paths() -> dict[str, str]:
    """Return local font files as file:// URIs for @font-face rules."""
    fonts_dir = Path(settings.BASE_DIR) / "static" / "fonts"
    result = {}
    for key, filename in FONT_FILES.items():
        path = (fonts_dir / filename).resolve()
        if not path.is_file():
            raise PDFGenerationError(
                "A PDF report font is missing from the MotoShop package. "
                "Extract the full MotoShop ZIP again, or contact your supplier."
            )
        result[key] = path.as_uri()
    return result


def _local_url_fetcher():
    """Create a WeasyPrint URL fetcher that never opens a remote resource."""
    from weasyprint.urls import URLFetcher

    fonts_root = (Path(settings.BASE_DIR) / "static" / "fonts").resolve()

    class LocalReportURLFetcher(URLFetcher):
        def __init__(self):
            super().__init__(
                timeout=5,
                allowed_protocols={"file", "data"},
                allow_redirects=False,
            )

        def fetch(self, url, headers=None):
            scheme = urlsplit(url).scheme.lower()
            if scheme == "file":
                raw_path = unquote(urlsplit(url).path)
                path = Path(url2pathname(raw_path)).resolve()
                if path != fonts_root and fonts_root not in path.parents:
                    raise ValueError(f"Local resource outside the report folder: {url}")
            elif scheme != "data":
                raise ValueError(f"External resources are disabled for PDF reports: {url}")
            return super().fetch(url, headers)

    return LocalReportURLFetcher()


def build_filename(report_type: str = REPORT_TYPE, generated_on: date | None = None) -> str:
    """Build a safe download filename from the report type and date."""
    generated_on = generated_on or date.today()
    component = re.sub(r"[^A-Za-z0-9]+", "-", report_type or "").strip("-")
    component = re.sub(r"-{2,}", "-", component) or "Report"
    raw = f"MotoShop-{component}-{generated_on.strftime('%Y-%m-%d')}.pdf"
    # Defensive: keep only safe filename characters and never allow a path.
    safe = get_valid_filename(raw)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", safe).strip(".-")
    safe = re.sub(r"\.{2,}", ".", safe)
    if not safe.lower().endswith(".pdf"):
        safe = f"{safe}.pdf"
    if len(safe) > MAX_FILENAME_LENGTH:
        stem = safe[:-4][: MAX_FILENAME_LENGTH - 4].rstrip(".-")
        safe = f"{stem}.pdf"
    return safe or "MotoShop-Report.pdf"


def _cleanup_font_config(font_config) -> None:
    """Remove the temporary folder WeasyPrint creates for @font-face fonts."""
    folder = getattr(font_config, "_folder", None)
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
        try:
            font_config._folder = None
        except Exception:  # pragma: no cover - defensive only
            pass


def render_pdf(context: dict, template_name: str = "reports/pdf.html") -> bytes:
    """Render a report template to PDF bytes locally."""
    configure_weasyprint_runtime()
    try:
        from weasyprint import HTML
        from weasyprint.text.fonts import FontConfiguration
    except Exception as exc:  # missing package or missing native library
        raise PDFGenerationError(
            "The PDF engine is not available in this MotoShop package. "
            "Extract the full MotoShop ZIP again, or contact your supplier."
        ) from exc

    html = render_to_string(template_name, context)
    font_config = FontConfiguration()
    try:
        document = HTML(
            string=html,
            url_fetcher=_local_url_fetcher(),
        )
        pdf = document.write_pdf(font_config=font_config)
    except PDFGenerationError:
        raise
    except Exception as exc:
        raise PDFGenerationError("The PDF report could not be generated.") from exc
    finally:
        _cleanup_font_config(font_config)

    if not pdf or not bytes(pdf).startswith(b"%PDF-"):
        raise PDFGenerationError("The PDF engine returned an invalid document.")
    return bytes(pdf)
