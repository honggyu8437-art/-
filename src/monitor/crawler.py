"""Playwright-based crawler for competitor product pages.

Design notes
------------
* Price is always fetched live (the user's explicit requirement) — it's the
  field most likely to change without notice (특가/얼리버드 등).
* 구성(composition)/혜택(benefit) text is, per the user, usually placed at the
  very bottom of the product detail page. Long Korean landing pages of this
  kind are almost always lazy-loaded, so we scroll in steps rather than
  jumping straight to the bottom — jumping can leave images/sections
  unrendered and the selector will find nothing.
* Price is frequently shown as a 3-tier card rather than one number: 정가
  (list price, struck through) -> a percentage-off price -> 특별할인가
  (the actual final price). We don't rely on guessing that card's CSS
  classes — those are unknown without live DOM access — and instead scope
  a `price_container` selector around the card and pull the numbers out by
  the Korean keywords next to them ("정가", "특별할인가"), which are stable
  UI copy even if the markup changes. The 특별할인가/최종가 is what gets
  recorded as the product's price; 정가 is kept alongside for reference.
* Some plan tiers (e.g. 기본연장반 vs 평생연장반) live on the *same* URL
  behind a tab/CTA rather than a separate page. `tab_selector` (e.g.
  `"text=평생연장반"`) is clicked before anything is read, so the price
  card and detail list reflect the selected tab.
* Every page also gets a full-page screenshot saved next to the run output.
  Composition/discount info on these sites is very often baked into an
  image banner rather than real text (see README, "자동화가 어려운 영역").
  A CSS selector cannot read text out of an image, so the screenshot is the
  fallback a human uses to verify or manually transcribe that case.
* A selector miss does not raise — it's recorded as crawl_status =
  "manual_review" so the workbook still gets a full run, and the row is
  flagged for a human to check the screenshot instead of silently emitting
  stale or blank data.
"""
from __future__ import annotations

import datetime as _dt
import logging
import re
from pathlib import Path

from .models import MonitoringData, ProductEntry

logger = logging.getLogger(__name__)

_PRICE_RE = re.compile(r"[\d,]+")
_LIST_PRICE_RE = re.compile(r"정가\s*[:\s]*([\d,]{4,})\s*원")
_FINAL_PRICE_RE = re.compile(r"(?:특별할인가|최종가|실판매가)\s*[:\s]*([\d,]{4,})\s*원")
_ANY_WON_RE = re.compile(r"([\d,]{4,})\s*원")


def _to_int(raw: str) -> int | None:
    digits = raw.replace(",", "")
    return int(digits) if digits.isdigit() else None


def _to_price_value(raw: str | None) -> int | None:
    if not raw:
        return None
    match = _PRICE_RE.search(raw)
    if not match:
        return None
    return _to_int(match.group(0))


def _extract_price_tiers(text: str) -> dict:
    """Pull 정가(list price)/특별할인가(final price) out of a price-card's text.

    The card usually reads like:
        정가 938,000원
        30%  649,000원
        특별할인가  579,000원
    We match by the Korean keyword next to each number rather than by
    position, since badge/percentage lines in between are noise we don't
    want to mistake for the final price. If no "특별할인가"-style keyword is
    found, the *lowest* "...원" amount in the block is used as the final
    price — on these cards the lowest number showing is always the bottom
    (actual) price, higher ones being 정가/중간 할인가.
    """
    list_price = None
    final_price = None

    m = _LIST_PRICE_RE.search(text)
    if m:
        list_price = _to_int(m.group(1))

    m = _FINAL_PRICE_RE.search(text)
    if m:
        final_price = _to_int(m.group(1))

    if final_price is None:
        amounts = [_to_int(n) for n in _ANY_WON_RE.findall(text)]
        amounts = [a for a in amounts if a]
        if amounts:
            final_price = min(amounts)
            if list_price is None and len(amounts) > 1:
                list_price = max(amounts)

    return {"list_price": list_price, "final_price": final_price}


def _safe_inner_text(page, selector: str) -> str | None:
    if not selector:
        return None
    try:
        locator = page.locator(selector).first
        if locator.count() == 0:
            return None
        text = locator.inner_text(timeout=5000)
        return text.strip() or None
    except Exception as exc:  # noqa: BLE001 - crawler must not die on one bad page
        logger.warning("selector %r failed: %s", selector, exc)
        return None


def _click_tab(page, selector: str, timeout_ms: int) -> bool:
    """Click a plan tab/CTA (e.g. text=평생연장반) before reading the page."""
    if not selector:
        return False
    try:
        locator = page.locator(selector).first
        if locator.count() == 0:
            logger.warning("tab_selector %r not found on page", selector)
            return False
        locator.click(timeout=timeout_ms)
        page.wait_for_timeout(600)  # let the tab's content swap render
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("tab_selector %r click failed: %s", selector, exc)
        return False


def _scroll_to_bottom(page, steps: int, pause_ms: int) -> None:
    """Scroll down in increments to trigger lazy-loaded bottom sections."""
    for i in range(1, steps + 1):
        page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {i} / {steps})")
        page.wait_for_timeout(pause_ms)


