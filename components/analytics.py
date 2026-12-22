from __future__ import annotations

from typing import Any


def rank(active: dict[str, dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    if limit <= 0:
        return []

    units: dict[str, int] = {}
    net: dict[str, int] = {}

    for order in active.values():
        items = order.get("items", {})
        bases = order.get("bases", {})

        for sku, qty in items.items():
            units[sku] = units.get(sku, 0) + int(qty)

        for sku, value in bases.items():
            net[sku] = net.get(sku, 0) + int(value)

    ranked = [
        {"sku": sku, "units": units.get(sku, 0), "net": net.get(sku, 0)}
        for sku in set(units) | set(net)
    ]

    ranked.sort(key=lambda row: (-row["net"], -row["units"], row["sku"]))

    return ranked[:limit]


if __name__ == "__main__":
    example_active = {
        "order-1": {
            "items": {"SKU-A": 2, "SKU-B": 1},
            "bases": {"SKU-A": 2000, "SKU-B": 1500},
        },
        "order-2": {
            "items": {"SKU-A": 1, "SKU-C": 3},
            "bases": {"SKU-A": 1000, "SKU-C": 3000},
        },
    }
    print(rank(example_active, 2))
