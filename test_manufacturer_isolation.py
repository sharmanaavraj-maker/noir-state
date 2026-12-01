import os
import tempfile
import unittest

import server


class ManufacturerIsolationTests(unittest.TestCase):
    def setUp(self):
        server.DATABASE = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
        server.init_db()
        self.client = server.app.test_client()

    def tearDown(self):
        os.unlink(server.DATABASE)

    def owner_login(self):
        connection = server.db()
        connection.execute(
            "INSERT INTO users(name,email,password_hash,role,suspended) VALUES(?,?,?,?,0)",
            ("Owner", "owner@test.local", server.generate_password_hash("OwnerPassword123"), "owner"),
        )
        connection.commit()
        connection.close()
        return self.client.post("/owner/login", json={
            "email": "owner@test.local",
            "password": "OwnerPassword123",
        })

    def create_manufacturer(self, name, email, manufacturer_id):
        response = self.client.post("/api/admin/manufacturers", json={
            "name": name,
            "email": email,
            "manufacturerId": manufacturer_id,
        })
        manufacturer_db_id = response.get_json()["id"]
        account = self.client.post(
            f"/api/admin/manufacturers/{manufacturer_db_id}/account",
            json={"email": email, "password": "Manufacturer123"},
        )
        return manufacturer_db_id, account

    def login_manufacturer(self, email):
        return self.client.post("/manufacturer/login", json={
            "email": email,
            "password": "Manufacturer123",
        })

    def test_manufacturer_cannot_access_owner_dashboard(self):
        self.owner_login()
        manufacturer_id, _ = self.create_manufacturer("A", "a@test.local", "MFR-A")
        self.client.post("/owner/logout")
        self.login_manufacturer("a@test.local")
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 302)
        owner_api = self.client.get("/api/admin/orders")
        self.assertEqual(owner_api.status_code, 403)

    def test_manufacturer_isolated_from_other_manufacturer_order(self):
        self.owner_login()
        manufacturer_a, _ = self.create_manufacturer("A", "a@test.local", "MFR-A")
        manufacturer_b, _ = self.create_manufacturer("B", "b@test.local", "MFR-B")

        connection = server.db()
        connection.execute(
            "INSERT INTO orders(id,customer_name,address,subtotal,shipping,total,payment_status,status,created_at) "
            "VALUES(?,?,?,?,?,?,?, ?,?)",
            ("DAV-TEST", "Private Customer", "Private Address", 100, 0, 100, "pending", "placed", "2026-01-01"),
        )
        connection.execute(
            "INSERT INTO shipments(order_id,manufacturer_id,status,updated_at) VALUES(?,?,?,?)",
            ("DAV-TEST", manufacturer_a, "pending", "2026-01-01"),
        )
        connection.commit()
        connection.close()

        self.client.post("/owner/logout")
        self.login_manufacturer("a@test.local")
        self.assertEqual(self.client.get("/api/manufacturer/orders/DAV-TEST").status_code, 200)

        self.client.post("/manufacturer/logout")
        self.login_manufacturer("b@test.local")
        self.assertEqual(self.client.get("/api/manufacturer/orders/DAV-TEST").status_code, 404)
        forbidden_update = self.client.post(
            "/api/manufacturer/orders/DAV-TEST/status",
            json={"status": "processing"},
        )
        self.assertEqual(forbidden_update.status_code, 404)

    def test_manufacturer_profile_is_not_global(self):
        self.owner_login()
        self.create_manufacturer("A", "a@test.local", "MFR-A")
        self.create_manufacturer("B", "b@test.local", "MFR-B")
        self.client.post("/owner/logout")
        self.login_manufacturer("a@test.local")
        profile = self.client.get("/api/manufacturer/profile")
        self.assertEqual(profile.status_code, 200)
        body = profile.get_json()
        self.assertEqual(body["name"], "A")
        self.assertNotIn("B", str(body))

    def test_suspended_manufacturer_cannot_login(self):
        self.owner_login()
        manufacturer_id, _ = self.create_manufacturer("A", "a@test.local", "MFR-A")
        self.client.post(
            f"/api/admin/manufacturers/{manufacturer_id}/suspend",
            json={"suspended": True},
        )
        self.client.post("/owner/logout")
        response = self.login_manufacturer("a@test.local")
        self.assertEqual(response.status_code, 401)

    def test_unverified_owner_cannot_access_manufacturer_api(self):
        response = self.client.get("/api/manufacturer/orders")
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
