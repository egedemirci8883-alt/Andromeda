"""PazarLab mağazası için KDV hesaplama modülü."""

from __future__ import annotations

import math
from typing import Mapping


def taxes(bases: Mapping[str, int], rates: Mapping[str, int]) -> dict[str, int]:
    """Her SKU için KDV tutarını hesaplar.

    Args:
        bases: SKU -> tamsayı matrah (kuruş).
        rates: SKU -> yüzde oranı (tamsayı).

    Returns:
        SKU -> KDV tutarı (kuruş) sözlüğü. Yalnızca bases anahtarları içerir.

    Raises:
        ValueError: Kullanılan oran eksik, negatif veya 100'den büyükse.
    """
    result: dict[str, int] = {}
    for sku, base in bases.items():
        if sku not in rates:
            raise ValueError('RATE')
        rate = rates[sku]
        if rate < 0 or rate > 100:
            raise ValueError('RATE')
        # (base * rate) / 100, yarım kuruş yukarı yuvarlama (tamsayı aritmetiği)
        result[sku] = (base * rate + 50) // 100
    return result
