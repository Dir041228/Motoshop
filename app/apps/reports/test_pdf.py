"""Tests for the offline PDF report download.

The tests inspect the generated PDF bytes directly (pages, A4 size, page
numbers and text) without adding a PDF-reading library to the runtime.
"""

from __future__ import annotations

import re
import socket
import tempfile
import zlib
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.inventory.models import Category, Product, StockMovement
from apps.sales.models import Transaction, TransactionItem
from apps.sales.services import checkout

from . import pdf as pdf_reports
from .views import _bounds, _date_range_label


# ---------------------------------------------------------------------------
# Minimal PDF reader for the test suite (stdlib only)
# ---------------------------------------------------------------------------


def _decompress_stream(header: bytes, data: bytes) -> bytes:
    if b"FlateDecode" in header:
        return zlib.decompress(data)
    return data


def _parse_pdf_objects(pdf_bytes: bytes):
    objects: dict[int, str] = {}
    streams: dict[int, bytes] = {}
    pos = 0
    obj_re = re.compile(rb"(\d+)\s+0\s+obj\b")
    while True:
        match = obj_re.search(pdf_bytes, pos)
        if not match:
            break
        num = int(match.group(1))
        start = match.end()
        stream_kw = pdf_bytes.find(b"stream", start)
        endobj_kw = pdf_bytes.find(b"endobj", start)
        if stream_kw != -1 and (endobj_kw == -1 or stream_kw < endobj_kw):
            header = pdf_bytes[start:stream_kw]
            data_start = stream_kw + len(b"stream")
            if pdf_bytes[data_start : data_start + 2] == b"\r\n":
                data_start += 2
            elif pdf_bytes[data_start : data_start + 1] == b"\n":
                data_start += 1
            length_match = re.search(rb"/Length\s+(\d+)", header)
            if length_match:
                length = int(length_match.group(1))
                data = pdf_bytes[data_start : data_start + length]
                after = data_start + length
            else:
                endstream = pdf_bytes.find(b"endstream", data_start)
                data = pdf_bytes[data_start:endstream].rstrip(b"\r\n")
                after = endstream
            endstream_pos = pdf_bytes.find(b"endstream", after)
            endobj_pos = pdf_bytes.find(
                b"endobj", endstream_pos + 9 if endstream_pos != -1 else after
            )
            objects[num] = header.decode("latin1")
            streams[num] = _decompress_stream(header, data)
            pos = endobj_pos + 6 if endobj_pos != -1 else after
        else:
            if endobj_kw == -1:
                break
            objects[num] = pdf_bytes[start:endobj_kw].decode("latin1")
            pos = endobj_kw + 6

    # PDF 1.5+ packs small objects inside object streams.
    for num, data in list(streams.items()):
        header = objects.get(num, "")
        if "/Type /ObjStm" not in header:
            continue
        first_match = re.search(r"/First\s+(\d+)", header)
        if not first_match:
            continue
        first = int(first_match.group(1))
        text = data.decode("latin1")
        numbers = [int(value) for value in text[:first].split()]
        pairs = list(zip(numbers[0::2], numbers[1::2]))
        for index, (obj_num, offset) in enumerate(pairs):
            start = first + offset
            end = (
                first + pairs[index + 1][1]
                if index + 1 < len(pairs)
                else len(text)
            )
            objects[obj_num] = text[start:end].strip()
    return objects, streams


def _collect_page_objects(objects: dict[int, str]) -> list[int]:
    pages_root = None
    for body in objects.values():
        if "/Type /Catalog" in body:
            match = re.search(r"/Pages\s+(\d+)\s+0\s+R", body)
            if match:
                pages_root = int(match.group(1))
                break
    if pages_root is None:
        return sorted(
            num
            for num, body in objects.items()
            if "/Type /Page" in body and "/Type /Pages" not in body
        )

    pages: list[int] = []

    def visit(num: int):
        body = objects.get(num, "")
        if "/Type /Pages" in body:
            match = re.search(r"/Kids\s*\[(.*?)\]", body, re.S)
            if match:
                for kid in re.findall(r"(\d+)\s+0\s+R", match.group(1)):
                    visit(int(kid))
        elif "/Type /Page" in body:
            pages.append(num)

    visit(pages_root)
    return pages


