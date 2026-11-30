"""
Chon tham so cho Item-CF, ALS, BPR tren tap KIEM DINH (khong cham vao 14 ngay test).

  python -m eval.tune

  train (truoc moc test)  =  [ fit ............ | validation 7 ngay cuoi ]
  Tieu chi chon: NDCG@10 nhom B (goi y san pham moi) — dung cho khoi "Recommended For You".
"""
import itertools
import json
import time
from datetime import datetime

import numpy as np

from app.models import ALSModel, BPRModel, ItemCFModel
from eval.datasets import load_sneakicks
from eval.offline_eval import REPORT_DIR, evaluate_groups, evaluation_sets, temporal_split

GRIDS = {
    "itemcf": (ItemCFModel, {"neighbors": [20, 50, 100]}),
    "als": (ALSModel, {"factors": [8, 16, 32, 64], "regularization": [0.01, 0.1, 1.0, 5.0, 20.0],
                       "alpha": [0.5, 1.0, 5.0, 20.0], "iterations": [15]}),
    "bpr": (BPRModel, {"factors": [16, 32, 64, 128], "learning_rate": [0.005, 0.01, 0.05],
                       "regularization": [0.001, 0.01, 0.1], "iterations": [100]}),
}


def main():
    inter, products = load_sneakicks()
    train, _test, _cutoff = temporal_split(inter, 14)
    fit_part, val_part, _ = temporal_split(train, 7)
    sets = evaluation_sets(fit_part, val_part)
    n_items = len(products)
    print(f"Fit {len(fit_part):,} | validation {len(val_part):,} | "
          f"user A {len(sets['A'][0])}, B {len(sets['B'][0])}\n")

    summary = {}
    for name, (cls, grid) in GRIDS.items():
        rows = []
        t = time.perf_counter()
        for values in itertools.product(*grid.values()):
            params = dict(zip(grid.keys(), values))
            m = evaluate_groups(cls(**params).fit(fit_part, products), sets, 10, n_items, ("A", "B"))
            rows.append({"params": params, "ndcg_A": m["A"]["ndcg"], "ndcg_B": m["B"]["ndcg"]})
        rows.sort(key=lambda r: r["ndcg_B"], reverse=True)
        summary[name] = rows
        best = rows[0]
        print(f"{name}: {len(rows)} cấu hình, {time.perf_counter() - t:.1f}s")
        for r in rows[:3]:
            print(f"   NDCG@10 B {r['ndcg_B']:.4f}  A {r['ndcg_A']:.4f}  {r['params']}")
        print(f"   tệ nhất: B {rows[-1]['ndcg_B']:.4f}  {rows[-1]['params']}  -> chọn {best['params']}\n")

    REPORT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    (REPORT_DIR / f"tuning_{stamp}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
