"""SQLite schema and index definitions for Daily Brew."""

from __future__ import annotations

import sqlite3

ORDERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY COLLATE NOCASE,
    customer_phone TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('packed', 'shipped', 'delivered', 'returned')),
    courier TEXT NOT NULL DEFAULT '',
    awb TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
    pincode TEXT NOT NULL DEFAULT '',
    items TEXT NOT NULL DEFAULT '',
    total REAL NOT NULL DEFAULT 0 CHECK (total >= 0),
    shipped_at TEXT NOT NULL DEFAULT ''
);
"""

TICKETS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY COLLATE NOCASE,
    customer_phone TEXT NOT NULL,
    created_at TEXT NOT NULL,
    channel TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'closed'))
);
"""

AUTH_USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS auth_users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('customer', 'admin')),
    display_name TEXT NOT NULL,
    customer_id INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
"""

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_orders_order_id ON orders(order_id COLLATE NOCASE);",
    "CREATE INDEX IF NOT EXISTS idx_orders_customer_phone ON orders(customer_phone, created_at DESC, order_id DESC);",
    "CREATE INDEX IF NOT EXISTS idx_orders_awb ON orders(awb COLLATE NOCASE);",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);",
    "CREATE INDEX IF NOT EXISTS idx_orders_created_at ON orders(created_at DESC);",
    "CREATE INDEX IF NOT EXISTS idx_tickets_ticket_id ON tickets(ticket_id COLLATE NOCASE);",
    "CREATE INDEX IF NOT EXISTS idx_tickets_customer_phone ON tickets(customer_phone);",
    "CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, customer_phone);",
]

EXPECTED_INDEXES = (
    "idx_orders_order_id",
    "idx_orders_customer_phone",
    "idx_orders_awb",
    "idx_orders_status",
    "idx_orders_created_at",
    "idx_tickets_ticket_id",
    "idx_tickets_customer_phone",
    "idx_tickets_status",
)


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Create tables and search indexes idempotently."""
    conn.execute(ORDERS_TABLE_SQL)
    conn.execute(TICKETS_TABLE_SQL)

    ecommerce_tables = [
        """
        CREATE TABLE IF NOT EXISTS customers (
            customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS addresses (
            address_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            address_line TEXT NOT NULL,
            locality TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            pincode TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ecommerce_products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            price REAL NOT NULL CHECK (price >= 0),
            mrp REAL NOT NULL CHECK (mrp >= 0),
            image_path TEXT NOT NULL,
            stock_quantity INTEGER NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ecommerce_carts (
            cart_id TEXT PRIMARY KEY,
            customer_session TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ecommerce_cart_items (
            cart_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            cart_id TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            UNIQUE(cart_id, product_id),
            FOREIGN KEY (cart_id) REFERENCES ecommerce_carts(cart_id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES ecommerce_products(product_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ecommerce_order_items (
            item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            unit_price REAL NOT NULL CHECK (unit_price >= 0),
            subtotal REAL NOT NULL CHECK (subtotal >= 0),
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (product_id) REFERENCES ecommerce_products(product_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ecommerce_checkouts (
            idempotency_key TEXT PRIMARY KEY,
            order_id TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id)
        )
        """,
    ]
    for statement in ecommerce_tables:
        conn.execute(statement)

    conn.execute(AUTH_USERS_TABLE_SQL)

    order_columns = {
        "customer_id": "INTEGER",
        "subtotal": "REAL NOT NULL DEFAULT 0",
        "discount": "REAL NOT NULL DEFAULT 0",
        "delivery_fee": "REAL NOT NULL DEFAULT 0",
        "payment_method": "TEXT NOT NULL DEFAULT ''",
        "payment_status": "TEXT NOT NULL DEFAULT 'pending'",
        "shipping_address_id": "INTEGER",
        "idempotency_key": "TEXT NOT NULL DEFAULT ''",
    }
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
    for name, declaration in order_columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE orders ADD COLUMN {name} {declaration}")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_addresses_pincode ON addresses(pincode)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ecommerce_products_slug ON ecommerce_products(slug)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cart_items_cart ON ecommerce_cart_items(cart_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_order_items_order ON ecommerce_order_items(order_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ecommerce_checkouts_order ON ecommerce_checkouts(order_id)")
    for stmt in INDEX_STATEMENTS:
        conn.execute(stmt)


def initialize_auth_schema(conn: sqlite3.Connection) -> None:
    """Create the additive authentication table without altering commerce/support data."""
    conn.execute(AUTH_USERS_TABLE_SQL)
