import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta

from app import BukuTokoApp
from database.db_manager import DatabaseManager


class TransactionIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test.db")
        self.client = BukuTokoApp(self.db_path).app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_financial_summary_uses_inclusive_custom_date_range(self):
        with DatabaseManager(self.db_path).get_connection() as connection:
            connection.executemany(
                """INSERT INTO transaksi
                   (tanggal, tanggal_iso, jenis, keterangan, jumlah, status_lunas)
                   VALUES (?, ?, ?, ?, ?, 1)""",
                [
                    ("1 Mar 2026", "2026-03-01", "Pemasukan", "Penjualan", 1000),
                    ("2 Mar 2026", "2026-03-02", "Pemasukan", "Servis", 300),
                    ("2 Mar 2026", "2026-03-02", "Pengeluaran", "Beli oli", 400),
                    ("2 Mar 2026", "2026-03-02", "Utang", "Pelanggan", 800),
                    ("3 Mar 2026", "2026-03-03", "Pemasukan", "Di luar rentang", 50),
                ],
            )

        response = self.client.get(
            "/api/ringkasan-keuangan?periode=custom&mulai=2026-03-01&akhir=2026-03-02"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "start_date": "2026-03-01",
            "end_date": "2026-03-02",
            "pemasukan": 1300,
            "pemasukan_formatted": "Rp 1.300",
            "pengeluaran": 400,
            "pengeluaran_formatted": "Rp 400",
            "selisih": 900,
            "selisih_formatted": "Rp 900",
        })

    def test_financial_summary_rejects_invalid_custom_range(self):
        response = self.client.get(
            "/api/ringkasan-keuangan?periode=custom&mulai=2026-03-03&akhir=2026-03-01"
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.get(
            "/api/ringkasan-keuangan?periode=custom&mulai=2026-02-30&akhir=2026-03-01"
        )
        self.assertEqual(response.status_code, 400)

    def test_financial_summary_period_presets_return_expected_dates(self):
        today = date.today()
        last_month_end = today.replace(day=1) - timedelta(days=1)
        expected_ranges = {
            "today": (today, today),
            "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
            "this_month": (today.replace(day=1), today),
            "last_month": (last_month_end.replace(day=1), last_month_end),
        }
        for period, (start_date, end_date) in expected_ranges.items():
            with self.subTest(period=period):
                response = self.client.get(
                    f"/api/ringkasan-keuangan?periode={period}"
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()["start_date"], start_date.isoformat())
                self.assertEqual(response.get_json()["end_date"], end_date.isoformat())

    def create_stock(self, stock=5):
        response = self.client.post("/api/stok", json={
            "kode_barang": "BUSI-01",
            "nama_barang": "Busi",
            "kategori": "Suku Cadang",
            "stok": stock,
            "stok_minimum": 1,
            "harga_beli": 1000,
            "harga_jual": 2000
        })
        self.assertEqual(response.status_code, 201)
        return response.get_json()["data"]

    def create_sale(self, product, quantity=1, received=0):
        return self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": f"Pelanggan — Busi x{quantity}",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 2000 * quantity,
            "jumlah": received,
            "barang": [{"id": product["id"], "quantity": quantity}]
        })

    def test_store_settings_have_defaults(self):
        response = self.client.get("/api/pengaturan")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "nama_toko": "Bejo Nolimit",
            "alamat": "",
            "telepon": "",
            "pesan_penutup": "",
            "lebar_kertas_mm": 80
        })

    def test_store_settings_can_be_saved_and_changed(self):
        first = {
            "nama_toko": "Bengkel Bejo",
            "alamat": "",
            "telepon": "",
            "pesan_penutup": "Terima kasih",
            "lebar_kertas_mm": 58
        }
        saved = self.client.put("/api/pengaturan", json=first)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.get_json()["data"], first)

        changed = dict(first, nama_toko="Bejo Nolimit", lebar_kertas_mm=80)
        updated = self.client.put("/api/pengaturan", json=changed)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.client.get("/api/pengaturan").get_json(), changed)

    def test_store_settings_reject_invalid_values(self):
        valid = {
            "nama_toko": "Bengkel Bejo",
            "alamat": "",
            "telepon": "",
            "pesan_penutup": "",
            "lebar_kertas_mm": 80
        }
        invalid_payloads = (
            dict(valid, nama_toko=""),
            dict(valid, nama_toko="T" * 61),
            dict(valid, alamat="A" * 121),
            dict(valid, telepon="0812/3456"),
            dict(valid, telepon="0" * 26),
            dict(valid, pesan_penutup="P" * 81),
            dict(valid, lebar_kertas_mm=72),
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.put("/api/pengaturan", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["status"], "error")

    def test_zero_payment_records_full_amount_as_debt(self):
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Servis",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 25000,
            "jumlah": 0
        })

        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.get_json()["data"]["pemasukan"])
        self.assertEqual(response.get_json()["data"]["utang"]["jumlah"], 25000)
        self.assertIsNone(self.client.get("/api/utang").get_json()[0]["nomor_whatsapp"])

    def test_income_whatsapp_is_optional_and_available_for_debt_reminders(self):
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan — Servis ringan",
            "nama_pelanggan": "Pelanggan",
            "nomor_whatsapp": "0812 3456-7890",
            "total_tagihan": 25000,
            "jumlah": 0
        })

        self.assertEqual(response.status_code, 201)
        debt = self.client.get("/api/utang").get_json()[0]
        self.assertEqual(debt["nomor_whatsapp"], "6281234567890")

    def test_income_rejects_invalid_whatsapp_number(self):
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan — Servis ringan",
            "nama_pelanggan": "Pelanggan",
            "nomor_whatsapp": "0812abc",
            "total_tagihan": 25000,
            "jumlah": 0
        })

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/api/utang").get_json(), [])

    def test_customer_reminder_can_be_created_updated_completed_and_deleted(self):
        created = self.client.post("/api/pengingat", json={
            "nama_pelanggan": "Pelanggan Uji",
            "nomor_whatsapp": "0812 3456-7890",
            "tanggal_estimasi": "2027-01-15",
            "tujuan": "ganti_oli",
            "detail": "Oli mesin"
        })

        self.assertEqual(created.status_code, 201)
        reminder = created.get_json()["data"]
        self.assertEqual(reminder["nomor_whatsapp"], "6281234567890")
        self.assertEqual(reminder["status"], "Aktif")
        self.assertEqual(self.client.get("/api/pengingat").get_json(), [reminder])

        updated = self.client.put(f"/api/pengingat/{reminder['id']}", json={
            "nama_pelanggan": "Pelanggan Uji",
            "nomor_whatsapp": "6281234567890",
            "tanggal_estimasi": "2027-02-01",
            "tujuan": "servis",
            "detail": "Servis berkala"
        })
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            updated.get_json()["data"]["tanggal_estimasi"],
            "2027-02-01"
        )
        self.assertEqual(
            self.client.post(f"/api/pengingat/{reminder['id']}/selesai").status_code,
            200
        )
        self.assertEqual(
            self.client.get("/api/pengingat").get_json()[0]["status"],
            "Selesai"
        )
        self.assertEqual(
            self.client.delete(f"/api/pengingat/{reminder['id']}").status_code,
            200
        )
        self.assertEqual(self.client.get("/api/pengingat").get_json(), [])

    def test_customer_reminder_rejects_invalid_contact_schedule_and_purpose(self):
        valid = {
            "nama_pelanggan": "Pelanggan Uji",
            "nomor_whatsapp": "081234567890",
            "tanggal_estimasi": "2027-01-15",
            "tujuan": "servis",
            "detail": ""
        }
        invalid_payloads = (
            dict(valid, nama_pelanggan=""),
            dict(valid, nama_pelanggan="P" * 101),
            dict(valid, nomor_whatsapp="0812abc"),
            dict(valid, nomor_whatsapp=""),
            dict(valid, tanggal_estimasi="2027-02-30"),
            dict(valid, tujuan="towing"),
            dict(valid, detail="D" * 121),
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post("/api/pengingat", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["status"], "error")

    def test_customer_reminder_page_exposes_schedule_and_template_fields(self):
        response = self.client.get("/")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('data-page="pengingat"', html)
        self.assertIn('id="page-pengingat"', html)
        self.assertIn('name="tanggal_estimasi"', html)
        self.assertIn('<option value="ganti_oli">Ganti oli</option>', html)
        self.assertIn("Tombol WhatsApp membuka pesan siap kirim", html)

    def test_income_requires_customer_and_bill_total(self):
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pemasukan",
            "jumlah": 10000
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn("Nama pelanggan", response.get_json()["message"])

    def test_existing_database_migration_adds_payment_transaction_link(self):
        db_path = os.path.join(self.temp_dir.name, "legacy.db")
        connection = sqlite3.connect(db_path)
        connection.execute(
            """CREATE TABLE pembayaran_utang (
                id INTEGER PRIMARY KEY,
                transaksi_id INTEGER NOT NULL,
                tanggal TEXT NOT NULL,
                jumlah INTEGER NOT NULL
            )"""
        )
        connection.execute(
            "INSERT INTO pembayaran_utang (transaksi_id, tanggal, jumlah) VALUES (1, '13 Des 2026', 500)"
        )
        connection.commit()
        connection.close()

        DatabaseManager(db_path)
        migrated = sqlite3.connect(db_path)
        try:
            columns = {
                row[1] for row in migrated.execute("PRAGMA table_info(pembayaran_utang)")
            }
            row = migrated.execute(
                "SELECT transaksi_id, jumlah FROM pembayaran_utang"
            ).fetchone()
        finally:
            migrated.close()

        self.assertIn("transaksi_pemasukan_id", columns)
        self.assertEqual(row, (1, 500))

    def test_sales_migration_preserves_legacy_rows_without_backfilling(self):
        db_path = os.path.join(self.temp_dir.name, "legacy_sales.db")
        connection = sqlite3.connect(db_path)
        connection.execute(
            """CREATE TABLE penjualan (
                id INTEGER PRIMARY KEY,
                transaksi_pemasukan_id INTEGER,
                transaksi_utang_id INTEGER
            )"""
        )
        connection.execute(
            """CREATE TABLE detail_penjualan (
                id INTEGER PRIMARY KEY,
                penjualan_id INTEGER NOT NULL,
                stok_id INTEGER NOT NULL,
                jumlah INTEGER NOT NULL
            )"""
        )
        connection.execute(
            "INSERT INTO penjualan VALUES (1, 10, NULL)"
        )
        connection.execute(
            "INSERT INTO detail_penjualan VALUES (1, 1, 20, 3)"
        )
        connection.commit()
        connection.close()

        DatabaseManager(db_path)
        migrated = sqlite3.connect(db_path)
        try:
            sale = migrated.execute(
                """SELECT transaksi_pemasukan_id, nomor_struk, nama_pelanggan,
                          nomor_whatsapp, total_tagihan, uang_diterima, jasa_nama,
                          jasa_biaya
                   FROM penjualan WHERE id = 1"""
            ).fetchone()
            detail = migrated.execute(
                """SELECT penjualan_id, stok_id, jumlah, nama_barang, harga_satuan
                   FROM detail_penjualan WHERE id = 1"""
            ).fetchone()
        finally:
            migrated.close()

        self.assertEqual(sale, (10, None, None, None, None, None, None, None))
        self.assertEqual(detail, (1, 20, 3, None, None))

    def test_receipt_page_shows_message_for_transaction_from_legacy_database(self):
        db_path = os.path.join(self.temp_dir.name, "legacy_transactions.db")
        connection = sqlite3.connect(db_path)
        connection.execute(
            """CREATE TABLE transaksi (
                id INTEGER PRIMARY KEY,
                tanggal TEXT NOT NULL,
                jenis TEXT NOT NULL,
                keterangan TEXT NOT NULL,
                jumlah INTEGER NOT NULL,
                status_lunas INTEGER DEFAULT 1
            )"""
        )
        connection.execute(
            """INSERT INTO transaksi
               (id, tanggal, jenis, keterangan, jumlah, status_lunas)
               VALUES (1, '13 Des 2026', 'Pemasukan', 'Pemasukan lama', 1000, 1)"""
        )
        connection.commit()
        connection.close()

        legacy_client = BukuTokoApp(db_path).app.test_client()
        response = legacy_client.get("/struk/penjualan/1")

        self.assertEqual(response.status_code, 409)
        self.assertIn(
            "Struk tidak tersedia untuk transaksi lama.",
            response.get_data(as_text=True)
        )

    def test_deleting_sale_restores_stock_and_removes_split_transactions(self):
        product = self.create_stock()
        response = self.create_sale(product, quantity=2, received=1000)
        self.assertEqual(response.status_code, 201)
        created = response.get_json()["data"]
        self.assertIsNotNone(created["pemasukan"])
        self.assertIsNotNone(created["utang"])

        stock = self.client.get("/api/stok").get_json()[0]
        self.assertEqual(stock["stok"], 3)
        self.assertEqual(stock["stok_terjual"], 2)
        self.assertEqual(
            self.client.delete(f"/api/stok/{product['id']}").status_code,
            409
        )

        deleted = self.client.delete(
            f"/api/transaksi/{created['pemasukan']['id']}"
        )
        self.assertEqual(deleted.status_code, 200)
        restored = self.client.get("/api/stok").get_json()[0]
        self.assertEqual(restored["stok"], 5)
        self.assertEqual(restored["stok_terjual"], 0)
        self.assertEqual(self.client.get("/api/transaksi").get_json(), [])
        connection = sqlite3.connect(self.db_path)
        try:
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM penjualan").fetchone()[0],
                0
            )
        finally:
            connection.close()

    def test_receipt_numbers_are_sequential_unique_and_reset_daily(self):
        first_product = self.create_stock()
        first = self.create_sale(first_product, received=2000)
        second = self.create_sale(first_product, received=2000)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)

        different_day = self.client.post("/api/transaksi", json={
            "tanggal": "14 Des 2026",
            "tanggal_iso": "2026-12-14",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 1000,
            "jumlah": 1000
        })
        self.assertEqual(different_day.status_code, 201)

        connection = sqlite3.connect(self.db_path)
        try:
            receipts = [
                row[0] for row in connection.execute(
                    "SELECT nomor_struk FROM penjualan ORDER BY id"
                )
            ]
        finally:
            connection.close()
        self.assertEqual(
            receipts,
            ["BJ-20261213-0001", "BJ-20261213-0002", "BJ-20261214-0001"]
        )
        self.assertEqual(len(receipts), len(set(receipts)))

    def test_sale_snapshots_item_price_when_created(self):
        product = self.create_stock()
        response = self.create_sale(product, received=2000)
        self.assertEqual(response.status_code, 201)

        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                "UPDATE stok_barang SET harga_jual = 3500 WHERE id = ?",
                (product["id"],)
            )
            connection.commit()
            detail = connection.execute(
                """SELECT nama_barang, harga_satuan
                   FROM detail_penjualan"""
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(detail, ("Busi", 2000))

    def test_service_only_and_combined_sales_are_snapshotted(self):
        service_only = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan — Ganti oli",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 15000,
            "jumlah": 15000,
            "jasa_nama": "Ganti oli",
            "jasa_biaya": 15000
        })
        self.assertEqual(service_only.status_code, 201)

        product = self.create_stock()
        combined = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan — Servis dan Busi x1",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 7000,
            "jumlah": 7000,
            "jasa_nama": "Servis",
            "jasa_biaya": 5000,
            "barang": [{"id": product["id"], "quantity": 1}]
        })
        self.assertEqual(combined.status_code, 201)

        connection = sqlite3.connect(self.db_path)
        try:
            sales = connection.execute(
                """SELECT nama_pelanggan, total_tagihan, uang_diterima,
                          jasa_nama, jasa_biaya
                   FROM penjualan ORDER BY id"""
            ).fetchall()
            details = connection.execute(
                "SELECT nama_barang, harga_satuan FROM detail_penjualan"
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(sales, [
            ("Pelanggan", 15000, 15000, "Ganti oli", 15000),
            ("Pelanggan", 7000, 7000, "Servis", 5000)
        ])
        self.assertEqual(details, [("Busi", 2000)])

    def test_sales_receipt_shows_partial_debt(self):
        product = self.create_stock()
        created = self.create_sale(product, received=500).get_json()["data"]

        for transaction in (created["utang"], created["pemasukan"]):
            receipt = self.client.get(
                f"/api/struk/penjualan/{transaction['id']}"
            )
            self.assertEqual(receipt.status_code, 200)
            self.assertEqual(receipt.get_json()["status"], "BELUM LUNAS")
            self.assertEqual(receipt.get_json()["sisa_utang"], 1500)
            self.assertEqual(receipt.get_json()["barang"], [{
                "nama": "Busi",
                "qty": 1,
                "harga_satuan": 2000,
                "subtotal": 2000
            }])

    def test_sales_receipt_shows_change_when_paid_in_full(self):
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 1000,
            "jumlah": 1500
        })
        transaction_id = response.get_json()["data"]["pemasukan"]["id"]

        receipt = self.client.get(f"/api/struk/penjualan/{transaction_id}")

        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(receipt.get_json()["status"], "LUNAS")
        self.assertEqual(receipt.get_json()["kembalian"], 500)

    def test_sales_receipt_includes_service_only(self):
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan - Servis",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 15000,
            "jumlah": 15000,
            "jasa_nama": "Ganti oli",
            "jasa_biaya": 15000
        })
        transaction_id = response.get_json()["data"]["pemasukan"]["id"]

        receipt = self.client.get(f"/api/struk/penjualan/{transaction_id}")

        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(receipt.get_json()["barang"], [])
        self.assertEqual(receipt.get_json()["jasa"], [
            {"nama": "Ganti oli", "biaya": 15000}
        ])

    def test_sales_receipt_includes_items_and_service(self):
        product = self.create_stock()
        response = self.client.post("/api/transaksi", json={
            "tanggal": "13 Des 2026",
            "tanggal_iso": "2026-12-13",
            "jenis": "Pemasukan",
            "keterangan": "Pelanggan - Servis dan Busi",
            "nama_pelanggan": "Pelanggan",
            "total_tagihan": 7000,
            "jumlah": 7000,
            "jasa_nama": "Servis",
            "jasa_biaya": 5000,
            "barang": [{"id": product["id"], "quantity": 1}]
        })
        transaction_id = response.get_json()["data"]["pemasukan"]["id"]

        receipt = self.client.get(f"/api/struk/penjualan/{transaction_id}")

        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(receipt.get_json()["barang"][0]["subtotal"], 2000)
        self.assertEqual(receipt.get_json()["jasa"], [
            {"nama": "Servis", "biaya": 5000}
        ])

    def test_installment_receipt_has_cumulative_payment_through_that_installment(self):
        product = self.create_stock()
        debt_id = self.create_sale(product).get_json()["data"]["utang"]["id"]
        first = self.client.post(
            f"/api/utang/{debt_id}/bayar",
            json={"jumlah": 500, "tanggal": "13 Des 2026"}
        ).get_json()["data"]
        self.client.post(
            f"/api/utang/{debt_id}/bayar",
            json={"jumlah": 300, "tanggal": "14 Des 2026"}
        )

        receipt = self.client.get(f"/api/struk/cicilan/{first['id']}")

        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(receipt.get_json()["jumlah_dibayar"], 500)
        self.assertEqual(receipt.get_json()["total_utang"], 2000)
        self.assertEqual(receipt.get_json()["total_sudah_dibayar"], 500)
        self.assertEqual(receipt.get_json()["sisa_utang"], 1500)
        self.assertEqual(receipt.get_json()["status"], "BELUM LUNAS")

    def test_legacy_sales_receipt_returns_conflict(self):
        product = self.create_stock()
        transaction_id = self.create_sale(product).get_json()["data"]["utang"]["id"]
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                """UPDATE penjualan
                   SET nomor_struk = NULL, nama_pelanggan = NULL,
                       total_tagihan = NULL, uang_diterima = NULL"""
            )
            connection.commit()
        finally:
            connection.close()

        response = self.client.get(f"/api/struk/penjualan/{transaction_id}")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.get_json()["message"],
            "Struk tidak tersedia untuk transaksi lama."
        )

    def test_transaction_lists_mark_receipt_only_when_receipt_data_exists(self):
        product = self.create_stock()
        transaction_id = self.create_sale(product).get_json()["data"]["utang"]["id"]

        transactions = self.client.get("/api/transaksi?jenis=Utang").get_json()
        debts = self.client.get("/api/utang").get_json()

        self.assertTrue(next(row for row in transactions if row["id"] == transaction_id)["has_struk"])
        self.assertTrue(next(row for row in debts if row["id"] == transaction_id)["has_struk"])

        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                """UPDATE penjualan
                   SET nomor_struk = NULL, nama_pelanggan = NULL,
                       total_tagihan = NULL, uang_diterima = NULL"""
            )
            connection.commit()
        finally:
            connection.close()

        transactions = self.client.get("/api/transaksi?jenis=Utang").get_json()
        debts = self.client.get("/api/utang").get_json()

        self.assertFalse(next(row for row in transactions if row["id"] == transaction_id)["has_struk"])
        self.assertFalse(next(row for row in debts if row["id"] == transaction_id)["has_struk"])

    def test_receipt_endpoints_return_not_found_for_missing_ids(self):
        sales = self.client.get("/api/struk/penjualan/99999")
        installment = self.client.get("/api/struk/cicilan/99999")

        self.assertEqual(sales.status_code, 404)
        self.assertEqual(installment.status_code, 404)

    def test_receipt_pages_render_sales_and_installment_html(self):
        self.client.put("/api/pengaturan", json={
            "nama_toko": "Bengkel Uji",
            "alamat": "",
            "telepon": "",
            "pesan_penutup": "",
            "lebar_kertas_mm": 58
        })
        product = self.create_stock()
        debt_id = self.create_sale(product).get_json()["data"]["utang"]["id"]

        sale_page = self.client.get(f"/struk/penjualan/{debt_id}")

        self.assertEqual(sale_page.status_code, 200)
        self.assertIn("Bengkel Uji", sale_page.get_data(as_text=True))
        self.assertIn("Rp 2.000", sale_page.get_data(as_text=True))

        payment = self.client.post(
            f"/api/utang/{debt_id}/bayar",
            json={"jumlah": 500, "tanggal": "13 Des 2026"}
        ).get_json()["data"]
        installment_page = self.client.get(
            f"/struk/cicilan/{payment['id']}"
        )

        self.assertEqual(installment_page.status_code, 200)
        self.assertIn("Bengkel Uji", installment_page.get_data(as_text=True))
        self.assertIn("Rp 2.000", installment_page.get_data(as_text=True))

    def test_receipt_page_offers_optional_recommendation_note_before_printing(self):
        product = self.create_stock()
        debt_id = self.create_sale(product).get_json()["data"]["utang"]["id"]

        page = self.client.get(f"/struk/penjualan/{debt_id}")
        html = page.get_data(as_text=True)

        self.assertEqual(page.status_code, 200)
        self.assertIn("Catatan rekomendasi (opsional)", html)
        self.assertIn('id="recommendationMessage" hidden', html)
        self.assertIn('id="recommendationText"', html)
        self.assertIn('document.getElementById("recommendationText").textContent = note;', html)
        self.assertIn("window.print();", html)
        self.assertNotIn('window.addEventListener("load"', html)

    def test_receipt_pages_show_missing_and_legacy_messages(self):
        missing_sale = self.client.get("/struk/penjualan/99999")
        missing_installment = self.client.get("/struk/cicilan/99999")

        self.assertEqual(missing_sale.status_code, 404)
        self.assertIn("Transaksi tidak ditemukan", missing_sale.get_data(as_text=True))
        self.assertEqual(missing_installment.status_code, 404)
        self.assertIn(
            "Pembayaran cicilan tidak ditemukan",
            missing_installment.get_data(as_text=True)
        )

        product = self.create_stock()
        debt_id = self.create_sale(product).get_json()["data"]["utang"]["id"]
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                """UPDATE penjualan
                   SET nomor_struk = NULL, nama_pelanggan = NULL,
                       total_tagihan = NULL, uang_diterima = NULL"""
            )
            connection.commit()
        finally:
            connection.close()

        legacy_page = self.client.get(f"/struk/penjualan/{debt_id}")

        self.assertEqual(legacy_page.status_code, 409)
        self.assertIn(
            "Struk tidak tersedia untuk transaksi lama.",
            legacy_page.get_data(as_text=True)
        )

    def test_receipt_page_omits_blank_contacts_and_uses_configured_width(self):
        product = self.create_stock()
        debt_id = self.create_sale(product).get_json()["data"]["utang"]["id"]
        settings = {
            "nama_toko": "Bengkel Uji",
            "alamat": "",
            "telepon": "",
            "pesan_penutup": "",
            "lebar_kertas_mm": 58
        }

        for width in (58, 80):
            with self.subTest(width=width):
                settings["lebar_kertas_mm"] = width
                saved = self.client.put("/api/pengaturan", json=settings)
                self.assertEqual(saved.status_code, 200)

                page = self.client.get(f"/struk/penjualan/{debt_id}")
                html = page.get_data(as_text=True)

                self.assertEqual(page.status_code, 200)
                self.assertIn(f"size: {width}mm auto", html)
                self.assertNotIn("<p>", html)
                self.assertNotIn("</p>", html)

    def test_sale_with_installments_requires_removing_payment_first(self):
        product = self.create_stock()
        response = self.create_sale(product)
        debt_id = response.get_json()["data"]["utang"]["id"]

        payment = self.client.post(
            f"/api/utang/{debt_id}/bayar",
            json={"jumlah": 500, "tanggal": "13 Des 2026"}
        )
        self.assertEqual(payment.status_code, 201)
        payment_transaction = self.client.get(
            "/api/transaksi?jenis=Pemasukan"
        ).get_json()[0]

        blocked = self.client.delete(f"/api/transaksi/{debt_id}")
        self.assertEqual(blocked.status_code, 409)

        removed_payment = self.client.delete(
            f"/api/transaksi/{payment_transaction['id']}"
        )
        self.assertEqual(removed_payment.status_code, 200)
        debt = self.client.get("/api/utang").get_json()[0]
        self.assertEqual(debt["sisa"], 2000)
        self.assertEqual(debt["dicicil"], 0)

        removed_sale = self.client.delete(f"/api/transaksi/{debt_id}")
        self.assertEqual(removed_sale.status_code, 200)
        stock = self.client.get("/api/stok").get_json()[0]
        self.assertEqual(stock["stok"], 5)

    def test_purchased_item_and_linked_expense_must_be_undone(self):
        item = self.client.post("/api/belanja", json={
            "nama_barang": "Oli",
            "jumlah_beli": 2,
            "satuan": "botol",
            "estimasi_harga": 50000
        }).get_json()["data"]
        purchase = self.client.post(
            f"/api/belanja/{item['id']}/beli",
            json={
                "harga_aktual": 50000,
                "stok_baru": {
                    "stok_minimum": 1,
                    "harga_beli": 25000,
                    "harga_jual": 30000
                }
            }
        )
        self.assertEqual(purchase.status_code, 200)

        self.assertEqual(
            self.client.delete(f"/api/belanja/{item['id']}").status_code,
            409
        )
        expense = self.client.get("/api/transaksi?jenis=Pengeluaran").get_json()[0]
        self.assertEqual(
            self.client.delete(f"/api/transaksi/{expense['id']}").status_code,
            409
        )
        self.assertEqual(
            self.client.post(f"/api/belanja/{item['id']}/batal").status_code,
            200
        )

    def test_dashboard_shopping_count_matches_unchecked_list_rows(self):
        self.create_stock(stock=5)
        items = []
        for _ in range(3):
            response = self.client.post("/api/belanja", json={
                "nama_barang": "Busi",
                "jumlah_beli": 1,
                "satuan": "pcs",
                "estimasi_harga": 1000
            })
            self.assertEqual(response.status_code, 201)
            items.append(response.get_json()["data"])

        bought = self.client.post(
            f"/api/belanja/{items[0]['id']}/beli",
            json={"harga_aktual": 1000}
        )
        self.assertEqual(bought.status_code, 200)

        for code, name in (("LAMP-01", "Lampu"), ("OLI-01", "Oli")):
            response = self.client.post("/api/stok", json={
                "kode_barang": code,
                "nama_barang": name,
                "kategori": "Suku Cadang",
                "stok": 1,
                "stok_minimum": 1,
                "harga_beli": 1000,
                "harga_jual": 2000
            })
            self.assertEqual(response.status_code, 201)

        dashboard = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dashboard["summary"]["item_belanja_count"], "2 Item")


if __name__ == "__main__":
    unittest.main()