def _parse_cmap(data: bytes) -> dict[int, str]:
    text = data.decode("latin1")
    cmap: dict[int, str] = {}
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            cmap[int(src, 16)] = bytes.fromhex(dst).decode(
                "utf-16-be", errors="replace"
            )
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        pattern = (
            r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*"
            r"(?:<([0-9A-Fa-f]+)>|\[(.*?)\])"
        )
        for match in re.finditer(pattern, block, re.S):
            start = int(match.group(1), 16)
            end = int(match.group(2), 16)
            if match.group(3):
                base = int(match.group(3), 16)
                for code in range(start, end + 1):
                    value = base + code - start
                    cmap[code] = bytes.fromhex(f"{value:04x}").decode(
                        "utf-16-be", errors="replace"
                    )
            else:
                for offset, dst in enumerate(
                    re.findall(r"<([0-9A-Fa-f]+)>", match.group(4))
                ):
                    cmap[start + offset] = bytes.fromhex(dst).decode(
                        "utf-16-be", errors="replace"
                    )
    return cmap


def _page_font_maps(objects, streams, page_body: str) -> dict[str, dict[int, str]]:
    resources_body = ""
    match = re.search(r"/Resources\s+(\d+)\s+0\s+R", page_body)
    if match:
        resources_body = objects.get(int(match.group(1)), "")
    else:
        match = re.search(r"/Resources\s*<<(.*?)>>\s*/", page_body, re.S)
        if match:
            resources_body = match.group(1)
    font_dict = ""
    match = re.search(r"/Font\s+(\d+)\s+0\s+R", resources_body)
    if match:
        font_dict = objects.get(int(match.group(1)), "")
    else:
        match = re.search(r"/Font\s*<<(.*?)>>", resources_body, re.S)
        if match:
            font_dict = match.group(1)
    maps = {}
    for name, num in re.findall(
        r"/([A-Za-z0-9_.-]+)\s+(\d+)\s+0\s+R", font_dict
    ):
        font_body = objects.get(int(num), "")
        cmap_match = re.search(r"/ToUnicode\s+(\d+)\s+0\s+R", font_body)
        if cmap_match:
            maps[name] = _parse_cmap(streams.get(int(cmap_match.group(1)), b""))
    return maps


def extract_pdf_pages(pdf_bytes: bytes) -> list[str]:
    """Return the extracted text of each PDF page (in page order)."""
    objects, streams = _parse_pdf_objects(pdf_bytes)
    pages = []
    token_re = re.compile(
        r"/([A-Za-z0-9_.-]+)\s+[-\d.]+\s+Tf"
        r"|<([0-9A-Fa-f]+)>"
        r"|\((?:\\.|[^\\()])*\)\s*Tj"
        r"|\bBT\b|\bET\b|\bTm\b|\bTd\b|\bTD\b|T\*"
    )
    for page_num in _collect_page_objects(objects):
        page_body = objects.get(page_num, "")
        content = b""
        match = re.search(r"/Contents\s+(\d+)\s+0\s+R", page_body)
        if match:
            content = streams.get(int(match.group(1)), b"")
        else:
            match = re.search(r"/Contents\s*\[(.*?)\]", page_body, re.S)
            if match:
                content = b"".join(
                    streams.get(int(num), b"")
                    for num in re.findall(r"(\d+)\s+0\s+R", match.group(1))
                )
        font_maps = _page_font_maps(objects, streams, page_body)
        current_font = None
        output: list[str] = []
        for token in token_re.finditer(content.decode("latin1")):
            whole = token.group(0)
            if whole.endswith("Tf"):
                current_font = token.group(1)
            elif token.group(2):
                cmap = font_maps.get(current_font, {})
                hex_data = token.group(2)
                for index in range(0, len(hex_data) - 3, 4):
                    code = int(hex_data[index : index + 4], 16)
                    output.append(cmap.get(code, chr(code)))
            elif whole in ("BT", "Tm", "Td", "TD", "T*"):
                if output and not output[-1].endswith(("\n", " ")):
                    output.append("\n")
        pages.append("".join(output))
    return pages


