"""Deterministic generator for synthetic Daily Brew orders and support tickets.

Preserves the four original assignment orders and two original assignment tickets
verbatim, then appends synthetic sample records to reach ~1,000 orders and ~120 tickets.
"""

from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"

ORDERS_FIELDNAMES = [
    "order_id",
    "customer_phone",
    "customer_name",
    "created_at",
    "status",
    "courier",
    "awb",
    "pincode",
    "items",
    "total",
    "shipped_at",
]

TICKETS_FIELDNAMES = [
    "ticket_id",
    "customer_phone",
    "created_at",
    "channel",
    "message",
    "status",
]

# Original 4 assignment orders (preserved unchanged; optional shipped_at left blank).
ORIGINAL_ORDERS = [
    {
        "order_id": "DB10231",
        "customer_phone": "9876500011",
        "customer_name": "Asha R",
        "created_at": "2026-11-20T10:12:00",
        "status": "shipped",
        "courier": "Delhivery",
        "awb": "DL883201",
        "pincode": "560034",
        "items": "Cold Brew 6-pack x1",
        "total": "540",
        "shipped_at": "",
    },
    {
        "order_id": "DB10232",
        "customer_phone": "9876500022",
        "customer_name": "Rohit K",
        "created_at": "2026-11-21T14:40:00",
        "status": "delivered",
        "courier": "BlueDart",
        "awb": "BD772110",
        "pincode": "400050",
        "items": "Beans 250g x2",
        "total": "798",
        "shipped_at": "",
    },
    {
        "order_id": "DB10233",
        "customer_phone": "9876500011",
        "customer_name": "Asha R",
        "created_at": "2026-11-25T09:05:00",
        "status": "packed",
        "courier": "",
        "awb": "",
        "pincode": "560034",
        "items": "Instant Coffee x3",
        "total": "747",
        "shipped_at": "",
    },
    {
        "order_id": "DB10234",
        "customer_phone": "9876500033",
        "customer_name": "Meera S",
        "created_at": "2026-11-18T18:22:00",
        "status": "returned",
        "courier": "Delhivery",
        "awb": "DL883355",
        "pincode": "110017",
        "items": "Cold Brew 6-pack x1",
        "total": "540",
        "shipped_at": "",
    },
]

# Original 2 assignment tickets (preserved unchanged).
ORIGINAL_TICKETS = [
    {
        "ticket_id": "T501",
        "customer_phone": "9876500011",
        "created_at": "2026-11-26T11:00:00",
        "channel": "whatsapp",
        "message": "where is my order??",
        "status": "open",
    },
    {
        "ticket_id": "T502",
        "customer_phone": "9876500033",
        "created_at": "2026-11-26T12:30:00",
        "channel": "email",
        "message": "I never got my coffee, refund please",
        "status": "open",
    },
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan",
    "Krishna", "Ishaan", "Ananya", "Diya", "Saanvi", "Aadhya", "Pari", "Myra",
    "Kavya", "Riya", "Neha", "Pooja", "Rahul", "Siddharth", "Karan", "Nikhil",
    "Vikram", "Sneha", "Tanvi", "Shruti", "Meenakshi", "Deepak", "Manish", "Gaurav",
    "Priya", "Swati", "Nandini", "Varun", "Pranav", "Harsh", "Ritu", "Komal",
]
LAST_INITIALS = list("ABCDEFGHJKLMNPRSTUV")

PINCODES = [
    "560001", "560034", "560078", "400001", "400050", "400076",
    "110001", "110017", "110048", "500032", "500081", "600001",
    "600040", "411001", "411038", "700001", "700091", "380015",
    "302001", "226001", "682001", "160017",
]

CATALOG = [
    ("Cold Brew 6-pack", 540),
    ("Coffee Beans 250g", 399),
    ("Instant Coffee", 249),
    ("Hazelnut Cold Brew", 590),
    ("Coffee Starter Pack", 899),
]

COURIERS = [
    ("Delhivery", "DL"),
    ("BlueDart", "BD"),
    ("DTDC", "DT"),
]

