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
            role TEXT NOT NULL CHECK(role IN ('owner','manufacturer','customer'))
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
            manufacturer_id TEXT UNIQUE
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
                user = connection.execute("SELECT role FROM users WHERE id=?", (session["user_id"],)).fetchone()
                connection.close()
                if not user or user["role"] != role:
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

        for product, quantity, size, colour, unit_price in order_items:
            connection.execute("""
                INSERT INTO order_items(order_id,product_id,product_name,quantity,size,colour,unit_price,manufacturer_id)
                VALUES(?,?,?,?,?,?,?,?)
            """, (order_id, product["id"], product["name"], quantity, size, colour, unit_price, product["manufacturer_id"]))
            connection.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product["id"]))
            if product["manufacturer_id"]:
                connection.execute("""
                    INSERT INTO shipments(order_id,manufacturer_id,status,updated_at)
                    VALUES(?,?,?,?)
                """, (order_id, product["manufacturer_id"], "pending", datetime.utcnow().isoformat()))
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
        "SELECT id,password_hash,role FROM users WHERE email=?",
        (data.get("email"),),
    ).fetchone()
    connection.close()
    if not user or user["role"] != "owner" or not check_password_hash(user["password_hash"], data.get("password", "")):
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


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_DEBUG") == "1")
