"""Data models for the competitor-monitoring workbook.

These mirror the four sheets of the source template 1:1:
  DB수집계획          -> EventRow
  주요 상품과 페이지    -> ProductCategory + ProductEntry
  URL                -> UrlEntry
  버라이어티          -> VarietyPlan + DiscountRule
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Company:
    id: str
    name: str
    is_own: bool = False


@dataclass
class EventRow:
    """One row of the DB수집계획 sheet: a marketing/DB-collection tactic."""
    icon: str = ""
    label: str = ""
    own_method: Optional[str] = None
    competitor_method: Optional[str] = None
    note: Optional[str] = None


@dataclass
class ProductCategory:
    id: str
    label: str
    # Label for the 4th column of the category block. The source file uses
    # "수강 기간" for most categories but "특이사항" for the last one.
    note_column_label: str = "수강 기간"


@dataclass
class ProductEntry:
    """One company's row within a product category block."""
    category_id: str
    company_id: str
    price: Optional[str] = None          # final selling price text, e.g. "579,000원"
    price_value: Optional[int] = None    # normalized integer, e.g. 579000
    list_price: Optional[str] = None     # 정가 (struck-through list price), for reference
    list_price_value: Optional[int] = None
    composition: Optional[str] = None    # 구성
    benefit: Optional[str] = None        # 혜택
    duration_or_note: Optional[str] = None  # 수강 기간 / 특이사항
    source_url: Optional[str] = None
    crawled_at: Optional[str] = None
    crawl_status: str = "manual"         # ok | manual_review | failed | manual
    screenshot_path: Optional[str] = None


@dataclass
class UrlEntry:
    company_id: str
    label: str
    url: str


@dataclass
class DiscountRule:
    label: str
    rate: float  # multiplier, e.g. 0.9 for a 10% discount


@dataclass
class VarietyPlan:
    name: str
    base_price: int
    welcome_price: Optional[int] = None


@dataclass
class MonitoringData:
    companies: list = field(default_factory=list)          # list[Company]
    events: list = field(default_factory=list)              # list[EventRow]
    categories: list = field(default_factory=list)          # list[ProductCategory]
    products: list = field(default_factory=list)            # list[ProductEntry]
    urls: list = field(default_factory=list)                # list[UrlEntry]
    variety_plans: list = field(default_factory=list)       # list[VarietyPlan]
    discount_rules: list = field(default_factory=list)      # list[DiscountRule]

    def company(self, company_id: str) -> Optional[Company]:
        return next((c for c in self.companies if c.id == company_id), None)

    def products_for(self, category_id: str) -> list:
        return [p for p in self.products if p.category_id == category_id]
