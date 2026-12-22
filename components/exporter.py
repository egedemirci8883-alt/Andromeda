"""PazarLab mağaza sipariş CSV dışa aktarma modülü."""

from __future__ import annotations

import csv
import io
from typing import Any, Mapping


def export_csv(active: Mapping[str, Mapping[str, Any]]) -> str:
    """Aktif siparişleri noktalı virgülle ayrılmış CSV dizesine dönüştürür.

    Args:
        active: Sipariş kimliğini anahtar alan ve en az user, net, tax,
            shipping, total alanlarını içeren eşlemelerden oluşan eşleme.

    Returns:
        UTF-8 (BOM yok) CSV dizesi. Her satır LF ile biter.
    """
    buffer = io.StringIO()
    writer = csv.writer(
        buffer,
        delimiter=";",
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\n",
    )

    writer.writerow(["order_id", "user", "net", "tax", "shipping", "total"])

    for order_id in sorted(active.keys()):
        record = active[order_id]
        user = record["user"]
        net = record["net"]
        tax = record["tax"]
        shipping = record["shipping"]
        total = record["total"]

        order_id_value = str(order_id)
        user_value = str(user)

        if order_id_value.lstrip()[:1] in {"=", "+", "-", "@"}:
            order_id_value = "'" + order_id_value
        if user_value.lstrip()[:1] in {"=", "+", "-", "@"}:
            user_value = "'" + user_value

        writer.writerow(
            [
                order_id_value,
                user_value,
                net,
                tax,
                shipping,
                total,
            ]
        )

    return buffer.getvalue()
