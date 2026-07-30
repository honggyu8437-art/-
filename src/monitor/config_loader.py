"""Load config/sites.yaml + data/seed_data.yaml into a MonitoringData object."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .models import (
    Company,
    DiscountRule,
    EventRow,
    MonitoringData,
    ProductCategory,
    ProductEntry,
    UrlEntry,
    VarietyPlan,
)

_PRICE_RE = re.compile(r"[\d,]+")


def _to_price_value(raw: str | None) -> int | None:
    if not raw:
        return None
    match = _PRICE_RE.search(raw)
    if not match:
        return None
    digits = match.group(0).replace(",", "")
    return int(digits) if digits else None


def load_site_config(config_path: str | Path) -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_seed_data(seed_path: str | Path) -> dict:
    with open(seed_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def build_monitoring_data(site_config: dict, seed: dict) -> MonitoringData:
    data = MonitoringData()

    data.companies = [
        Company(id=c["id"], name=c["name"], is_own=c.get("is_own", False))
        for c in site_config.get("companies", [])
    ]

    data.categories = [
        ProductCategory(
            id=c["id"],
            label=c["label"],
            note_column_label=c.get("note_column_label", "수강 기간"),
        )
        for c in site_config.get("product_categories", [])
    ]

    # Product baseline comes from the seed file; URL/selector metadata comes
    # from the site config. Merge them keyed by (category, company).
    product_meta = {
        (p["category"], p["company"]): p for p in site_config.get("products", [])
    }
    for p in seed.get("products", []):
        key = (p["category"], p["company"])
        meta = product_meta.get(key, {})
        data.products.append(
            ProductEntry(
                category_id=p["category"],
                company_id=p["company"],
                price=p.get("price"),
                price_value=_to_price_value(p.get("price")),
                composition=p.get("composition"),
                benefit=p.get("benefit"),
                duration_or_note=p.get("duration_or_note"),
                source_url=p.get("source_url") or meta.get("url"),
                crawl_status="manual",
            )
        )

    data.events = [
        EventRow(
            icon=e.get("icon", ""),
            label=e.get("label", ""),
            own_method=e.get("own_method") or None,
            competitor_method=e.get("competitor_method") or None,
            note=e.get("note") or None,
        )
        for e in seed.get("events", [])
    ]

    data.urls = [
        UrlEntry(company_id=u["company"], label=u["label"], url=u["url"])
        for u in site_config.get("event_urls", [])
    ]

    variety = site_config.get("variety", {})
    data.variety_plans = [
        VarietyPlan(
            name=p["name"],
            base_price=p["base_price"],
            welcome_price=p.get("welcome_price"),
        )
        for p in variety.get("plans", [])
    ]
    data.discount_rules = [
        DiscountRule(label=r["label"], rate=r["rate"])
        for r in variety.get("discount_rules", [])
    ]

    return data
