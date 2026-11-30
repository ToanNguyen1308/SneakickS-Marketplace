"""
Chay thu nhanh cac mo hinh tren toan bo du lieu: thoi gian fit va vai goi y mau.

  python -m eval.smoke_models
"""
import time

from app.models import ALSModel, BPRModel, ItemCFModel
from eval.datasets import load_sneakicks


def main():
    inter, products = load_sneakicks()
    names = dict(zip(products["id"], products["name"]))
    user = "u7"  # user ao dau tien: persona Jordan
    for model in (ItemCFModel(), ALSModel(), BPRModel()):
        t = time.perf_counter()
        model.fit(inter, products)
        took = time.perf_counter() - t
        recs = model.recommend(user, k=3)
        print(f"\n{model.name}: fit {took:.2f}s")
        for r in recs:
            print(f"  {names[r.item]}  ({r.score:.3f})  — {r.reason}")
    also = ItemCFModel().fit(inter, products).similar(12, k=5)
    print(f"\nCustomers also viewed '{names[12]}':")
    for r in also:
        print(f"  {names[r.item]}  ({r.score:.3f})")


if __name__ == "__main__":
    main()
