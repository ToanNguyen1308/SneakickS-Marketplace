"""
Loc rang buoc (knowledge-based, IT4613 L05): chi goi y doi "mua duoc ngay" —
con Ask dang mo dung size cua user va gia thap nhat o size do khong vuot ngan sach.

Neu loc xong con qua it, noi dan rang buoc (repair) theo thu tu:
  1. dung size, trong ngan sach
  2. dung size, vuot ngan sach toi da 20%
  3. dung size, bo dieu kien ngan sach
  4. bo ca dieu kien size (giu thu tu cua mo hinh)
"""
from dataclasses import dataclass

import pandas as pd

from .models import Rec

STAGES = (
    ("in_budget", 1.0, True),
    ("slightly_over", 1.2, True),
    ("over_budget", None, True),
    ("any", None, False),
)


@dataclass
class UserConstraints:
    shoe_size: str | None = None
    apparel_size: str | None = None
    budget: float | None = None

    @property
    def active(self) -> bool:
        return bool(self.shoe_size or self.apparel_size or self.budget)


def user_constraints(preferences: dict, usual_sizes: dict, user: str) -> UserConstraints:
    """Uu tien so thich da khai; chua khai size thi lay size user hay dat Bid / mua nhat."""
    p = preferences.get(user, {})
    usual = usual_sizes.get(user, {})
    return UserConstraints(
        shoe_size=p.get("shoe_size") or usual.get("shoe"),
        apparel_size=p.get("apparel_size") or usual.get("apparel"),
        budget=p.get("budget"),
    )


class Market:
    """Gia ban thap nhat dang mo theo (san pham, size) va loai size cua tung san pham."""

    def __init__(self, market: pd.DataFrame, products: pd.DataFrame):
        self.lowest = {(int(r.item), str(r.size)): float(r.lowest_ask) for r in market.itertuples()}
        self.any_size = market.groupby("item")["lowest_ask"].min().to_dict()
        self.size_type = dict(zip(products["id"].astype(int), products["size_type"]))

    def price_for(self, item: int, cons: UserConstraints):
        """(size can xet, gia thap nhat o size do) — size None nghia la 'bat ky size nao'."""
        kind = self.size_type.get(item)
        size = cons.shoe_size if kind == "shoe" else cons.apparel_size if kind == "apparel" else "OS"
        if size is None:
            return None, self.any_size.get(item)
        return size, self.lowest.get((item, str(size)))


def _reason(stage: str, size, price, original: str) -> str:
    sized = bool(size) and size != "OS"
    where = f"size {size} from ${price:,.0f}" if sized else f"from ${price:,.0f}"
    if stage == "in_budget":
        return f"{'In your ' if sized else 'In stock '}{where} · {original}"
    if stage == "slightly_over":
        return f"Slightly over budget · {where}"
    return f"Over budget · {where}"


def apply_constraints(recs: list[Rec], k: int, cons: UserConstraints, market: Market) -> list[Rec]:
    """recs: danh sach ung vien da xep hang (nen dai hon k nhieu de con du sau khi loc)."""
    if not cons.active:
        return recs[:k]
    chosen: list[Rec] = []
    used: set[int] = set()
    for stage, budget_factor, need_ask in STAGES:
        limit = cons.budget * budget_factor if (cons.budget and budget_factor) else None
        for r in recs:
            if len(chosen) >= k:
                return chosen
            if r.item in used:
                continue
            size, price = market.price_for(r.item, cons)
            if need_ask:
                if price is None:
                    continue
                if limit is not None and price > limit:
                    continue
                if stage == "slightly_over" and cons.budget and price <= cons.budget:
                    continue
                reason = _reason(stage if cons.budget else "in_budget", size, price, r.reason)
            else:
                reason = r.reason
            chosen.append(Rec(r.item, r.score, reason))
            used.add(r.item)
    return chosen
