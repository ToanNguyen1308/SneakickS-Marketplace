"""
Do tac dung cua bo loc "mua duoc ngay" (con Ask dung size user) tren user ao nhom B.

  python -m eval.constraint_eval

  * Truoc loc: 10 goi y dau cua hybrid.
  * Sau loc  : lay 80 ung vien cua hybrid roi apply_constraints (noi dan neu thieu).
  Size cua user ao suy ra tu size hay dat Bid / mua nhat (user ao khong khai so thich).
  Gia ban dang mo lay theo trang thai hien tai cua san (khong tai hien duoc qua khu).
"""
import numpy as np
import pandas as pd

from app.config import HYBRID_BETAS
from app.constraints import Market, apply_constraints, user_constraints
from app.data import load_snapshot
from app.models import ALSModel, ContentModel, HybridModel, TrendingModel
from eval.datasets import load_sneakicks
from eval.offline_eval import evaluation_sets, temporal_split, user_metrics

K = 10
POOL = 80


def main():
    inter, products = load_sneakicks()
    snap = load_snapshot()
    train, test, cutoff = temporal_split(inter, 14)
    sets = evaluation_sets(train, test)
    users, relevant, _ = sets["B"]
    items = products["id"].to_numpy()
    hybrid = HybridModel({
        "als": ALSModel().fit(train, products),
        "content": ContentModel().fit(train, products, cutoff),
        "trending": TrendingModel(7, 30).fit(train, items, cutoff),
    }, HYBRID_BETAS)
    market = Market(snap.market, snap.products)

    rows = []
    for u in users:
        cons = user_constraints({}, snap.usual_sizes, u)
        if not cons.active:
            continue
        pool = hybrid.recommend(u, k=POOL, exclude=sets["seen"].get(u, set()))
        has_ask = np.array([market.price_for(r.item, cons)[1] is not None for r in pool])
        variants = {"Không lọc": pool[:K], "Lọc cứng (bỏ đôi hết size)": apply_constraints(pool, K, cons, market)}
        # Loc mem: giu thu tu cua mo hinh nhung cong diem cho doi con size (lambda tren thang 0..1 theo hang).
        rank_score = 1 - np.arange(len(pool)) / len(pool)
        for lam in (0.1, 0.2, 0.3):
            order = np.argsort(-(rank_score + lam * has_ask), kind="stable")[:K]
            variants[f"Lọc mềm (ưu tiên {lam:g})"] = [pool[i] for i in order]
        for name, recs in variants.items():
            m = user_metrics([r.item for r in recs], relevant[u], K)
            rows.append({"variant": name, "ndcg": m["ndcg"], "hit": m["hit"],
                         "buyable": np.mean([market.price_for(r.item, cons)[1] is not None for r in recs])})
    df = pd.DataFrame(rows)
    n_users = len(df) // df["variant"].nunique()
    print(f"User nhóm B có size suy ra được: {n_users}/{len(users)}\n")
    print("| Cách | Gợi ý còn Ask đúng size | HitRate@10 | NDCG@10 |")
    print("| :--- | ---: | ---: | ---: |")
    for name, g in df.groupby("variant", sort=False):
        print(f"| {name} | {g.buyable.mean():.1%} | {g.hit.mean():.1%} | {g.ndcg.mean():.4f} |")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
