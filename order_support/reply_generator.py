"""Suggested reply generator for Daily Brew support tickets."""

from __future__ import annotations

from typing import Any


def generate_suggested_reply(
    order: dict[str, Any] | None,
    customer_name: str | None = None,
) -> str:
    """Generate an editable draft reply based strictly on the customer's latest order status.

    Never invents tracking numbers, couriers, or delivery dates.
    """
    if order is None:
        name = (customer_name or "").strip() or "Customer"
        return (
            f"Hi {name}, thank you for reaching out to Daily Brew support. We could not locate "
            "an order matching your phone number in our records. Could you please share your "
            "Order ID (for example, DB10231) so our support team can look into this right away?"
        )

    name = str(order.get("customer_name") or customer_name or "").strip() or "Customer"
    order_id = str(order.get("order_id") or "").strip() or "your order"
    status = str(order.get("status") or "").strip().lower()
    courier = str(order.get("courier") or "").strip()
    awb = str(order.get("awb") or "").strip()

    if status == "packed":
        return (
            f"Hi {name}, your Daily Brew order {order_id} has been packed and is being prepared "
            "for dispatch. Orders generally ship within 1–2 business days. Thank you for your patience!"
        )

    if status == "shipped":
        if courier and awb:
            return (
                f"Hi {name}, your Daily Brew order {order_id} has been shipped through {courier}. "
                f"Your tracking number is {awb}. You can use this number to track your shipment. "
                "Delivery generally takes 3–7 business days depending on your pincode."
            )
        if courier and not awb:
            return (
                f"Hi {name}, your Daily Brew order {order_id} has been shipped through {courier}, "
                "though the tracking number is not yet updated in our records. "
                "Delivery generally takes 3–7 business days depending on your pincode, and our "
                "support team will share the tracking number shortly."
            )
        if awb and not courier:
            return (
                f"Hi {name}, your Daily Brew order {order_id} has been shipped. "
                f"Your tracking number is {awb}. "
                "Delivery generally takes 3–7 business days depending on your pincode."
            )
        return (
            f"Hi {name}, your Daily Brew order {order_id} is marked as shipped, though courier and "
            "tracking details are not yet available in our records. Delivery generally takes "
            "3–7 business days depending on your pincode, and our support team will follow up "
            "with your dispatch details."
        )

    if status == "delivered":
        return (
            f"Hi {name}, our records show that your Daily Brew order {order_id} has been marked "
            "as delivered. If you have not received it, please let us know so our support team "
            "can investigate this further."
        )

    if status == "returned":
        return (
            f"Hi {name}, your Daily Brew order {order_id} is currently marked as returned in our "
            "records. Our support team will need to review the return details and assist you "
            "with the next steps."
        )

    return (
        f"Hi {name}, thank you for contacting Daily Brew support regarding order {order_id}. "
        "Our support team is reviewing your order details and will get back to you shortly."
    )
