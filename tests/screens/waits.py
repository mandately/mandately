"""Work > Starting's and Pull requests' list in groups by what each row waits on (ui/src/kit/waits.tsx, kit/groups.tsx,
STK-5188): the address's `?waits=` opens its group and folds the others, and a row's chevron opens its reason, its rule
and its links. What both screens' tests do with it."""
from __future__ import annotations

OPEN_ROWS = "() => document.querySelectorAll('[data-main] .groups .orow-chev[aria-expanded=false]').forEach((b) => b.click())"


def open_rows(p) -> None:
    """Every row of the list opened by its chevron: its reason, the rule that decides it and its links drawn under it."""
    p.evaluate(OPEN_ROWS)
    p.wait_for_function("() => !document.querySelector('[data-main] .groups .orow-chev[aria-expanded=false]')")


def open_row(row) -> None:
    """One row opened by its chevron (a locator of the row)."""
    chev = row.locator(".orow-chev").first
    if chev.get_attribute("aria-expanded") != "true":
        chev.click()
    row.locator(".orow-b").first.wait_for()


def at_waits(p, key: str | None) -> None:
    """The screen at `?waits=<key>` (None: no filter), moved to as the app's own links move (stack_page `_Frames._move`):
    the address pushed and the router following it, with no load."""
    p.evaluate("(q) => { history.pushState(history.state, '', location.pathname + q + location.hash); "
               "dispatchEvent(new PopStateEvent('popstate', { state: history.state })); }",
               f"?waits={key}" if key else "")
    if key and p.locator(f"[data-main] [data-group={key}]").count():
        p.locator(f"[data-main] [data-group={key}] > h2 > [aria-expanded=true]").wait_for()


def opened(p) -> list[str]:
    """The groups drawn open, by their key, in the list's order."""
    return p.locator("[data-main] [data-group]").evaluate_all(
        "els => els.filter((e) => e.querySelector(':scope > h2 > button').getAttribute('aria-expanded') === 'true')"
        ".map((e) => e.dataset.group)")


def drawn(p) -> list[str]:
    """Every group drawn, by its key, folded or not, in the list's order."""
    return p.locator("[data-main] [data-group]").evaluate_all("els => els.map((e) => e.dataset.group)")


def count_of(p, key: str) -> int:
    """The count a group's heading says, folded or not."""
    return int(p.locator(f"[data-main] [data-group={key}] [data-group-count]").get_attribute("data-group-count"))