def crawl_product(page, product_cfg: dict, crawler_cfg: dict, screenshot_dir: Path) -> dict:
    """Crawl a single product URL/tab and return a dict of scraped fields."""
    url = product_cfg.get("url")
    selectors = product_cfg.get("selectors") or {}
    result = {
        "price": None,
        "price_value": None,
        "list_price": None,
        "list_price_value": None,
        "composition": None,
        "benefit": None,
        "crawl_status": "failed",
        "screenshot_path": None,
        "crawled_at": _dt.datetime.now().isoformat(timespec="seconds"),
    }

    if not url:
        result["crawl_status"] = "manual"
        return result

    timeout_ms = crawler_cfg.get("timeout_ms", 30000)
    try:
        page.goto(url, wait_until="networkidle", timeout=timeout_ms)
    except Exception as exc:  # noqa: BLE001
        logger.warning("goto failed for %s: %s", url, exc)
        result["crawl_status"] = "failed"
        return result

    wait_for = selectors.get("wait_for")
    if wait_for:
        try:
            page.wait_for_selector(wait_for, timeout=timeout_ms)
        except Exception as exc:  # noqa: BLE001
            logger.warning("wait_for %r timed out on %s: %s", wait_for, url, exc)

    # Plan tabs (기본연장반/평생연장반 등) swap content on the same URL.
    _click_tab(page, selectors.get("tab_selector", ""), timeout_ms)

    if selectors.get("scroll_to_bottom"):
        _scroll_to_bottom(
            page,
            steps=crawler_cfg.get("scroll_steps", 12),
            pause_ms=crawler_cfg.get("scroll_pause_ms", 400),
        )

    # --- price: prefer the 정가/특별할인가 multi-tier card parser ----------
    price_container_sel = selectors.get("price_container")
    if price_container_sel:
        container_text = _safe_inner_text(page, price_container_sel) or ""
        tiers = _extract_price_tiers(container_text)
        if tiers["final_price"] is not None:
            result["price_value"] = tiers["final_price"]
            result["price"] = f"{tiers['final_price']:,}원"
        if tiers["list_price"] is not None:
            result["list_price_value"] = tiers["list_price"]
            result["list_price"] = f"{tiers['list_price']:,}원"
    else:
        # legacy: a single selector that already points at the final price
        price_text = _safe_inner_text(page, selectors.get("price", ""))
        result["price"] = price_text
        result["price_value"] = _to_price_value(price_text)

    composition_text = _safe_inner_text(page, selectors.get("composition", ""))
    benefit_text = _safe_inner_text(page, selectors.get("benefit", ""))
    result["composition"] = composition_text
    result["benefit"] = benefit_text

    got_price = result["price_value"] is not None
    got_detail = composition_text is not None or benefit_text is not None
    result["crawl_status"] = "ok" if (got_price and got_detail) else "manual_review"

    try:
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        company = product_cfg.get("company", "unknown")
        category = product_cfg.get("category", "unknown")
        shot_path = screenshot_dir / f"{category}_{company}.png"
        page.screenshot(path=str(shot_path), full_page=True)
        result["screenshot_path"] = str(shot_path)
    except Exception as exc:  # noqa: BLE001
        logger.warning("screenshot failed for %s: %s", url, exc)

    return result


def crawl_all(data: MonitoringData, site_config: dict, output_dir: Path) -> MonitoringData:
    """Crawl every product with a URL and merge fresh values into `data`.

    Requires Playwright + a Chromium browser to be installed
    (`playwright install chromium`). Import is deferred so the rest of the
    package works even when Playwright isn't installed (e.g. runs that only
    rebuild the workbook from seed data, without --crawl).
    """
    from playwright.sync_api import sync_playwright  # deferred import

    crawler_cfg = site_config.get("crawler", {})
    screenshot_dir = output_dir / crawler_cfg.get("screenshot_dir", "screenshots")
    products_cfg = {
        (p["category"], p["company"]): p for p in site_config.get("products", [])
    }

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=crawler_cfg.get("headless", True))
        context = browser.new_context(user_agent=crawler_cfg.get("user_agent"))
        page = context.new_page()

        for entry in data.products:
            key = (entry.category_id, entry.company_id)
            product_cfg = products_cfg.get(key)
            if not product_cfg or not product_cfg.get("url"):
                continue  # no crawl config for this cell -> keep seed/manual value

            logger.info("crawling %s / %s", entry.category_id, entry.company_id)
            scraped = crawl_product(page, product_cfg, crawler_cfg, screenshot_dir)

            if scraped["price"] is not None:
                entry.price = scraped["price"]
                entry.price_value = scraped["price_value"]
            if scraped["list_price"] is not None:
                entry.list_price = scraped["list_price"]
                entry.list_price_value = scraped["list_price_value"]
            if scraped["composition"] is not None:
                entry.composition = scraped["composition"]
            if scraped["benefit"] is not None:
                entry.benefit = scraped["benefit"]
            entry.crawl_status = scraped["crawl_status"]
            entry.screenshot_path = scraped["screenshot_path"]
            entry.crawled_at = scraped["crawled_at"]
            entry.source_url = product_cfg.get("url", entry.source_url)

        browser.close()

    return data
