"""Shared pagination helper that builds the context shape used by the template."""

from django.core.paginator import Paginator

PAGE_SIZE_CHOICES = (10, 25, 50)


def page_numbers(current: int, total: int):
    if total <= 7:
        return list(range(1, total + 1))
    numbers = [1]
    if current > 4:
        numbers.append("ellipsis")
    for page in range(max(2, current - 1), min(total, current + 1) + 1):
        numbers.append(page)
    if current < total - 3:
        numbers.append("ellipsis")
    if total not in numbers:
        numbers.append(total)
    return numbers


def _page_url(query_string: str, number: int) -> str:
    if query_string:
        return f"?{query_string}&page={number}"
    return f"?page={number}"


def paginate(queryset, page_number, page_size: int):
    """Return a Django page object using a safe page size."""
    if page_size not in PAGE_SIZE_CHOICES:
        page_size = 10
    return Paginator(queryset, page_size).get_page(page_number)


def build_pagination(page_obj, query_params, noun: str) -> dict:
    """Build pagination context. ``query_params`` is the GET QueryDict without page."""
    paginator = page_obj.paginator
    params = query_params.copy()
    params.pop("page", None)
    query_string = params.urlencode()

    start = page_obj.start_index() if paginator.count else 0
    end = page_obj.end_index() if paginator.count else 0
    return {
        "summary": f"Showing {start}–{end} of {paginator.count} {noun}",
        "current": page_obj.number,
        "pages": page_numbers(page_obj.number, paginator.num_pages),
        "previous_url": _page_url(query_string, page_obj.previous_page_number())
        if page_obj.has_previous()
        else "",
        "next_url": _page_url(query_string, page_obj.next_page_number())
        if page_obj.has_next()
        else "",
        "page_query": query_string,
    }
