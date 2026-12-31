from contextlib import contextmanager
import sqlite3
import os
import re
from datetime import date


class DatabaseManager:
    """Kelas Pengelola Koneksi & Inisialisasi Database SQLite berbasis PBO."""

    def __init__(self, db_path="database/bukutoko.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.init_database()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init_database(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Tabel Transaksi (Pemasukan, Pengeluaran, Utang)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS transaksi (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tanggal TEXT NOT NULL,
                    jenis TEXT NOT NULL CHECK(jenis IN ('Pemasukan', 'Pengeluaran', 'Utang')),
                    keterangan TEXT NOT NULL,
                    jumlah INTEGER NOT NULL,
                    status_lunas INTEGER DEFAULT 1
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pengaturan_toko (
                    id INTEGER PRIMARY KEY CHECK(id = 1),
                    nama_toko TEXT NOT NULL DEFAULT 'Bejo Nolimit',
                    alamat TEXT NOT NULL DEFAULT '',
                    telepon TEXT NOT NULL DEFAULT '',
                    pesan_penutup TEXT NOT NULL DEFAULT '',
                    lebar_kertas_mm INTEGER NOT NULL DEFAULT 80
                        CHECK(lebar_kertas_mm IN (58, 80))
                )
            """)
            cursor.execute(
                "INSERT OR IGNORE INTO pengaturan_toko (id) VALUES (1)"
            )

            transaction_columns = {
                column["name"]
                for column in cursor.execute("PRAGMA table_info(transaksi)")
            }
            if "tanggal_iso" not in transaction_columns:
                cursor.execute("ALTER TABLE transaksi ADD COLUMN tanggal_iso TEXT")

            month_numbers = {
                "jan": 1,
                "feb": 2,
                "mar": 3,
                "apr": 4,
                "mei": 5,
                "jun": 6,
                "jul": 7,
                "agu": 8,
                "sep": 9,
                "okt": 10,
                "nov": 11,
                "des": 12,
            }
            cursor.execute(
                "SELECT id, tanggal FROM transaksi "
                "WHERE tanggal_iso IS NULL OR tanggal_iso = ''"
            )
            for transaction in cursor.fetchall():
                parts = transaction["tanggal"].strip().split()
                if len(parts) != 3 or parts[1].lower() not in month_numbers:
                    continue
                try:
                    iso_date = date(
                        int(parts[2]),
                        month_numbers[parts[1].lower()],
                        int(parts[0]),
                    ).isoformat()
                except ValueError:
                    continue
                cursor.execute(
                    "UPDATE transaksi SET tanggal_iso = ? WHERE id = ?",
                    (iso_date, transaction["id"]),
                )

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pembayaran_utang (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaksi_id INTEGER NOT NULL,
                    tanggal TEXT NOT NULL,
                    jumlah INTEGER NOT NULL
                )
            """)
            payment_columns = {
                column["name"]
                for column in cursor.execute("PRAGMA table_info(pembayaran_utang)")
            }
            if "transaksi_pemasukan_id" not in payment_columns:
                cursor.execute(
                    "ALTER TABLE pembayaran_utang ADD COLUMN transaksi_pemasukan_id INTEGER"
                )

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS penjualan (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaksi_pemasukan_id INTEGER,
                    transaksi_utang_id INTEGER,
                    nomor_struk TEXT,
                    nama_pelanggan TEXT,
                    total_tagihan INTEGER,
                    uang_diterima INTEGER,
                    jasa_nama TEXT,
                    jasa_biaya INTEGER
                )
            """)
            sale_columns = {
                column["name"]
                for column in cursor.execute("PRAGMA table_info(penjualan)")
            }
            sale_column_definitions = {
                "nomor_struk": "TEXT",
                "nama_pelanggan": "TEXT",
                "nomor_whatsapp": "TEXT",
                "total_tagihan": "INTEGER",
                "uang_diterima": "INTEGER",
                "jasa_nama": "TEXT",
                "jasa_biaya": "INTEGER",
            }
            for column_name, definition in sale_column_definitions.items():
                if column_name not in sale_columns:
                    cursor.execute(
                        f"ALTER TABLE penjualan ADD COLUMN {column_name} {definition}"
                    )
            cursor.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_penjualan_nomor_struk "
                "ON penjualan(nomor_struk)"
            )

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS detail_penjualan (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    penjualan_id INTEGER NOT NULL,
                    stok_id INTEGER NOT NULL,
                    jumlah INTEGER NOT NULL,
                    nama_barang TEXT,
                    harga_satuan INTEGER
                )
            """)
            sale_detail_columns = {
                column["name"]
                for column in cursor.execute("PRAGMA table_info(detail_penjualan)")
            }
            sale_detail_column_definitions = {
                "nama_barang": "TEXT",
                "harga_satuan": "INTEGER",
            }
            for column_name, definition in sale_detail_column_definitions.items():
                if column_name not in sale_detail_columns:
                    cursor.execute(
                        f"ALTER TABLE detail_penjualan ADD COLUMN "
                        f"{column_name} {definition}"
                    )

            # Tabel Stok Barang Bengkel
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS stok_barang (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kode_barang TEXT UNIQUE NOT NULL,
                    nama_barang TEXT NOT NULL,
                    kategori TEXT NOT NULL,
                    stok INTEGER NOT NULL,
                    stok_terjual INTEGER NOT NULL DEFAULT 0,
                    stok_minimum INTEGER NOT NULL,
                    harga_beli INTEGER NOT NULL,
                    harga_jual INTEGER NOT NULL
                )
            """)
            stock_columns = {
                column["name"]
                for column in cursor.execute("PRAGMA table_info(stok_barang)")
            }
            if "stok_terjual" not in stock_columns:
                cursor.execute(
                    "ALTER TABLE stok_barang ADD COLUMN stok_terjual INTEGER NOT NULL DEFAULT 0"
                )
                stock_items = cursor.execute(
                    "SELECT id, nama_barang FROM stok_barang"
                ).fetchall()
                sales = cursor.execute(
                    "SELECT keterangan FROM transaksi WHERE jenis = 'Pemasukan'"
                ).fetchall()
                for stock_item in stock_items:
                    quantity_pattern = re.compile(
                        re.escape(stock_item["nama_barang"]) + r"\s+x(\d+)(?=\s*(?:,|$))",
                        re.IGNORECASE
                    )
                    total_sold = 0
                    for sale in sales:
                        description = sale["keterangan"] or ""
                        details = re.split(
                            r"\s*(?:—|–|\uFFFD|â€”)\s*",
                            description,
                            maxsplit=1
                        )[-1]
                        total_sold += sum(
                            int(match.group(1))
                            for match in quantity_pattern.finditer(details)
                        )
                    if total_sold:
                        cursor.execute(
                            "UPDATE stok_barang SET stok_terjual = ? WHERE id = ?",
                            (total_sold, stock_item["id"])
                        )

            # Tabel Daftar Belanja
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS daftar_belanja (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nama_barang TEXT NOT NULL,
                    jumlah_beli INTEGER NOT NULL,
                    satuan TEXT NOT NULL,
                    estimasi_harga INTEGER NOT NULL,
                    status TEXT DEFAULT 'Perlu Dibeli',
                    transaksi_id INTEGER,
                    stok_id INTEGER,
                    stok_ditambah INTEGER DEFAULT 0
                )
            """)
            shopping_columns = {
                column["name"]
                for column in cursor.execute("PRAGMA table_info(daftar_belanja)")
            }
            shopping_column_definitions = {
                "transaksi_id": "INTEGER",
                "stok_id": "INTEGER",
                "stok_ditambah": "INTEGER DEFAULT 0",
            }
            for column_name, definition in shopping_column_definitions.items():
                if column_name not in shopping_columns:
                    cursor.execute(
                        f"ALTER TABLE daftar_belanja ADD COLUMN {column_name} {definition}"
                    )

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pengingat_pelanggan (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nama_pelanggan TEXT NOT NULL,
                    nomor_whatsapp TEXT NOT NULL,
                    tanggal_estimasi TEXT NOT NULL,
                    tujuan TEXT NOT NULL CHECK(
                        tujuan IN (
                            'servis', 'ganti_oli', 'ganti_kampas_rem',
                            'tune_up', 'lainnya'
                        )
                    ),
                    detail TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'Aktif'
                        CHECK(status IN ('Aktif', 'Selesai'))
                )
            """)

            conn.commit()