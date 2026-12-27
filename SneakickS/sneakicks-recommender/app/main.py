"""
SneakickS Recommender — microservice FastAPI (GR2 lan 3, lan 4).

Chay:  .venv\\Scripts\\python -m uvicorn app.main:app --port 8000
Backend Node goi sang qua HTTP; neu dich vu tat, Node tu dung truy van SQL du phong.
"""
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query

from .config import FOR_YOU_MODEL, MIN_HISTORY
from .constraints import apply_constraints
from .models import Rec
from .service import ModelStore

store = ModelStore()

Strategy = Literal[
    "best", "content", "recent", "trending", "popular", "itemcf", "als", "bpr", "hybrid", "preference",
]
CANDIDATE_POOL = 80  # lay nhieu ung vien de con du sau khi loc size / ngan sach


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.reload()
    yield


app = FastAPI(title="SneakickS Recommender", version="0.2.0", lifespan=lifespan)


def _payload(model: str, recs: list[Rec], **extra) -> dict:
    return {
        "model": model,
        "version": store.snapshot.loaded_at.isoformat(timespec="seconds"),
        **extra,
        "items": [{"product_id": r.item, "score": round(r.score, 4), "reason": r.reason} for r in recs],
    }


def _exclude(raw: str | None) -> set[int]:
    return {int(x) for x in (raw or "").split(",") if x.strip().isdigit()}


@app.get("/")
def root():
    return {
        "message": "SneakickS Recommender is running",
        "docs": "/docs",
        "for_you_model": FOR_YOU_MODEL,
        "endpoints": [
            "GET  /health",
            "GET  /recommend/trending?k=12",
            "GET  /recommend/popular?k=12",
            "GET  /recommend/similar/{product_id}?k=8",
            "GET  /recommend/also-viewed/{product_id}?k=8",
            "GET  /recommend/user?user_id=&session_id=&strategy=best|content|recent|trending|popular|itemcf|als|bpr",
            "POST /admin/reload",
        ],
    }


@app.get("/health")
def health():
    return {"status": "ok", "for_you_model": FOR_YOU_MODEL, **store.ensure_fresh().stats()}


@app.post("/admin/reload")
def reload():
    store.reload()
    return {"status": "reloaded", **store.stats()}


@app.get("/recommend/trending")
def trending(k: int = Query(12, ge=1, le=100), exclude: str | None = None):
    s = store.ensure_fresh()
    return _payload("trending", s.trending.recommend(k=k, exclude=_exclude(exclude)))


@app.get("/recommend/popular")
def popular(k: int = Query(12, ge=1, le=100), exclude: str | None = None):
    s = store.ensure_fresh()
    return _payload("popular", s.popular.recommend(k=k, exclude=_exclude(exclude)))


@app.get("/recommend/similar/{product_id}")
def similar(product_id: int, k: int = Query(8, ge=1, le=50), exclude: str | None = None):
    s = store.ensure_fresh()
    if product_id not in s.content.index:
        raise HTTPException(status_code=404, detail="Unknown product")
    return _payload("content", s.content.similar(product_id, k=k, exclude=_exclude(exclude)))


@app.get("/recommend/also-viewed/{product_id}")
def also_viewed(product_id: int, k: int = Query(8, ge=1, le=50), exclude: str | None = None):
    """'Customers also viewed' — Item-based CF: san pham hay duoc cung nhung nguoi xem."""
    s = store.ensure_fresh()
    if product_id not in s.itemcf.index:
        raise HTTPException(status_code=404, detail="Unknown product")
    return _payload("itemcf", s.itemcf.similar(product_id, k=k, exclude=_exclude(exclude)))


@app.get("/recommend/user")
def for_user(
    user_id: int | None = None,
    session_id: str | None = None,
    k: int = Query(12, ge=1, le=100),
    strategy: Strategy = "best",
    exclude_seen: bool = False,
    exclude: str | None = None,
    brands: str | None = None,
    shoe_size: str | None = None,
    apparel_size: str | None = None,
    budget: float | None = None,
):
    """
    strategy=best — khoi "Recommended For You" (switching theo luong lich su, IT4613 L06):
      * it hon REC_MIN_HISTORY tuong tac va da khai so thich -> PreferenceModel
      * chua co tuong tac nao va chua khai so thich          -> Trending
      * con lai                                               -> REC_FOR_YOU_MODEL (hybrid)
    Sau do loc "mua duoc ngay": con Ask dung size, trong ngan sach (noi dan neu thieu).
    exclude_seen=true: bo cac san pham user da tuong tac (khoi Recently Viewed lo phan do).
    """
    if user_id is None and not session_id:
        raise HTTPException(status_code=400, detail="user_id or session_id is required")
    s = store.ensure_fresh()
    key = f"u{user_id}" if user_id is not None else f"s{session_id}"
    ex = _exclude(exclude) | s.owned.get(key, set())
    if exclude_seen:
        ex |= s.seen.get(key, set())
    if any(v is not None for v in (brands, shoe_size, apparel_size, budget)):
        # Node gui kem so thich moi nhat tu DB -> khong phai doi lan nap lai 5 phut.
        s.snapshot.preferences[key] = {
            "brands": [b for b in (brands or "").split(",") if b],
            "shoe_size": shoe_size, "apparel_size": apparel_size, "budget": budget,
        }

    if strategy == "best":
        history = s.history_size.get(key, 0)
        has_prefs = s.preference.score_vector(key) is not None
        if history < MIN_HISTORY and has_prefs:
            name, extra = "preference", {"fallback_from": "cold_start"}
        elif history == 0:
            name, extra = "trending", {"fallback_from": "cold_start"}
        else:
            name, extra = FOR_YOU_MODEL, {}
        pool = s.model(name).recommend(key, k=CANDIDATE_POOL, exclude=ex)
        if len(pool) < CANDIDATE_POOL and name != "trending":
            pool += s.trending.recommend(k=CANDIDATE_POOL - len(pool), exclude=ex | {r.item for r in pool})
        cons = s.constraints_for(key)
        recs = apply_constraints(pool, k, cons, s.market)
        return _payload(name, recs, **extra, constraints=cons.__dict__ if cons.active else None)

    name = strategy
    recs = s.model(name).recommend(key, k=k, exclude=ex)
    if len(recs) < k and name not in ("trending", "popular"):
        have = ex | {r.item for r in recs}
        top_up = s.trending.recommend(k=k - len(recs), exclude=have)
        if not recs:
            return _payload("trending", top_up, fallback_from=name)
        recs += top_up
    return _payload(name, recs)