TICKET_MESSAGES_OPEN = [
    "Where is my order? It has been days without an update.",
    "Has my coffee order been shipped yet?",
    "My shipment seems delayed, can you check with the courier?",
    "Tracking says delivered, but I have not received my package.",
    "I want a refund for my order, please help.",
    "Order still stuck in transit. Please share AWB status.",
    "Received wrong item or damaged bottle, need urgent support.",
    "Kindly confirm when my parcel will arrive.",
]

TICKET_MESSAGES_CLOSED = [
    "Thanks, received my cold brew package today!",
    "Issue resolved, appreciate the quick tracking link.",
    "Got the replacement pack, closing this request.",
    "Delivery completed, thank you Daily Brew team.",
]


def generate_datasets(
    data_dir: Path | None = None,
    total_orders: int = 1000,
    total_tickets: int = 120,
    seed: int = 42,
    reference_date: datetime | None = None,
) -> tuple[Path, Path]:
    """Generate synthetic orders.csv and tickets.csv while preserving original records."""
    rng = random.Random(seed)
    out_dir = data_dir if data_dir is not None else DEFAULT_DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ref_dt = reference_date if reference_date is not None else datetime(2026, 12, 12, 12, 0, 0)

    # Create a pool of synthetic customers (~450) so repeat orders & consistent profiles occur naturally.
    synthetic_customers: list[dict[str, str]] = []
    used_phones = {o["customer_phone"] for o in ORIGINAL_ORDERS}
    for i in range(450):
        while True:
            prefix = rng.choice(["98", "97", "96", "99", "91", "90", "88", "87", "80", "70"])
            phone = prefix + f"{10000000 + rng.randint(0, 89999999):08d}"
            if phone not in used_phones:
                used_phones.add(phone)
                break
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}"
        pincode = rng.choice(PINCODES)
        synthetic_customers.append(
            {"phone": phone, "name": name, "pincode": pincode}
        )

    orders: list[dict[str, str]] = list(ORIGINAL_ORDERS)
    used_order_ids = {o["order_id"] for o in orders}
    awb_counter = 900100

    num_synthetic_orders = max(0, total_orders - len(ORIGINAL_ORDERS))
    for idx in range(num_synthetic_orders):
        order_num = 10235 + idx
        order_id = f"DB{order_num}"
        while order_id in used_order_ids:
            order_num += 1
            order_id = f"DB{order_num}"
        used_order_ids.add(order_id)

        cust = rng.choice(synthetic_customers)
        status = rng.choices(
            ["delivered", "shipped", "packed", "returned"],
            weights=[0.52, 0.25, 0.16, 0.07],
            k=1,
        )[0]

        # Pick realistic dates in the ~55 days leading up to ref_dt.
        if status == "packed":
            days_ago = rng.randint(0, 4)
        elif status == "shipped":
            # Mix of fresh shipments (1-7 days) and delayed shipments (8-20 days)
            days_ago = rng.choices(
                [rng.randint(1, 7), rng.randint(8, 20)],
                weights=[0.68, 0.32],
                k=1,
            )[0]
        else:
            days_ago = rng.randint(3, 50)

        created_dt = ref_dt - timedelta(
            days=days_ago,
            hours=rng.randint(0, 14),
            minutes=rng.randint(0, 59),
        )

        if status == "packed":
            courier = ""
            awb = ""
            shipped_at = ""
        else:
            courier_name, awb_prefix = rng.choice(COURIERS)
            courier = courier_name
            awb_counter += rng.randint(1, 9)
            awb = f"{awb_prefix}{awb_counter}"
            # Shipped 0 to 1 day after creation (never after ref_dt)
            ship_dt = min(
                ref_dt - timedelta(hours=1),
                created_dt + timedelta(hours=rng.randint(4, 28)),
            )
            shipped_at = ship_dt.strftime("%Y-%m-%dT%H:%M:%S")

        # 1 to 2 distinct catalog line items
        line_count = rng.choices([1, 2], weights=[0.78, 0.22], k=1)[0]
        chosen_products = rng.sample(CATALOG, k=line_count)
        item_parts: list[str] = []
        total_amount = 0
        for prod_name, unit_price in chosen_products:
            qty = rng.choices([1, 2, 3], weights=[0.7, 0.22, 0.08], k=1)[0]
            item_parts.append(f"{prod_name} x{qty}")
            total_amount += unit_price * qty

        orders.append(
            {
                "order_id": order_id,
                "customer_phone": cust["phone"],
                "customer_name": cust["name"],
                "created_at": created_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                "status": status,
                "courier": courier,
                "awb": awb,
                "pincode": cust["pincode"],
                "items": "; ".join(item_parts),
                "total": str(total_amount),
                "shipped_at": shipped_at,
            }
        )

    orders_path = out_dir / "orders.csv"
    with orders_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=ORDERS_FIELDNAMES)
        writer.writeheader()
        writer.writerows(orders)

    # Generate tickets corresponding to synthetic customers with orders.
    # Guarantee several customers have 2-3 open tickets so the flag feature is clearly demonstrated.
    tickets: list[dict[str, str]] = list(ORIGINAL_TICKETS)
    used_ticket_ids = {t["ticket_id"] for t in tickets}

    order_customers = [
        o["customer_phone"] for o in orders[len(ORIGINAL_ORDERS):]
    ]
    unique_synth_phones = list(dict.fromkeys(order_customers))
    rng.shuffle(unique_synth_phones)

    multi_open_phones = unique_synth_phones[:8]  # 8 customers with 2-3 open tickets
    single_ticket_phones = unique_synth_phones[8:95]

    ticket_seq = 503

    def _next_ticket_id() -> str:
        nonlocal ticket_seq
        tid = f"T{ticket_seq}"
        while tid in used_ticket_ids:
            ticket_seq += 1
            tid = f"T{ticket_seq}"
        used_ticket_ids.add(tid)
        ticket_seq += 1
        return tid

    # Multi-open-ticket customers (each gets 2 or 3 open tickets + optional closed ticket)
    for phone in multi_open_phones:
        open_count = rng.choice([2, 2, 3])
        for _ in range(open_count):
            t_dt = ref_dt - timedelta(days=rng.randint(0, 6), hours=rng.randint(1, 12))
            tickets.append(
                {
                    "ticket_id": _next_ticket_id(),
                    "customer_phone": phone,
                    "created_at": t_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                    "channel": rng.choice(["whatsapp", "email"]),
                    "message": rng.choice(TICKET_MESSAGES_OPEN),
                    "status": "open",
                }
            )
        if rng.random() < 0.5:
            c_dt = ref_dt - timedelta(days=rng.randint(8, 25), hours=rng.randint(1, 12))
            tickets.append(
                {
                    "ticket_id": _next_ticket_id(),
                    "customer_phone": phone,
                    "created_at": c_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                    "channel": rng.choice(["whatsapp", "email"]),
                    "message": rng.choice(TICKET_MESSAGES_CLOSED),
                    "status": "closed",
                }
            )

    # Remaining tickets up to total_tickets (mix of open and closed)
    idx_phone = 0
    while len(tickets) < total_tickets:
        phone = single_ticket_phones[idx_phone % len(single_ticket_phones)]
        idx_phone += 1
        t_status = rng.choices(["open", "closed"], weights=[0.42, 0.58], k=1)[0]
        days_ago = rng.randint(0, 8) if t_status == "open" else rng.randint(5, 30)
        t_dt = ref_dt - timedelta(days=days_ago, hours=rng.randint(1, 14), minutes=rng.randint(0, 59))
        tickets.append(
            {
                "ticket_id": _next_ticket_id(),
                "customer_phone": phone,
                "created_at": t_dt.strftime("%Y-%m-%dT%H:%M:%S"),
                "channel": rng.choice(["whatsapp", "email"]),
                "message": rng.choice(
                    TICKET_MESSAGES_OPEN if t_status == "open" else TICKET_MESSAGES_CLOSED
                ),
                "status": t_status,
            }
        )

    tickets_path = out_dir / "tickets.csv"
    with tickets_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=TICKETS_FIELDNAMES)
        writer.writeheader()
        writer.writerows(tickets)

    return orders_path, tickets_path


if __name__ == "__main__":
    o_path, t_path = generate_datasets()
    print(f"Generated {o_path} and {t_path}")
