"""Server-side product catalogue backed by SQLite and JSON seed data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from database.connection import managed_connection
from database.schema import initialize_schema

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PRODUCTS_DIR = PROJECT_ROOT / "data" / "products"


def sync_products(db_path: str | Path | None = None) -> None:
    """Synchronize the local JSON catalogue into the products table without deleting records."""
    with managed_connection(db_path, create_if_missing=True) as conn:
        initialize_schema(conn)
        for path in sorted(PRODUCTS_DIR.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            image_path = str(data["images"][0]).replace("\\", "/")
            conn.execute(
                """
                INSERT INTO ecommerce_products
                    (name, slug, category, description, price, mrp, image_path, stock_quantity, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(slug) DO UPDATE SET
                    name=excluded.name,
                    category=excluded.category,
                    description=excluded.description,
                    price=excluded.price,
                    mrp=excluded.mrp,
                    image_path=excluded.image_path,
                    is_active=1
                """,
                (
                    data["name"],
                    data["slug"],
                    data["category"],
                    data["description"],
                    float(data["price"]),
                    float(data["mrp"]),
                    image_path,
                    100,
                ),
            )


def get_products(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    sync_products(db_path)
    with managed_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT product_id, name, slug, category, description, price, mrp,
                   image_path, stock_quantity, is_active
            FROM ecommerce_products
            WHERE is_active = 1
            ORDER BY product_id
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_product_by_slug(slug: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    sync_products(db_path)
    with managed_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT product_id, name, slug, category, description, price, mrp,
                   image_path, stock_quantity, is_active
            FROM ecommerce_products
            WHERE slug = ? AND is_active = 1
            """,
            (slug,),
        ).fetchone()
    return dict(row) if row else None