def pdf_page_boxes(pdf_bytes: bytes) -> list[tuple[float, float]]:
    objects, _streams = _parse_pdf_objects(pdf_bytes)
    boxes = []
    pattern = re.compile(
        r"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]"
    )
    for page_num in _collect_page_objects(objects):
        body = objects.get(page_num, "")
        match = pattern.search(body)
        if not match:
            parent = re.search(r"/Parent\s+(\d+)\s+0\s+R", body)
            if parent:
                match = pattern.search(objects.get(int(parent.group(1)), ""))
        if match:
            boxes.append((float(match.group(3)), float(match.group(4))))
    return boxes


class ReportPDFTestCase(TestCase):
    def setUp(self):
        self.parts = Category.objects.get(slug="motorcycle-parts")
        self.oils = Category.objects.get(slug="engine-oils")
        self.oil = Product.objects.create(
            name="Engine Oil 10W-40 (1L)",
            sku="OIL-2004",
            category=self.oils,
            price=Decimal("12.75"),
            stock_quantity=20,
            reorder_level=2,
        )
        self.brake = Product.objects.create(
            name="Brake Pad Set – Front",
            sku="BRK-1001",
            category=self.parts,
            price=Decimal("24.50"),
            stock_quantity=20,
            reorder_level=3,
        )
        self.low = Product.objects.create(
            name="Clutch Cable – Heavy Duty",
            sku="CLT-2310",
            category=self.parts,
            price=Decimal("55.00"),
            stock_quantity=2,
            reorder_level=2,
        )
        self.old_lever = Product.objects.create(
            name="Old Brake Lever",
            sku="LEV-9000",
            category=self.parts,
            price=Decimal("30.00"),
            stock_quantity=20,
            reorder_level=0,
        )

    def make_sale(self, items, tendered=Decimal("500.00")):
        return checkout(items=items, amount_tendered=tendered)

    def age_transaction(self, transaction, days):
        past = timezone.now() - timedelta(days=days)
        Transaction.objects.filter(pk=transaction.pk).update(created_at=past)
        transaction.refresh_from_db()

    def download(self, period="month", **extra):
        params = {"period": period, **extra}
        response = self.client.get(reverse("reports:pdf"), params)
        if response.streaming:
            body = b"".join(response.streaming_content)
        else:
            body = response.content
        return response, body

    def pdf_text(self, body):
        pages = extract_pdf_pages(body)
        return pages, re.sub(r"\s+", " ", "\n".join(pages))


