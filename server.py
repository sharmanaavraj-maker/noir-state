import os
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from functools import wraps

from flask import Flask, jsonify, request, send_from_directory, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "davso.db"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")
app.secret_key = os.environ.get("DAVSO_SESSION_SECRET", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024


def db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    connection = db()
    connection.executescript("""
        PRAGMA foreign_keys = ON;
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('owner','manufacturer','customer')),
            manufacturer_id INTEGER,
            suspended INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(manufacturer_id) REFERENCES manufacturers(id)
        );
        CREATE TABLE IF NOT EXISTS manufacturers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            company_name TEXT,
            phone TEXT,
            email TEXT,
            address TEXT,
            city TEXT,
            state TEXT,
            pin_code TEXT,
            manufacturer_id TEXT UNIQUE,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            category TEXT,
            price INTEGER NOT NULL,
            discounted_price INTEGER,
            image TEXT,
            sizes TEXT,
            colours TEXT,
            stock INTEGER NOT NULL DEFAULT 0,
            sku TEXT UNIQUE,
            status TEXT NOT NULL DEFAULT 'draft',
            manufacturer_id INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY(manufacturer_id) REFERENCES manufacturers(id)
        );
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            password_hash TEXT
        );
        CREATE TABLE IF NOT EXISTS customer_addresses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            house TEXT,
            street TEXT,
            area TEXT,
            city TEXT,
            state TEXT,
            pin_code TEXT,
            delivery_instructions TEXT,
            FOREIGN KEY(customer_id) REFERENCES customers(id)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            customer_id INTEGER,
            customer_name TEXT NOT NULL,
            customer_email TEXT,
            customer_phone TEXT,
            alternate_phone TEXT,
            address TEXT NOT NULL,
            pin_code TEXT,
            delivery_instructions TEXT,
            subtotal INTEGER NOT NULL,
            shipping INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL,
            payment_status TEXT NOT NULL DEFAULT 'pending',
            payment_reference TEXT,
            status TEXT NOT NULL DEFAULT 'placed',
            created_at TEXT NOT NULL,
            FOREIGN KEY(customer_id) REFERENCES customers(id)
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            size TEXT,
            colour TEXT,
            unit_price INTEGER NOT NULL,
            manufacturer_id INTEGER,
            FOREIGN KEY(order_id) REFERENCES orders(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        );
        CREATE TABLE IF NOT EXISTS shipments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            manufacturer_id INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            tracking_number TEXT,
            rejection_reason TEXT,
            updated_at TEXT,
            FOREIGN KEY(order_id) REFERENCES orders(id),
            FOREIGN KEY(manufacturer_id) REFERENCES manufacturers(id)
        );
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            provider TEXT,
            provider_payment_id TEXT,
            amount INTEGER,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(order_id) REFERENCES orders(id)
        );
        CREATE TABLE IF NOT EXISTS coupons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            discount_type TEXT,
            discount_value INTEGER,
            active INTEGER NOT NULL DEFAULT 1
        );
    """)
    for table, column, definition in (
        ("manufacturers", "active", "INTEGER NOT NULL DEFAULT 1"),
        ("users", "manufacturer_id", "INTEGER"),
        ("users", "suspended", "INTEGER NOT NULL DEFAULT 0"),
    ):
        columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    owner_email = os.environ.get("DAVSO_OWNER_EMAIL", "owner@davso.local")
    owner_password = os.environ.get("DAVSO_OWNER_PASSWORD")
    existing = connection.execute("SELECT id FROM users WHERE email = ?", (owner_email,)).fetchone()
    if not existing and owner_password:
        connection.execute(
            "INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
            ("DAVSO Owner", owner_email, generate_password_hash(owner_password), "owner"),
        )
    connection.commit()
    connection.close()


init_db()


def login_required(role=None):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required"}), 401
                return redirect(url_for("owner_login"))
            if role:
                connection = db()
                user = connection.execute(
                    "SELECT role,suspended,manufacturer_id FROM users WHERE id=?",
                    (session["user_id"],),
                ).fetchone()
                connection.close()
                if not user or user["role"] != role or user["suspended"]:
                    if request.path.startswith("/api/"):
                        return jsonify({"error": "Forbidden"}), 403
                    return redirect(url_for("owner_login"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/<path:filename>")
def public_files(filename):
    if filename.startswith("api/"):
        return jsonify({"error": "Not found"}), 404
    file_path = BASE_DIR / filename
    if file_path.is_file():
        return send_from_directory(BASE_DIR, filename)
    return jsonify({"error": "Not found"}), 404


@app.get("/api/products")
def public_products():
    connection = db()
    rows = connection.execute("""
        SELECT id,name,description,category,price,discounted_price,image,sizes,colours,stock,sku,status
        FROM products WHERE status='published'
        ORDER BY id DESC
    """).fetchall()
    connection.close()
    return jsonify([dict(row) for row in rows])


@app.get("/api/products/<int:product_id>")
def public_product(product_id):
    connection = db()
    row = connection.execute("""
        SELECT id,name,description,category,price,discounted_price,image,sizes,colours,stock,sku,status
        FROM products WHERE id=? AND status='published'
    """, (product_id,))
    product = row.fetchone()
    connection.close()
    if not product:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(dict(product))


@app.post("/api/orders")
def create_order():
    data = request.get_json(silent=True) or {}
    required = ("customerName", "customerEmail", "customerPhone", "address", "pinCode", "items")
    if any(not data.get(field) for field in required):
        return jsonify({"error": "Missing required order details"}), 400
    if not isinstance(data["items"], list) or not data["items"]:
        return jsonify({"error": "Cart is empty"}), 400

    connection = db()
    subtotal = 0
    order_items = []
    try:
        for item in data["items"]:
            product = connection.execute(
                "SELECT id,name,price,discounted_price,stock,status,manufacturer_id FROM products WHERE id=?",
                (item["productId"],),
            ).fetchone()
            quantity = int(item.get("quantity", 1))
            if not product or product["status"] != "published":
                return jsonify({"error": "One or more products are unavailable"}), 400
            if quantity < 1 or quantity > product["stock"]:
                return jsonify({"error": f"Invalid quantity for {product['name']}"}), 400
            unit_price = product["discounted_price"] or product["price"]
            subtotal += unit_price * quantity
            order_items.append((product, quantity, item.get("size"), item.get("colour"), unit_price))

        order_id = f"DAV-{datetime.utcnow().strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"
        shipping = 0 if subtotal >= 150000 else 9900
        total = subtotal + shipping
        connection.execute("""
            INSERT INTO orders(
                id,customer_name,customer_email,customer_phone,alternate_phone,address,pin_code,
                delivery_instructions,subtotal,shipping,total,payment_status,status,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            order_id, data["customerName"], data["customerEmail"], data["customerPhone"],
            data.get("alternatePhone"), data["address"], data["pinCode"],
            data.get("deliveryInstructions"), subtotal, shipping, total,
            "pending", "placed", datetime.utcnow().isoformat()
        ))

        fulfillment_manufacturers = set()
        for product, quantity, size, colour, unit_price in order_items:
            connection.execute("""
                INSERT INTO order_items(order_id,product_id,product_name,quantity,size,colour,unit_price,manufacturer_id)
                VALUES(?,?,?,?,?,?,?,?)
            """, (order_id, product["id"], product["name"], quantity, size, colour, unit_price, product["manufacturer_id"]))
            connection.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product["id"]))
            if product["manufacturer_id"] and product["manufacturer_id"] not in fulfillment_manufacturers:
                connection.execute("""
                    INSERT INTO shipments(order_id,manufacturer_id,status,updated_at)
                    VALUES(?,?,?,?)
                """, (order_id, product["manufacturer_id"], "pending", datetime.utcnow().isoformat()))
                fulfillment_manufacturers.add(product["manufacturer_id"])
        connection.commit()
    except (KeyError, TypeError, ValueError, sqlite3.IntegrityError) as error:
        connection.rollback()
        connection.close()
        return jsonify({"error": "Unable to place order", "details": str(error)}), 400
    connection.close()
    return jsonify({"orderId": order_id, "total": total, "paymentStatus": "pending"}), 201


@app.get("/owner/login")
def owner_login():
    return send_from_directory(BASE_DIR, "owner-login.html")


@app.post("/owner/login")
def owner_login_submit():
    data = request.get_json(silent=True) or request.form
    connection = db()
    user = connection.execute(
        "SELECT id,password_hash,role,suspended FROM users WHERE email=?",
        (data.get("email"),),
    ).fetchone()
    connection.close()
    if not user or user["role"] != "owner" or user["suspended"] or not check_password_hash(user["password_hash"], data.get("password", "")):
        return jsonify({"error": "Invalid owner credentials"}), 401
    session.clear()
    session["user_id"] = user["id"]
    session["role"] = "owner"
    return jsonify({"redirect": "/admin"})


@app.post("/owner/logout")
@login_required("owner")
def owner_logout():
    session.clear()
    return jsonify({"redirect": "/owner/login"})


@app.get("/admin")
@login_required("owner")
def admin_dashboard():
    return send_from_directory(BASE_DIR, "admin.html")


@app.post("/api/admin/products")
@login_required("owner")
def admin_create_product():
    data = request.get_json(silent=True) or request.form
    required = ("name", "price")
    if not all(data.get(field) for field in required):
        return jsonify({"error": "Product name and price are required"}), 400
    try:
        price = int(float(data["price"]) * 100)
        discounted_price = int(float(data["discountedPrice"])) * 100 if data.get("discountedPrice") else None
        stock = int(data.get("stock", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid price or stock"}), 400
    connection = db()
    try:
        cursor = connection.execute("""
            INSERT INTO products(name,description,category,price,discounted_price,image,sizes,colours,stock,sku,status,manufacturer_id,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data["name"], data.get("description"), data.get("category"), price, discounted_price,
            data.get("image"), data.get("sizes"), data.get("colours"), stock, data.get("sku"),
            data.get("status", "draft"), data.get("manufacturerId") or None, datetime.utcnow().isoformat()
        ))
        connection.commit()
        product_id = cursor.lastrowid
    except sqlite3.IntegrityError as error:
        connection.close()
        return jsonify({"error": "Invalid or duplicate product", "details": str(error)}), 400
    connection.close()
    return jsonify({"id": product_id}), 201


@app.get("/api/admin/products")
@login_required("owner")
def admin_list_products():
    connection = db()
    rows = connection.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    connection.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/admin/manufacturers")
@login_required("owner")
def create_manufacturer():
    data = request.get_json(silent=True) or request.form
    if not data.get("name"):
        return jsonify({"error": "Manufacturer name is required"}), 400
    connection = db()
    try:
        cursor = connection.execute("""
            INSERT INTO manufacturers(name,company_name,phone,email,address,city,state,pin_code,manufacturer_id)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (
            data["name"], data.get("companyName"), data.get("phone"), data.get("email"),
            data.get("address"), data.get("city"), data.get("state"), data.get("pinCode"),
            data.get("manufacturerId")
        ))
        connection.commit()
        manufacturer_id = cursor.lastrowid
    except sqlite3.IntegrityError as error:
        connection.close()
        return jsonify({"error": "Manufacturer ID already exists"}), 400
    connection.close()
    return jsonify({"id": manufacturer_id}), 201


@app.get("/api/admin/manufacturers")
@login_required("owner")
def list_manufacturers():
    connection = db()
    rows = connection.execute("SELECT * FROM manufacturers ORDER BY id DESC").fetchall()
    connection.close()
    return jsonify([dict(row) for row in rows])


@app.get("/api/admin/orders")
@login_required("owner")
def admin_orders():
    connection = db()
    rows = connection.execute("SELECT * FROM orders ORDER BY created_at DESC").fetchall()
    result = []
    for row in rows:
        order = dict(row)
        items = connection.execute("""
            SELECT oi.*, m.name AS manufacturer_name
            FROM order_items oi
            LEFT JOIN manufacturers m ON m.id=oi.manufacturer_id
            WHERE oi.order_id=?
        """, (order["id"],)).fetchall()
        order["items"] = [dict(item) for item in items]
        result.append(order)
    connection.close()
    return jsonify(result)


@app.post("/api/admin/products/upload-image")
@login_required("owner")
def upload_product_image():
    file = request.files.get("image")
    if not file or not file.filename:
        return jsonify({"error": "Image is required"}), 400
    filename = f"{secrets.token_hex(12)}_{secure_filename(file.filename)}"
    file.save(UPLOAD_DIR / filename)
    return jsonify({"url": f"/uploads/{filename}"})


@app.get("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


@app.get("/manufacturer/login")
def manufacturer_login():
    return send_from_directory(BASE_DIR, "manufacturer-login.html")


@app.post("/manufacturer/login")
def manufacturer_login_submit():
    data = request.get_json(silent=True) or request.form
    connection = db()
    user = connection.execute(
        "SELECT id,password_hash,role,suspended,manufacturer_id FROM users WHERE email=?",
        (data.get("email"),),
    ).fetchone()
    connection.close()
    if not user or user["role"] != "manufacturer" or user["suspended"]:
        return jsonify({"error": "Invalid or suspended manufacturer account"}), 401
    if not check_password_hash(user["password_hash"], data.get("password", "")):
        return jsonify({"error": "Invalid credentials"}), 401
    session.clear()
    session["user_id"] = user["id"]
    session["role"] = "manufacturer"
    session["manufacturer_id"] = user["manufacturer_id"]
    return jsonify({"redirect": "/manufacturer/dashboard"})


@app.post("/manufacturer/logout")
@login_required("manufacturer")
def manufacturer_logout():
    session.clear()
    return jsonify({"redirect": "/manufacturer/login"})


@app.get("/manufacturer/dashboard")
@login_required("manufacturer")
def manufacturer_dashboard():
    return send_from_directory(BASE_DIR, "manufacturer-dashboard.html")


def manufacturer_id_for_session():
    connection = db()
    user = connection.execute(
        "SELECT manufacturer_id,suspended FROM users WHERE id=?",
        (session.get("user_id"),),
    ).fetchone()
    connection.close()
    if not user or user["suspended"] or not user["manufacturer_id"]:
        return None
    return user["manufacturer_id"]


@app.get("/api/manufacturer/profile")
@login_required("manufacturer")
def manufacturer_profile():
    manufacturer_id = manufacturer_id_for_session()
    if not manufacturer_id:
        return jsonify({"error": "Manufacturer account is unavailable"}), 403
    connection = db()
    profile = connection.execute(
        "SELECT id,name,company_name,phone,email,address,city,state,pin_code,manufacturer_id,active FROM manufacturers WHERE id=?",
        (manufacturer_id,),
    ).fetchone()
    connection.close()
    if not profile:
        return jsonify({"error": "Manufacturer not found"}), 404
    return jsonify(dict(profile))


@app.post("/api/manufacturer/profile")
@login_required("manufacturer")
def update_manufacturer_profile():
    manufacturer_id = manufacturer_id_for_session()
    if not manufacturer_id:
        return jsonify({"error": "Manufacturer account is unavailable"}), 403
    data = request.get_json(silent=True) or {}
    connection = db()
    connection.execute(
        "UPDATE manufacturers SET phone=?, address=?, city=?, state=?, pin_code=? WHERE id=?",
        (data.get("phone"), data.get("address"), data.get("city"), data.get("state"), data.get("pinCode"), manufacturer_id),
    )
    connection.commit()
    connection.close()
    return jsonify({"updated": True})


@app.get("/api/manufacturer/orders")
@login_required("manufacturer")
def manufacturer_orders():
    manufacturer_id = manufacturer_id_for_session()
    if not manufacturer_id:
        return jsonify({"error": "Manufacturer account is unavailable"}), 403
    connection = db()
    shipments = connection.execute("""
        SELECT s.id,s.order_id,s.status,s.tracking_number,s.rejection_reason,s.updated_at,
               o.customer_name,o.customer_phone,o.alternate_phone,o.address,o.pin_code,o.delivery_instructions,
               o.payment_status
        FROM shipments s
        JOIN orders o ON o.id=s.order_id
        WHERE s.manufacturer_id=?
        ORDER BY s.updated_at DESC
    """, (manufacturer_id,)).fetchall()
    result = []
    for shipment in shipments:
        items = connection.execute("""
            SELECT product_name,quantity,size,colour,unit_price
            FROM order_items
            WHERE order_id=? AND manufacturer_id=?
        """, (shipment["order_id"], manufacturer_id)).fetchall()
        row = dict(shipment)
        row["items"] = [dict(item) for item in items]
        result.append(row)
    connection.close()
    return jsonify(result)


@app.get("/api/manufacturer/orders/<order_id>")
@login_required("manufacturer")
def manufacturer_order_detail(order_id):
    manufacturer_id = manufacturer_id_for_session()
    if not manufacturer_id:
        return jsonify({"error": "Manufacturer account is unavailable"}), 403
    connection = db()
    shipment = connection.execute("""
        SELECT s.id,s.order_id,s.status,s.tracking_number,s.rejection_reason,s.updated_at,
               o.customer_name,o.customer_phone,o.alternate_phone,o.address,o.pin_code,o.delivery_instructions,
               o.payment_status
        FROM shipments s JOIN orders o ON o.id=s.order_id
        WHERE s.order_id=? AND s.manufacturer_id=?
    """, (order_id, manufacturer_id)).fetchone()
    if not shipment:
        connection.close()
        return jsonify({"error": "Fulfillment task not found"}), 404
    items = connection.execute("""
        SELECT product_name,quantity,size,colour,unit_price
        FROM order_items WHERE order_id=? AND manufacturer_id=?
    """, (order_id, manufacturer_id)).fetchall()
    result = dict(shipment)
    result["items"] = [dict(item) for item in items]
    connection.close()
    return jsonify(result)


@app.post("/api/manufacturer/orders/<order_id>/status")
@login_required("manufacturer")
def update_manufacturer_order_status(order_id):
    manufacturer_id = manufacturer_id_for_session()
    if not manufacturer_id:
        return jsonify({"error": "Manufacturer account is unavailable"}), 403
    data = request.get_json(silent=True) or {}
    allowed = {"accepted", "processing", "ready", "shipped", "completed", "rejected"}
    status = data.get("status")
    if status not in allowed:
        return jsonify({"error": "Invalid status"}), 400
    connection = db()
    shipment = connection.execute(
        "SELECT id FROM shipments WHERE order_id=? AND manufacturer_id=?",
        (order_id, manufacturer_id),
    ).fetchone()
    if not shipment:
        connection.close()
        return jsonify({"error": "Fulfillment task not found"}), 404
    connection.execute("""
        UPDATE shipments
        SET status=?,tracking_number=?,rejection_reason=?,updated_at=?
        WHERE id=?
    """, (
        status,
        data.get("trackingNumber"),
        data.get("rejectionReason") if status == "rejected" else None,
        datetime.utcnow().isoformat(),
        shipment["id"],
    ))
    connection.commit()
    connection.close()
    return jsonify({"updated": True, "status": status})


@app.post("/api/admin/manufacturers/<int:manufacturer_id>/account")
@login_required("owner")
def create_manufacturer_account(manufacturer_id):
    data = request.get_json(silent=True) or {}
    email = data.get("email")
    password = data.get("password")
    if not email or not password or len(password) < 12:
        return jsonify({"error": "Manufacturer email and a 12-character password are required"}), 400
    connection = db()
    manufacturer = connection.execute(
        "SELECT id,name FROM manufacturers WHERE id=?",
        (manufacturer_id,),
    ).fetchone()
    if not manufacturer:
        connection.close()
        return jsonify({"error": "Manufacturer not found"}), 404
    try:
        connection.execute(
            "INSERT INTO users(name,email,password_hash,role,manufacturer_id,suspended) VALUES(?,?,?,?,?,0)",
            (manufacturer["name"], email, generate_password_hash(password), "manufacturer", manufacturer_id),
        )
        connection.commit()
    except sqlite3.IntegrityError:
        connection.close()
        return jsonify({"error": "That login email is already in use"}), 400
    connection.close()
    return jsonify({"created": True}), 201


@app.get("/api/admin/manufacturers")
@login_required("owner")
def owner_list_manufacturers():
    connection = db()
    rows = connection.execute("""
        SELECT m.*, u.id AS account_id,u.email AS account_email,u.suspended
        FROM manufacturers m
        LEFT JOIN users u ON u.manufacturer_id=m.id AND u.role='manufacturer'
        ORDER BY m.id DESC
    """).fetchall()
    connection.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/admin/manufacturers/<int:manufacturer_id>/suspend")
@login_required("owner")
def suspend_manufacturer(manufacturer_id):
    data = request.get_json(silent=True) or {}
    suspended = 1 if data.get("suspended", True) else 0
    connection = db()
    if not connection.execute("SELECT id FROM manufacturers WHERE id=?", (manufacturer_id,)).fetchone():
        connection.close()
        return jsonify({"error": "Manufacturer not found"}), 404
    connection.execute("UPDATE users SET suspended=? WHERE manufacturer_id=? AND role='manufacturer'", (suspended, manufacturer_id))
    connection.execute("UPDATE manufacturers SET active=? WHERE id=?", (0 if suspended else 1, manufacturer_id))
    connection.commit()
    connection.close()
    return jsonify({"updated": True, "suspended": bool(suspended)})


@app.post("/api/admin/manufacturers/<int:manufacturer_id>/reset-password")
@login_required("owner")
def reset_manufacturer_password(manufacturer_id):
    data = request.get_json(silent=True) or {}
    password = data.get("password")
    if not password or len(password) < 12:
        return jsonify({"error": "A 12-character password is required"}), 400
    connection = db()
    user = connection.execute(
        "SELECT id FROM users WHERE manufacturer_id=? AND role='manufacturer'",
        (manufacturer_id,),
    ).fetchone()
    if not user:
        connection.close()
        return jsonify({"error": "Manufacturer account not found"}), 404
    connection.execute(
        "UPDATE users SET password_hash=? WHERE id=?",
        (generate_password_hash(password), user["id"]),
    )
    connection.commit()
    connection.close()
    return jsonify({"updated": True})


@app.post("/api/admin/products/<int:product_id>/manufacturer")
@login_required("owner")
def assign_product_manufacturer(product_id):
    data = request.get_json(silent=True) or {}
    manufacturer_id = data.get("manufacturerId")
    connection = db()
    if not connection.execute("SELECT id FROM products WHERE id=?", (product_id,)).fetchone():
        connection.close()
        return jsonify({"error": "Product not found"}), 404
    if manufacturer_id:
        if not connection.execute(
            "SELECT id FROM manufacturers WHERE id=? AND active=1",
            (manufacturer_id,),
        ).fetchone():
            connection.close()
            return jsonify({"error": "Manufacturer not found or inactive"}), 400
    connection.execute("UPDATE products SET manufacturer_id=? WHERE id=?", (manufacturer_id or None, product_id))
    connection.commit()
    connection.close()
    return jsonify({"updated": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_DEBUG") == "1")