class PDFDownloadTests(ReportPDFTestCase):
    def test_logged_in_user_can_download_valid_pdf(self):
        user = get_user_model().objects.create_user(username="cashier", password="secret")
        self.client.force_login(user)
        self.make_sale([(self.oil.pk, 4)])
        response, body = self.download("month")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        disposition = response["Content-Disposition"]
        self.assertIn("attachment", disposition)
        filename_match = re.search(r'filename="([^"]+)"', disposition)
        self.assertIsNotNone(filename_match)
        filename = filename_match.group(1)
        expected = f"MotoShop-Sales-Inventory-Report-{timezone.localdate():%Y-%m-%d}.pdf"
        self.assertEqual(filename, expected)
        self.assertTrue(body.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", body[-32:])
        self.assertGreater(len(body), 4000)
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_pdf_contains_report_information_and_active_filters(self):
        self.make_sale([(self.oil.pk, 4), (self.brake.pk, 1)])
        response, body = self.download("month")
        self.assertEqual(response.status_code, 200)

        pages, text = self.pdf_text(body)
        self.assertGreaterEqual(len(pages), 1)
        for expected in [
            "MotoShop",
            "MotoShop Motorcycle Supply",
            "Sales & Inventory Report",
            "Generated",
            "Report Summary",
            "Revenue Trend",
            "Sales by Category",
            "Top Selling Products",
            "Low Stock Report",
            "This month",
            "ACTIVE FILTERS",
            "Period: This month (no other filters)",
            "Engine Oil 10W-40 (1L)",
            "Brake Pad Set – Front",
            "Engine Oils",
            "Motorcycle Parts",
            "₱51.00",
            "Clutch Cable – Heavy Duty",
            "Low Stock",
            "Total revenue",
        ]:
            with self.subTest(text=expected):
                self.assertIn(expected, text)

        start, end, *_ = _bounds("month", timezone.localdate())
        self.assertIn(_date_range_label(start, end), text)
        self.assertIn(f"Page 1 of {len(pages)}", pages[0])

        boxes = pdf_page_boxes(body)
        self.assertEqual(len(boxes), len(pages))
        for width, height in boxes:
            self.assertAlmostEqual(width, 595.28, places=1)
            self.assertAlmostEqual(height, 841.89, places=1)

    def test_pdf_respects_selected_period_filter(self):
        self.make_sale([(self.oil.pk, 4)])
        old_sale = self.make_sale([(self.old_lever.pk, 1)])
        self.age_transaction(old_sale, 10)  # earlier this month, before this week

        _, month_body = self.download("month")
        _, week_body = self.download("week")
        months_pages, month_text = self.pdf_text(month_body)
        week_pages, week_text = self.pdf_text(week_body)

        self.assertIn("This month", month_text)
        self.assertIn("This week", week_text)
        self.assertIn("Engine Oil 10W-40 (1L)", month_text)
        self.assertIn("Old Brake Lever", month_text)
        self.assertIn("Engine Oil 10W-40 (1L)", week_text)
        self.assertNotIn("Old Brake Lever", week_text)
        self.assertIn("Weekly gross sales for this month", month_text)
        self.assertIn("Daily gross sales for this week", week_text)
        self.assertNotEqual(month_text, week_text)
        self.assertTrue(months_pages and week_pages)

    def test_invalid_parameters_are_handled_safely(self):
        self.make_sale([(self.oil.pk, 1)])
        for bad_period in ["decade", "../../etc/passwd", "<script>alert(1)</script>", "x" * 500]:
            with self.subTest(period=bad_period[:20]):
                response, body = self.download(
                    bad_period,
                    filename="../../evil.pdf",
                    report="../../etc/passwd",
                    period_range="ignored",
                )
                self.assertEqual(response.status_code, 200)
                disposition = response["Content-Disposition"]
                self.assertNotIn("..", disposition)
                self.assertNotIn("/", disposition.replace("attachment; ", ""))
                self.assertNotIn("\\", disposition)
                self.assertRegex(
                    disposition,
                    rf'MotoShop-Sales-Inventory-Report-{timezone.localdate():%Y-%m-%d}\.pdf"$',
                )
                _, text = self.pdf_text(body)
                self.assertIn("Period: This month (no other filters)", text)

        # Unknown filters are ignored; a valid period is still honoured.
        response, body = self.download("week", filename="../../other.pdf")
        self.assertEqual(response.status_code, 200)
        _, text = self.pdf_text(body)
        self.assertIn("Period: This week (no other filters)", text)

    def test_empty_report_generates_valid_pdf_with_empty_messages(self):
        Category.objects.update(is_active=False)
        Product.objects.update(stock_quantity=50, reorder_level=0)
        response, body = self.download("year")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(body.startswith(b"%PDF-"))
        pages, text = self.pdf_text(body)
        self.assertGreaterEqual(len(pages), 1)
        self.assertIn("No category sales data for the selected period.", text)
        self.assertIn("No products sold in this period.", text)
        self.assertIn("All active products are above their reorder level.", text)
        self.assertIn("Period: This year (no other filters)", text)

    def test_access_matches_existing_reports_page_and_unsafe_methods_are_rejected(self):
        """The local app has no login/role layer, so PDF uses the same access as Reports."""
        index = self.client.get(reverse("reports:index"))
        pdf_response, _ = self.download("month")
        self.assertEqual(index.status_code, 200)
        self.assertEqual(pdf_response.status_code, 200)

        user = get_user_model().objects.create_user(username="regular", password="secret")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("reports:index")).status_code, 200)
        self.assertEqual(self.download("month")[0].status_code, 200)

        self.assertEqual(self.client.post(reverse("reports:pdf")).status_code, 405)

    def test_generation_does_not_modify_business_records(self):
        self.make_sale([(self.oil.pk, 2), (self.brake.pk, 1)])

        def snapshot():
            return {
                "transactions": list(
                    Transaction.objects.order_by("pk").values_list(
                        "pk", "total", "status", "created_at"
                    )
                ),
                "items": list(
                    TransactionItem.objects.order_by("pk").values_list(
                        "pk", "quantity", "line_total", "unit_price"
                    )
                ),
                "products": list(
                    Product.objects.order_by("pk").values_list(
                        "pk", "stock_quantity", "reorder_level", "price", "name"
                    )
                ),
                "movements": list(
                    StockMovement.objects.order_by("pk").values_list(
                        "pk", "quantity", "stock_before", "stock_after"
                    )
                ),
            }

        before = snapshot()
        for _ in range(2):
            response, _ = self.download("month")
            self.assertEqual(response.status_code, 200)
        self.assertEqual(snapshot(), before)

    def test_repeated_requests_leave_no_pdf_files_or_weasyprint_temp_folders(self):
        self.make_sale([(self.oil.pk, 1)])
        temp_root = Path(tempfile.gettempdir())
        data_root = Path(settings.DATA_DIR)
        project_root = Path(settings.PROJECT_ROOT)

        def pdf_paths():
            return {
                str(path.resolve())
                for root in (data_root, project_root)
                for path in root.rglob("*.pdf")
            }

        def temp_folders():
            return {path for path in temp_root.glob("weasyprint-*") if path.is_dir()}

        before_pdfs = pdf_paths()
        before_temp = temp_folders()
        first_response, first_body = self.download("month")
        second_response, second_body = self.download("week")
        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertTrue(first_body.startswith(b"%PDF-"))
        self.assertTrue(second_body.startswith(b"%PDF-"))
        self.assertEqual(pdf_paths(), before_pdfs)
        self.assertEqual(temp_folders(), before_temp)

    def test_pdf_generation_works_without_network_access(self):
        self.make_sale([(self.oil.pk, 1)])

        def no_network(*args, **kwargs):
            raise AssertionError("PDF generation tried to use the network")

        with mock.patch.object(socket, "socket", side_effect=no_network), mock.patch.object(
            socket, "create_connection", side_effect=no_network
        ):
            response, body = self.download("month")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(body.startswith(b"%PDF-"))
        _, text = self.pdf_text(body)
        self.assertIn("Sales & Inventory Report", text)

        # The restricted fetcher rejects remote URLs and files outside the font folder.
        pdf_reports.configure_weasyprint_runtime()
        fetcher = pdf_reports._local_url_fetcher()
        for url in [
            "https://example.com/style.css",
            "http://127.0.0.1/static/css/output.css",
            "ftp://example.com/font.ttf",
            (Path(settings.BASE_DIR) / "manage.py").resolve().as_uri(),
        ]:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    fetcher.fetch(url)

    def test_rendered_report_html_uses_only_local_fonts_and_assets(self):
        captured = {}
        original_render = pdf_reports.render_to_string

        def spy(*args, **kwargs):
            html = original_render(*args, **kwargs)
            captured["html"] = html
            return html

        with mock.patch.object(pdf_reports, "render_to_string", side_effect=spy):
            response, _ = self.download("month")
        self.assertEqual(response.status_code, 200)
        html = captured["html"]
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("cdn", html.lower())
        self.assertIn("@font-face", html)
        self.assertIn("NotoSans-Regular.ttf", html)
        self.assertIn("NotoSans-Bold.ttf", html)
        self.assertIn("NotoSansMono-Regular.ttf", html)
        self.assertIn("file:///", html)
        # No pool of un-needed remote image links or connectivity messages.
        self.assertNotIn("No internet", html)
        self.assertNotIn("internet connection is required", html)

    def test_long_report_spans_pages_with_repeating_headers_and_page_numbers(self):
        for index in range(55):
            Category.objects.create(
                name=f"Extra Category {index:02d}",
                slug=f"extra-category-{index:02d}",
                description="Long report category row for pagination testing.",
            )
        response, body = self.download("month")
        self.assertEqual(response.status_code, 200)
        pages = extract_pdf_pages(body)
        self.assertGreaterEqual(len(pages), 2)
        last = len(pages)
        self.assertIn(f"Page 1 of {last}", pages[0])
        self.assertIn(f"Page {last} of {last}", pages[-1])
        header_pages = [page for page in pages if "CATEGORY" in page]
        self.assertGreaterEqual(len(header_pages), 2)
        full_text = re.sub(r"\s+", " ", "\n".join(pages))
        self.assertIn("Total for the period", full_text)
        self.assertIn("Extra Category 54", full_text)
        for width, height in pdf_page_boxes(body):
            self.assertAlmostEqual(width, 595.28, places=1)
            self.assertAlmostEqual(height, 841.89, places=1)

    def test_pdf_error_returns_clear_message(self):
        with mock.patch.object(
            pdf_reports, "render_pdf", side_effect=RuntimeError("engine failure")
        ):
            with self.assertLogs("apps.reports.views", level="ERROR"):
                response, body = self.download("month")
        self.assertEqual(response.status_code, 500)
        self.assertIn("text/plain", response["Content-Type"])
        message = body.decode("utf-8")
        self.assertIn("The PDF report could not be generated", message)
        self.assertNotIn("Traceback", message)

    def test_reports_page_has_download_pdf_button_and_loading_markup(self):
        response = self.client.get(reverse("reports:index"), {"period": "week"})
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn("Download PDF", html)
        self.assertInclude(href='/reports/export/pdf/?period=week', html=html)
        self.assertIn("data-pdf-spinner", html)
        self.assertIn("Preparing PDF", html)
        self.assertIn("motoshop-spin", html)
        self.assertIn("data-pdf-download", html)

    def assertInclude(self, href, html):
        self.assertIn(f'href="{href}"', html)

    def test_filename_is_sanitized(self):
        self.assertEqual(
            pdf_reports.build_filename(pdf_reports.REPORT_TYPE, date(2026, 12, 23)),
            "MotoShop-Sales-Inventory-Report-2026-12-23.pdf",
        )
        unsafe = pdf_reports.build_filename(
            "../../Evil Report:*?<>|\\/\n", date(2026, 12, 23)
        )
        self.assertTrue(unsafe.startswith("MotoShop-Evil-Report-"))
        self.assertTrue(unsafe.endswith("-2026-12-23.pdf"))
        self.assertNotIn("/", unsafe)
        self.assertNotIn("\\", unsafe)
        self.assertNotIn("..", unsafe)
        self.assertNotIn(":", unsafe)
        self.assertLessEqual(len(unsafe), pdf_reports.MAX_FILENAME_LENGTH)
        long_name = pdf_reports.build_filename("Type" * 100, date(2026, 12, 23))
        self.assertLessEqual(len(long_name), pdf_reports.MAX_FILENAME_LENGTH)
        self.assertTrue(long_name.endswith(".pdf"))
