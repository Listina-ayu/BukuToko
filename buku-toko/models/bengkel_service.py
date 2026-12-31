import re
import sqlite3
from datetime import date, timedelta
from typing import Optional
from database.db_manager import DatabaseManager
from models.entities import Transaksi, BarangStok, ItemBelanja, BaseEntity


def normalize_transaction_date(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Tanggal transaksi tidak valid.")

    value = value.strip()
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        pass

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
    parts = value.split()
    if len(parts) == 3 and parts[1].lower() in month_numbers:
        try:
            return date(
                int(parts[2]),
                month_numbers[parts[1].lower()],
                int(parts[0]),
            ).isoformat()
        except ValueError:
            pass

    raise ValueError("Tanggal transaksi harus berupa tanggal yang valid.")


def normalize_whatsapp_number(value: str) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Nomor WhatsApp tidak valid.")

    value = value.strip()
    if not value:
        return None
    if not re.fullmatch(r"[+\d\s().-]+", value) or (
        "+" in value and (value.count("+") > 1 or not value.startswith("+"))
    ):
        raise ValueError("Nomor WhatsApp hanya boleh berisi angka dan format nomor telepon.")

    digits = re.sub(r"\D", "", value)
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    elif digits.startswith("8"):
        digits = "62" + digits
    if not 7 <= len(digits) <= 15:
        raise ValueError("Nomor WhatsApp harus berisi 7 sampai 15 angka.")
    return digits


class BengkelManager:
    """Service Class berbasis PBO yang mengelola logika bisnis Bengkel Motor BukuToko."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def get_pengaturan(self) -> dict:
        with self.db.get_connection() as conn:
            row = conn.execute(
                """SELECT nama_toko, alamat, telepon, pesan_penutup, lebar_kertas_mm
                   FROM pengaturan_toko WHERE id = 1"""
            ).fetchone()
            return dict(row)

    def get_struk_penjualan(self, transaksi_id: int) -> Optional[dict]:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """SELECT p.*, t.tanggal, d.id AS utang_id, d.jumlah AS jumlah_utang
                   FROM penjualan p
                   JOIN transaksi t
                     ON t.id = ? AND (
                         p.transaksi_pemasukan_id = t.id
                         OR p.transaksi_utang_id = t.id
                     )
                   LEFT JOIN transaksi d
                     ON d.id = p.transaksi_utang_id AND d.jenis = 'Utang'""",
                (transaksi_id,)
            )
            sale = cur.fetchone()
            if not sale:
                cur.execute(
                    "SELECT 1 FROM transaksi WHERE id = ? AND jenis IN ('Pemasukan', 'Utang')",
                    (transaksi_id,)
                )
                if cur.fetchone():
                    raise ValueError("Struk tidak tersedia untuk transaksi lama.")
                return None

            if any(
                sale[field] is None
                for field in ("nomor_struk", "nama_pelanggan", "total_tagihan", "uang_diterima")
            ):
                raise ValueError("Struk tidak tersedia untuk transaksi lama.")

            cur.execute(
                """SELECT nama_barang, jumlah, harga_satuan
                   FROM detail_penjualan WHERE penjualan_id = ? ORDER BY id""",
                (sale["id"],)
            )
            barang = [
                {
                    "nama": item["nama_barang"],
                    "qty": item["jumlah"],
                    "harga_satuan": item["harga_satuan"],
                    "subtotal": item["jumlah"] * item["harga_satuan"]
                }
                for item in cur.fetchall()
            ]

            sisa_utang = 0
            if sale["utang_id"] is not None:
                cur.execute(
                    """SELECT COALESCE(SUM(jumlah), 0)
                       FROM pembayaran_utang WHERE transaksi_id = ?""",
                    (sale["utang_id"],)
                )
                sudah_dibayar = cur.fetchone()[0]
                sisa_utang = max(0, sale["jumlah_utang"] - sudah_dibayar)
            else:
                sisa_utang = max(0, sale["total_tagihan"] - sale["uang_diterima"])

            data = {
                "toko": self.get_pengaturan(),
                "nomor_struk": sale["nomor_struk"],
                "tanggal": sale["tanggal"],
                "nama_pelanggan": sale["nama_pelanggan"],
                "barang": barang,
                "jasa": (
                    [{"nama": sale["jasa_nama"], "biaya": sale["jasa_biaya"]}]
                    if sale["jasa_nama"] and sale["jasa_biaya"] > 0 else []
                ),
                "total_tagihan": sale["total_tagihan"],
                "uang_diterima": sale["uang_diterima"],
                "status": "LUNAS" if sisa_utang == 0 else "BELUM LUNAS"
            }
            if sale["uang_diterima"] > sale["total_tagihan"]:
                data["kembalian"] = sale["uang_diterima"] - sale["total_tagihan"]
            elif sisa_utang > 0:
                data["sisa_utang"] = sisa_utang
            return data

    def get_struk_cicilan(self, pembayaran_id: int) -> Optional[dict]:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """SELECT p.id, p.transaksi_id, p.tanggal, p.jumlah,
                          t.keterangan AS nama_pelanggan, t.jumlah AS total_utang,
                          s.nama_pelanggan AS nama_pelanggan_penjualan
                   FROM pembayaran_utang p
                   JOIN transaksi t ON t.id = p.transaksi_id AND t.jenis = 'Utang'
                   LEFT JOIN penjualan s ON s.transaksi_utang_id = t.id
                   WHERE p.id = ?""",
                (pembayaran_id,)
            )
            payment = cur.fetchone()
            if not payment:
                return None

            cur.execute(
                """SELECT COALESCE(SUM(jumlah), 0)
                   FROM pembayaran_utang
                   WHERE transaksi_id = ? AND id <= ?""",
                (payment["transaksi_id"], payment["id"])
            )
            total_sudah_dibayar = cur.fetchone()[0]
            sisa_utang = max(0, payment["total_utang"] - total_sudah_dibayar)
            return {
                "toko": self.get_pengaturan(),
                "tanggal": payment["tanggal"],
                "nama_pelanggan": (
                    payment["nama_pelanggan_penjualan"] or payment["nama_pelanggan"]
                ),
                "jumlah_dibayar": payment["jumlah"],
                "total_utang": payment["total_utang"],
                "total_sudah_dibayar": total_sudah_dibayar,
                "sisa_utang": sisa_utang,
                "status": "LUNAS" if sisa_utang == 0 else "BELUM LUNAS"
            }

    def simpan_pengaturan(self, data: dict) -> dict:
        if not isinstance(data, dict):
            raise ValueError("Data pengaturan tidak valid.")

        with self.db.get_connection() as conn:
            current = conn.execute(
                """SELECT nama_toko, alamat, telepon, pesan_penutup, lebar_kertas_mm
                   FROM pengaturan_toko WHERE id = 1"""
            ).fetchone()
            values = dict(current)

            nama_toko = data.get("nama_toko")
            if not isinstance(nama_toko, str) or not nama_toko.strip():
                raise ValueError("Nama toko wajib diisi.")
            values["nama_toko"] = nama_toko.strip()
            if len(values["nama_toko"]) > 60:
                raise ValueError("Nama toko maksimal 60 karakter.")

            for field, label, maximum in (
                ("alamat", "Alamat", 120),
                ("telepon", "Telepon", 25),
                ("pesan_penutup", "Pesan penutup", 80),
            ):
                if field in data:
                    value = data[field]
                    if not isinstance(value, str):
                        raise ValueError(f"{label} harus berupa teks.")
                    value = value.strip()
                    if len(value) > maximum:
                        raise ValueError(f"{label} maksimal {maximum} karakter.")
                    if field == "telepon" and re.fullmatch(r"[0-9+() -]*", value) is None:
                        raise ValueError(
                            "Telepon hanya boleh berisi angka, spasi, +, -, dan tanda kurung."
                        )
                    values[field] = value

            if "lebar_kertas_mm" in data:
                width = data["lebar_kertas_mm"]
                if isinstance(width, bool) or str(width) not in ("58", "80"):
                    raise ValueError("Lebar kertas hanya boleh 58 atau 80 mm.")
                values["lebar_kertas_mm"] = int(width)

            conn.execute(
                """UPDATE pengaturan_toko
                   SET nama_toko = ?, alamat = ?, telepon = ?, pesan_penutup = ?,
                       lebar_kertas_mm = ?
                   WHERE id = 1""",
                (
                    values["nama_toko"],
                    values["alamat"],
                    values["telepon"],
                    values["pesan_penutup"],
                    values["lebar_kertas_mm"],
                )
            )
            return values

    def get_dashboard_summary(self) -> dict:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            today = date.today()
            today_iso = today.isoformat()
            yesterday_iso = (today - timedelta(days=1)).isoformat()

            cur.execute(
                "SELECT COALESCE(SUM(jumlah), 0) FROM transaksi "
                "WHERE jenis = 'Pemasukan' AND tanggal_iso = ?",
                (today_iso,)
            )
            pemasukan_hari_ini = cur.fetchone()[0]

            cur.execute(
                "SELECT COALESCE(SUM(jumlah), 0) FROM transaksi "
                "WHERE jenis = 'Pengeluaran' AND tanggal_iso = ?",
                (today_iso,)
            )
            pengeluaran_hari_ini = cur.fetchone()[0]

            cur.execute(
                """SELECT jenis, COALESCE(SUM(jumlah), 0) AS jumlah
                   FROM transaksi
                   WHERE tanggal_iso = ? AND jenis IN ('Pemasukan', 'Pengeluaran')
                   GROUP BY jenis""",
                (yesterday_iso,)
            )
            yesterday_totals = {row["jenis"]: row["jumlah"] for row in cur.fetchall()}
            pemasukan_kemarin = yesterday_totals.get("Pemasukan", 0)
            pengeluaran_kemarin = yesterday_totals.get("Pengeluaran", 0)

            # Sisa utang = nominal utang dikurangi cicilan yang sudah masuk
            cur.execute(
                """SELECT COALESCE(SUM(
                       MAX(t.jumlah - COALESCE(
                           (SELECT SUM(p.jumlah) FROM pembayaran_utang p
                            WHERE p.transaksi_id = t.id), 0), 0)
                   ), 0)
                   FROM transaksi t
                   WHERE t.jenis = 'Utang' AND t.status_lunas = 0"""
            )
            total_utang = cur.fetchone()[0]

            cur.execute(
                "SELECT COUNT(*) FROM daftar_belanja "
                "WHERE COALESCE(status, '') != 'Sudah Dibeli'"
            )
            item_belanja = cur.fetchone()[0]

            return {
                "pemasukan_hari_ini": pemasukan_hari_ini,
                "pemasukan_formatted": BaseEntity.format_rupiah(pemasukan_hari_ini),
                "pemasukan_persen": self._format_daily_change(pemasukan_hari_ini, pemasukan_kemarin),
                "pengeluaran_hari_ini": pengeluaran_hari_ini,
                "pengeluaran_formatted": BaseEntity.format_rupiah(pengeluaran_hari_ini),
                "pengeluaran_persen": self._format_daily_change(pengeluaran_hari_ini, pengeluaran_kemarin),
                "total_utang": total_utang,
                "utang_formatted": BaseEntity.format_rupiah(total_utang),
                "item_belanja_count": f"{item_belanja} Item"
            }

    def get_financial_summary(
        self, period: str, start_date: str = None, end_date: str = None
    ) -> dict:
        today = date.today()
        if period == "today":
            first_day = last_day = today
        elif period == "yesterday":
            first_day = last_day = today - timedelta(days=1)
        elif period == "this_month":
            first_day = today.replace(day=1)
            last_day = today
        elif period == "last_month":
            last_day = today.replace(day=1) - timedelta(days=1)
            first_day = last_day.replace(day=1)
        elif period == "custom":
            first_day = date.fromisoformat(normalize_transaction_date(start_date))
            last_day = date.fromisoformat(normalize_transaction_date(end_date))
            if first_day.isoformat() != start_date or last_day.isoformat() != end_date:
                raise ValueError("Tanggal harus berformat YYYY-MM-DD.")
            if first_day > last_day:
                raise ValueError("Tanggal mulai tidak boleh melewati tanggal akhir.")
        else:
            raise ValueError("Periode ringkasan tidak valid.")

        with self.db.get_connection() as conn:
            rows = conn.execute(
                """SELECT jenis, COALESCE(SUM(jumlah), 0) AS jumlah
                   FROM transaksi
                   WHERE tanggal_iso BETWEEN ? AND ?
                     AND jenis IN ('Pemasukan', 'Pengeluaran')
                   GROUP BY jenis""",
                (first_day.isoformat(), last_day.isoformat())
            ).fetchall()
            totals = {row["jenis"]: row["jumlah"] for row in rows}

        pemasukan = totals.get("Pemasukan", 0)
        pengeluaran = totals.get("Pengeluaran", 0)
        selisih = pemasukan - pengeluaran
        return {
            "start_date": first_day.isoformat(),
            "end_date": last_day.isoformat(),
            "pemasukan": pemasukan,
            "pemasukan_formatted": BaseEntity.format_rupiah(pemasukan),
            "pengeluaran": pengeluaran,
            "pengeluaran_formatted": BaseEntity.format_rupiah(pengeluaran),
            "selisih": selisih,
            "selisih_formatted": BaseEntity.format_rupiah(selisih),
        }

    @staticmethod
    def _format_daily_change(today: int, yesterday: int) -> str:
        if yesterday == 0:
            return "-"
        percentage = ((today - yesterday) / yesterday) * 100
        return f"{percentage:+.0f}%"

    def get_recent_transactions(self, limit: int = 5, jenis_filter: str = None, search_query: str = None) -> list:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            query = """SELECT t.*,
                              (SELECT p.id
                               FROM pembayaran_utang p
                               WHERE p.transaksi_pemasukan_id = t.id
                               LIMIT 1) AS id_pembayaran,
                              EXISTS(
                                  SELECT 1 FROM penjualan s
                                  WHERE s.transaksi_pemasukan_id = t.id
                                     OR s.transaksi_utang_id = t.id
                              ) AS is_penjualan,
                              EXISTS(
                                  SELECT 1 FROM penjualan s
                                  WHERE (s.transaksi_pemasukan_id = t.id
                                     OR s.transaksi_utang_id = t.id)
                                    AND s.nomor_struk IS NOT NULL
                                    AND s.nama_pelanggan IS NOT NULL
                                    AND s.total_tagihan IS NOT NULL
                                    AND s.uang_diterima IS NOT NULL
                              ) AS has_struk
                       FROM transaksi t WHERE 1=1"""
            params = []
            if jenis_filter:
                query += " AND t.jenis = ?"
                params.append(jenis_filter)
            if search_query:
                query += " AND (t.keterangan LIKE ? OR t.tanggal LIKE ? OR t.jenis LIKE ?)"
                like_q = f"%{search_query}%"
                params.extend([like_q, like_q, like_q])
            query += " ORDER BY t.id DESC LIMIT ?"
            params.append(limit)
            cur.execute(query, params)

            transactions = []
            for row in cur.fetchall():
                transaction = Transaksi(
                    tanggal=row["tanggal"],
                    jenis=row["jenis"],
                    keterangan=row["keterangan"],
                    jumlah=row["jumlah"],
                    status_lunas=row["status_lunas"],
                    entity_id=row["id"]
                ).to_dict()
                transaction["id_pembayaran"] = row["id_pembayaran"]
                transaction["is_penjualan"] = bool(row["is_penjualan"])
                transaction["has_struk"] = bool(row["has_struk"])
                transactions.append(transaction)
            return transactions

    def tambah_transaksi(
        self,
        transaksi: Transaksi,
        barang_dijual: list = None,
        total_tagihan: int = None,
        nama_pelanggan: str = None,
        nomor_whatsapp: str = None,
        tanggal_iso: str = None,
        jasa_nama: str = None,
        jasa_biaya: int = 0
    ) -> dict:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            tanggal_iso = normalize_transaction_date(tanggal_iso or transaksi.tanggal)

            if transaksi.jenis == "Pemasukan" and total_tagihan is not None:
                if total_tagihan <= 0:
                    raise ValueError("Total tagihan harus lebih dari 0.")
                if not isinstance(nama_pelanggan, str) or not nama_pelanggan.strip():
                    raise ValueError("Nama pelanggan wajib diisi.")
                nomor_whatsapp = normalize_whatsapp_number(nomor_whatsapp)
                if transaksi.jumlah < 0:
                    raise ValueError("Jumlah uang diterima tidak boleh kurang dari 0.")
                if isinstance(jasa_biaya, bool) or not isinstance(jasa_biaya, int):
                    raise ValueError("Biaya jasa harus berupa bilangan bulat.")
                if jasa_biaya < 0:
                    raise ValueError("Biaya jasa tidak boleh kurang dari 0.")
                if jasa_nama is not None and not isinstance(jasa_nama, str):
                    raise ValueError("Nama jasa tidak valid.")
                jasa_nama = jasa_nama.strip() if jasa_nama else None
                if jasa_biaya > 0 and not jasa_nama:
                    raise ValueError("Nama jasa wajib diisi jika biaya jasa lebih dari 0.")

                jumlah_barang = {}
                baris_barang = []
                for item in barang_dijual or []:
                    if not isinstance(item, dict):
                        raise ValueError("Data barang transaksi tidak valid.")
                    barang_id = int(item.get("id", 0))
                    jumlah = int(item.get("quantity", 0))
                    if barang_id <= 0 or jumlah <= 0:
                        raise ValueError("Barang dan jumlah harus dipilih.")
                    # Harga satuan boleh diubah kasir saat transaksi; jika tidak
                    # dikirim, harga jual di Stock dipakai.
                    harga_item = item.get("harga")
                    if harga_item is not None and (
                        isinstance(harga_item, bool)
                        or not isinstance(harga_item, int)
                        or harga_item < 0
                    ):
                        raise ValueError(
                            "Harga satuan barang harus berupa bilangan bulat tidak negatif."
                        )
                    jumlah_barang[barang_id] = jumlah_barang.get(barang_id, 0) + jumlah
                    baris_barang.append((barang_id, jumlah, harga_item))
            if jumlah_barang and (
                transaksi.jenis != "Pemasukan" or total_tagihan is None
            ):
                raise ValueError(
                    "Penjualan barang harus menggunakan transaksi pemasukan dengan total tagihan."
                )

            barang_snapshot = {}
            for barang_id, jumlah in jumlah_barang.items():
                cur.execute(
                    "SELECT stok, nama_barang, harga_jual FROM stok_barang WHERE id = ?",
                    (barang_id,)
                )
                barang = cur.fetchone()
                if not barang or barang["stok"] < jumlah:
                    raise ValueError("Stok barang tidak mencukupi. Perbarui pilihan barang lalu coba lagi.")
                barang_snapshot[barang_id] = barang

            if transaksi.jenis == "Pemasukan" and total_tagihan is not None:
                pemasukan = None
                utang = None
                dibayar = min(transaksi.jumlah, total_tagihan)

                if dibayar > 0:
                    trx_pemasukan = Transaksi(
                        tanggal=transaksi.tanggal,
                        jenis="Pemasukan",
                        keterangan=transaksi.keterangan,
                        jumlah=dibayar,
                        status_lunas=1
                    )
                    cur.execute(
                        "INSERT INTO transaksi (tanggal, tanggal_iso, jenis, keterangan, jumlah, status_lunas) VALUES (?, ?, ?, ?, ?, ?)",
                        (trx_pemasukan.tanggal, tanggal_iso, trx_pemasukan.jenis, trx_pemasukan.keterangan,
                         trx_pemasukan.jumlah, trx_pemasukan.status_lunas)
                    )
                    trx_pemasukan._id = cur.lastrowid
                    pemasukan = trx_pemasukan.to_dict()

                if transaksi.jumlah < total_tagihan:
                    trx_utang = Transaksi(
                        tanggal=transaksi.tanggal,
                        jenis="Utang",
                        keterangan=nama_pelanggan.strip(),
                        jumlah=total_tagihan - transaksi.jumlah,
                        status_lunas=0
                    )
                    cur.execute(
                        "INSERT INTO transaksi (tanggal, tanggal_iso, jenis, keterangan, jumlah, status_lunas) VALUES (?, ?, ?, ?, ?, ?)",
                        (trx_utang.tanggal, tanggal_iso, trx_utang.jenis, trx_utang.keterangan,
                         trx_utang.jumlah, trx_utang.status_lunas)
                    )
                    trx_utang._id = cur.lastrowid
                    utang = trx_utang.to_dict()
            else:
                cur.execute(
                    "INSERT INTO transaksi (tanggal, tanggal_iso, jenis, keterangan, jumlah, status_lunas) VALUES (?, ?, ?, ?, ?, ?)",
                    (transaksi.tanggal, tanggal_iso, transaksi.jenis, transaksi.keterangan,
                     transaksi.jumlah, transaksi.status_lunas)
                )
                transaksi._id = cur.lastrowid

            for barang_id, jumlah in jumlah_barang.items():
                cur.execute(
                    """UPDATE stok_barang
                       SET stok = stok - ?, stok_terjual = stok_terjual + ?
                       WHERE id = ? AND stok >= ?""",
                    (jumlah, jumlah, barang_id, jumlah)
                )
                if cur.rowcount != 1:
                    raise ValueError("Stok barang berubah sebelum transaksi disimpan. Coba lagi.")

            if total_tagihan is not None:
                receipt_prefix = f"BJ-{tanggal_iso.replace('-', '')}-"
                cur.execute(
                    """SELECT COALESCE(
                               MAX(CAST(substr(nomor_struk, ?) AS INTEGER)), 0
                           )
                       FROM penjualan
                       WHERE nomor_struk LIKE ?""",
                    (len(receipt_prefix) + 1, receipt_prefix + "%")
                )
                next_receipt_number = cur.fetchone()[0] + 1
                nomor_struk = f"{receipt_prefix}{next_receipt_number:04d}"
                cur.execute(
                    """INSERT INTO penjualan
                       (transaksi_pemasukan_id, transaksi_utang_id, nomor_struk,
                        nama_pelanggan, nomor_whatsapp, total_tagihan, uang_diterima,
                        jasa_nama, jasa_biaya)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        pemasukan["id"] if pemasukan else None,
                        utang["id"] if utang else None,
                        nomor_struk,
                        nama_pelanggan.strip(),
                        nomor_whatsapp,
                        total_tagihan,
                        transaksi.jumlah,
                        jasa_nama,
                        jasa_biaya,
                    )
                )
                penjualan_id = cur.lastrowid
                if jumlah_barang:
                    cur.executemany(
                        """INSERT INTO detail_penjualan
                           (penjualan_id, stok_id, jumlah, nama_barang, harga_satuan)
                           VALUES (?, ?, ?, ?, ?)""",
                        [
                            (
                                penjualan_id,
                                barang_id,
                                jumlah,
                                barang_snapshot[barang_id]["nama_barang"],
                                (
                                    harga_item
                                    if harga_item is not None
                                    else barang_snapshot[barang_id]["harga_jual"]
                                ),
                            )
                            for barang_id, jumlah, harga_item in baris_barang
                        ]
                    )
            conn.commit()
            if transaksi.jenis == "Pemasukan" and total_tagihan is not None:
                return {"pemasukan": pemasukan, "utang": utang}
            return transaksi.to_dict()

    def get_utang(self) -> list:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT t.id, t.tanggal, t.jenis, t.keterangan, t.jumlah, t.status_lunas,
                       COALESCE(SUM(p.jumlah), 0) AS jumlah_dicicil,
                       (SELECT s.nomor_whatsapp FROM penjualan s
                        WHERE s.transaksi_utang_id = t.id LIMIT 1) AS nomor_whatsapp,
                       EXISTS(
                           SELECT 1 FROM penjualan s
                           WHERE s.transaksi_utang_id = t.id
                             AND s.nomor_struk IS NOT NULL
                             AND s.nama_pelanggan IS NOT NULL
                             AND s.total_tagihan IS NOT NULL
                             AND s.uang_diterima IS NOT NULL
                       ) AS has_struk
                FROM transaksi t
                LEFT JOIN pembayaran_utang p ON p.transaksi_id = t.id
                WHERE t.jenis = 'Utang'
                GROUP BY t.id, t.tanggal, t.jenis, t.keterangan, t.jumlah, t.status_lunas
                ORDER BY t.id ASC
            """)
            debts = []
            for row in cur.fetchall():
                total = row["jumlah"]
                dicicil = total if row["status_lunas"] else row["jumlah_dicicil"]
                sisa = max(0, total - dicicil)
                transaksi = Transaksi(
                    tanggal=row["tanggal"],
                    jenis=row["jenis"],
                    keterangan=row["keterangan"],
                    jumlah=total,
                    status_lunas=bool(row["status_lunas"]) or sisa == 0,
                    entity_id=row["id"]
                ).to_dict()
                transaksi.update({
                    "total": total,
                    "dicicil": dicicil,
                    "sisa": sisa,
                    "has_struk": bool(row["has_struk"]),
                    "nomor_whatsapp": row["nomor_whatsapp"]
                })
                debts.append(transaksi)
            return debts

    def bayar_utang(self, transaksi_id: int, jumlah: int, tanggal: str) -> dict:
        if isinstance(jumlah, bool) or not isinstance(jumlah, int) or jumlah <= 0:
            raise ValueError("Jumlah cicilan harus lebih dari 0.")
        if not isinstance(tanggal, str) or not tanggal.strip():
            raise ValueError("Tanggal pembayaran wajib diisi.")

        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            cur.execute(
                "SELECT jumlah, status_lunas, keterangan FROM transaksi WHERE id = ? AND jenis = 'Utang'",
                (transaksi_id,)
            )
            utang = cur.fetchone()
            if not utang:
                raise ValueError("Utang tidak ditemukan.")

            total = utang["jumlah"]
            cur.execute(
                "SELECT COALESCE(SUM(jumlah), 0) FROM pembayaran_utang WHERE transaksi_id = ?",
                (transaksi_id,)
            )
            jumlah_dicicil = cur.fetchone()[0]
            if utang["status_lunas"]:
                jumlah_dicicil = total
            sisa = max(0, total - jumlah_dicicil)
            if jumlah > sisa:
                raise ValueError("Jumlah cicilan tidak boleh melebihi sisa utang.")

            tanggal = tanggal.strip()
            cur.execute(
                """INSERT INTO transaksi (tanggal, tanggal_iso, jenis, keterangan, jumlah, status_lunas)
                   VALUES (?, ?, 'Pemasukan', ?, ?, 1)""",
                (tanggal, normalize_transaction_date(tanggal),
                 f"Cicilan utang - {utang['keterangan']}", jumlah)
            )
            transaksi_pemasukan_id = cur.lastrowid
            cur.execute(
                """INSERT INTO pembayaran_utang
                   (transaksi_id, tanggal, jumlah, transaksi_pemasukan_id)
                   VALUES (?, ?, ?, ?)""",
                (transaksi_id, tanggal, jumlah, transaksi_pemasukan_id)
            )
            pembayaran_id = cur.lastrowid
            sisa -= jumlah
            status_lunas = sisa == 0
            if status_lunas:
                cur.execute(
                    "UPDATE transaksi SET status_lunas = 1 WHERE id = ? AND jenis = 'Utang'",
                    (transaksi_id,)
                )
            pembayaran = {
                "id": pembayaran_id,
                "transaksi_id": transaksi_id,
                "tanggal": tanggal,
                "jumlah": jumlah,
                "sisa": sisa,
                "status_lunas": status_lunas
            }
            conn.commit()
            return pembayaran

    def get_riwayat_pembayaran_utang(self, transaksi_id: int) -> list:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT id FROM transaksi WHERE id = ? AND jenis = 'Utang'",
                (transaksi_id,)
            )
            if not cur.fetchone():
                raise ValueError("Utang tidak ditemukan.")
            cur.execute(
                """SELECT id, transaksi_id, tanggal, jumlah
                   FROM pembayaran_utang WHERE transaksi_id = ? ORDER BY id ASC""",
                (transaksi_id,)
            )
            return [dict(row) for row in cur.fetchall()]

    def hapus_transaksi(self, transaksi_id: int) -> bool:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            cur.execute(
                "SELECT jenis, keterangan, tanggal_iso FROM transaksi WHERE id = ?",
                (transaksi_id,)
            )
            transaction = cur.fetchone()
            if not transaction:
                return False

            cur.execute(
                """SELECT id, transaksi_pemasukan_id, transaksi_utang_id
                   FROM penjualan
                   WHERE transaksi_pemasukan_id = ? OR transaksi_utang_id = ?""",
                (transaksi_id, transaksi_id)
            )
            sales = cur.fetchall()
            if sales:
                sale_transaction_ids = set()
                for sale in sales:
                    sale_ids = [
                        sale["transaksi_pemasukan_id"],
                        sale["transaksi_utang_id"]
                    ]
                    sale_transaction_ids.update(
                        item_id for item_id in sale_ids if item_id is not None
                    )
                    debt_id = sale["transaksi_utang_id"]
                    if debt_id is not None:
                        cur.execute(
                            "SELECT 1 FROM pembayaran_utang WHERE transaksi_id = ? LIMIT 1",
                            (debt_id,)
                        )
                        if cur.fetchone():
                            raise ValueError(
                                "Penjualan ini memiliki riwayat cicilan. Hapus cicilan "
                                "terlebih dahulu sebelum menghapus penjualan."
                            )

                    cur.execute(
                        "SELECT stok_id, jumlah FROM detail_penjualan WHERE penjualan_id = ?",
                        (sale["id"],)
                    )
                    details = cur.fetchall()
                    for detail in details:
                        cur.execute(
                            "SELECT 1 FROM stok_barang WHERE id = ?",
                            (detail["stok_id"],)
                        )
                        if not cur.fetchone():
                            raise ValueError(
                                "Barang stok terkait sudah tidak tersedia. "
                                "Penjualan tidak dapat dihapus dengan aman."
                            )

                    for detail in details:
                        cur.execute(
                            """UPDATE stok_barang
                               SET stok = stok + ?,
                                   stok_terjual = MAX(0, stok_terjual - ?)
                               WHERE id = ?""",
                            (detail["jumlah"], detail["jumlah"], detail["stok_id"])
                        )
                    cur.execute("DELETE FROM detail_penjualan WHERE penjualan_id = ?", (sale["id"],))
                    cur.execute("DELETE FROM penjualan WHERE id = ?", (sale["id"],))

                for related_id in sale_transaction_ids:
                    cur.execute("DELETE FROM transaksi WHERE id = ?", (related_id,))
                conn.commit()
                return True

            if transaction["jenis"] == "Pengeluaran":
                cur.execute(
                    "SELECT 1 FROM daftar_belanja WHERE transaksi_id = ? LIMIT 1",
                    (transaksi_id,)
                )
                if cur.fetchone():
                    raise ValueError(
                        "Pengeluaran ini terhubung ke pembelian daftar belanja. "
                        "Batalkan pembelian dari halaman Daftar Belanja."
                    )

            if transaction["jenis"] == "Utang":
                cur.execute(
                    "SELECT 1 FROM pembayaran_utang WHERE transaksi_id = ? LIMIT 1",
                    (transaksi_id,)
                )
                if cur.fetchone():
                    raise ValueError(
                        "Utang ini memiliki riwayat cicilan dan tidak dapat dihapus."
                    )
                cur.execute(
                    """SELECT keterangan FROM transaksi
                       WHERE jenis = 'Pemasukan' AND tanggal_iso = ?""",
                    (transaction["tanggal_iso"],)
                )
                for sale_row in cur.fetchall():
                    if self._is_legacy_sale_description(
                        sale_row["keterangan"], transaction["keterangan"]
                    ):
                        raise ValueError(
                            "Utang ini kemungkinan bagian dari penjualan lama yang "
                            "belum memiliki tautan transaksi. Penghapusan otomatis diblokir."
                        )

            if (
                transaction["jenis"] == "Pemasukan"
                and transaction["keterangan"].startswith("Cicilan utang - ")
            ):
                cur.execute(
                    """SELECT 1 FROM pembayaran_utang
                       WHERE transaksi_pemasukan_id = ? LIMIT 1""",
                    (transaksi_id,)
                )
                if not cur.fetchone():
                    raise ValueError(
                        "Riwayat cicilan lama tidak memiliki tautan transaksi. "
                        "Pemasukan ini tidak dapat dihapus dengan aman."
                    )

            if (
                transaction["jenis"] == "Pemasukan"
                and self._is_legacy_sale_description(transaction["keterangan"])
            ):
                raise ValueError(
                    "Penjualan lama belum memiliki tautan stok yang aman. "
                    "Penghapusan otomatis diblokir."
                )

            cur.execute(
                """SELECT id, transaksi_id FROM pembayaran_utang
                   WHERE transaksi_pemasukan_id = ?""",
                (transaksi_id,)
            )
            linked_payments = cur.fetchall()
            affected_debts = {payment["transaksi_id"] for payment in linked_payments}
            cur.execute(
                "DELETE FROM pembayaran_utang WHERE transaksi_pemasukan_id = ?",
                (transaksi_id,)
            )
            for debt_id in affected_debts:
                cur.execute("SELECT jumlah FROM transaksi WHERE id = ? AND jenis = 'Utang'", (debt_id,))
                debt = cur.fetchone()
                if debt:
                    cur.execute(
                        "SELECT COALESCE(SUM(jumlah), 0) FROM pembayaran_utang WHERE transaksi_id = ?",
                        (debt_id,)
                    )
                    paid = cur.fetchone()[0]
                    cur.execute(
                        "UPDATE transaksi SET status_lunas = ? WHERE id = ?",
                        (int(paid >= debt["jumlah"]), debt_id)
                    )

            cur.execute("DELETE FROM transaksi WHERE id = ?", (transaksi_id,))
            conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _is_legacy_sale_description(description: str, customer: str = None) -> bool:
        if not description:
            return False
        parts = re.split(r"\s*(?:—|–|\uFFFD|â€”)\s*", description, maxsplit=1)
        if len(parts) != 2 or (customer is not None and parts[0] != customer):
            return False
        return bool(re.search(r"\sx\d+(?=\s*(?:,|$))", parts[1], re.IGNORECASE))

    def get_grafik_data(self, periode: str = "7 Hari Terakhir") -> list:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            days = 30 if periode == "30 Hari Terakhir" else 7
            today = date.today()
            first_day = today - timedelta(days=days - 1)
            cur.execute(
                """SELECT tanggal_iso, jenis, SUM(jumlah) AS jumlah
                   FROM transaksi
                   WHERE tanggal_iso BETWEEN ? AND ?
                     AND jenis IN ('Pemasukan', 'Pengeluaran')
                   GROUP BY tanggal_iso, jenis""",
                (first_day.isoformat(), today.isoformat())
            )
            totals = {
                (row["tanggal_iso"], row["jenis"]): row["jumlah"]
                for row in cur.fetchall()
            }
            return [
                {
                    "label_tanggal": (first_day + timedelta(days=offset)).strftime("%d/%m"),
                    "pemasukan": totals.get(
                        ((first_day + timedelta(days=offset)).isoformat(), "Pemasukan"), 0
                    ),
                    "pengeluaran": totals.get(
                        ((first_day + timedelta(days=offset)).isoformat(), "Pengeluaran"), 0
                    ),
                }
                for offset in range(days)
            ]

    def get_all_stok(self, search_query: str = None) -> list:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            if search_query:
                cur.execute(
                    "SELECT * FROM stok_barang WHERE nama_barang LIKE ? OR kode_barang LIKE ? OR kategori LIKE ?",
                    (f"%{search_query}%", f"%{search_query}%", f"%{search_query}%")
                )
            else:
                cur.execute("SELECT * FROM stok_barang ORDER BY id ASC")
            rows = cur.fetchall()
            return [
                BarangStok(
                    r["kode_barang"], r["nama_barang"], r["kategori"],
                    r["stok"], r["stok_minimum"], r["harga_beli"], r["harga_jual"],
                    r["id"], r["stok_terjual"]
                ).to_dict()
                for r in rows
            ]

    def tambah_stok(self, barang: BarangStok) -> dict:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM stok_barang WHERE kode_barang = ?", (barang.kode_barang,))
            if cur.fetchone():
                raise ValueError("Kode barang sudah digunakan.")
            try:
                cur.execute(
                    """INSERT INTO stok_barang (kode_barang, nama_barang, kategori, stok, stok_minimum, harga_beli, harga_jual)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (barang.kode_barang, barang.nama_barang, barang.kategori, barang.stok, barang.stok_minimum, barang.harga_beli, barang.harga_jual)
                )
            except sqlite3.IntegrityError as error:
                if "UNIQUE constraint failed: stok_barang.kode_barang" in str(error):
                    raise ValueError("Kode barang sudah digunakan.") from error
                raise
            conn.commit()
            barang._id = cur.lastrowid
            return barang.to_dict()

    def ubah_stok(self, stok_id: int, barang: BarangStok) -> dict:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT stok_terjual FROM stok_barang WHERE id = ?", (stok_id,))
            existing_stock = cur.fetchone()
            if not existing_stock:
                return None
            cur.execute(
                "SELECT 1 FROM stok_barang WHERE kode_barang = ? AND id != ?",
                (barang.kode_barang, stok_id)
            )
            if cur.fetchone():
                raise ValueError("Kode barang sudah digunakan.")
            try:
                cur.execute(
                    """UPDATE stok_barang
                       SET kode_barang = ?, nama_barang = ?, kategori = ?, stok = ?,
                           stok_minimum = ?, harga_beli = ?, harga_jual = ?
                       WHERE id = ?""",
                    (barang.kode_barang, barang.nama_barang, barang.kategori, barang.stok,
                     barang.stok_minimum, barang.harga_beli, barang.harga_jual, stok_id)
                )
            except sqlite3.IntegrityError as error:
                if "UNIQUE constraint failed: stok_barang.kode_barang" in str(error):
                    raise ValueError("Kode barang sudah digunakan.") from error
                raise
            if cur.rowcount == 0:
                return None
            conn.commit()
            barang._id = stok_id
            barang.stok_terjual = existing_stock["stok_terjual"]
            return barang.to_dict()

    def hapus_stok(self, stok_id: int) -> bool:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT stok_terjual FROM stok_barang WHERE id = ?",
                (stok_id,)
            )
            stock = cur.fetchone()
            if not stock:
                return False
            cur.execute(
                "SELECT 1 FROM detail_penjualan WHERE stok_id = ? LIMIT 1",
                (stok_id,)
            )
            if stock["stok_terjual"] > 0 or cur.fetchone():
                raise ValueError(
                    "Barang ini memiliki riwayat penjualan dan tidak dapat dihapus."
                )
            cur.execute("DELETE FROM stok_barang WHERE id = ?", (stok_id,))
            conn.commit()
            return cur.rowcount > 0

    def tambah_jumlah_stok(self, stok_id: int, jumlah: int) -> dict:
        if isinstance(jumlah, bool) or not isinstance(jumlah, int) or jumlah <= 0:
            raise ValueError("Jumlah harus lebih dari 0.")
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE stok_barang SET stok = stok + ? WHERE id = ?",
                (jumlah, stok_id)
            )
            if cur.rowcount == 0:
                return None
            cur.execute("SELECT * FROM stok_barang WHERE id = ?", (stok_id,))
            row = cur.fetchone()
            conn.commit()
            return BarangStok(
                row["kode_barang"], row["nama_barang"], row["kategori"],
                row["stok"], row["stok_minimum"], row["harga_beli"], row["harga_jual"],
                row["id"], row["stok_terjual"]
            ).to_dict()

    def get_all_belanja(self) -> list:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM daftar_belanja ORDER BY id ASC")
            rows = cur.fetchall()
            return [
                ItemBelanja(
                    r["nama_barang"], r["jumlah_beli"], r["satuan"],
                    r["estimasi_harga"], r["status"], r["id"]
                ).to_dict()
                for r in rows
            ]

    def tambah_belanja(self, item: ItemBelanja) -> dict:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO daftar_belanja (nama_barang, jumlah_beli, satuan, estimasi_harga, status) VALUES (?, ?, ?, ?, ?)",
                (item.nama_barang, item.jumlah_beli, item.satuan, item.estimasi_harga, item.status)
            )
            conn.commit()
            item._id = cur.lastrowid
            return item.to_dict()

    def hapus_belanja(self, item_id: int) -> bool:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT status FROM daftar_belanja WHERE id = ?", (item_id,))
            item = cur.fetchone()
            if item and item["status"] == "Sudah Dibeli":
                raise ValueError(
                    "Item sudah dibeli. Gunakan aksi Batalkan untuk mengoreksi stok dan pengeluaran."
                )
            cur.execute("DELETE FROM daftar_belanja WHERE id = ?", (item_id,))
            conn.commit()
            return cur.rowcount > 0

    def tandai_belanja_sudah_dibeli(
        self,
        item_id: int,
        harga_aktual: Optional[int] = None,
        stok_baru: Optional[dict] = None
    ) -> Optional[dict]:
        if harga_aktual is not None and (
            isinstance(harga_aktual, bool)
            or not isinstance(harga_aktual, int)
            or harga_aktual < 0
        ):
            raise ValueError("Harga aktual harus berupa bilangan bulat minimal 0.")
        if stok_baru is not None:
            if not isinstance(stok_baru, dict):
                raise ValueError("Data stok baru tidak valid.")
            for field, label in (
                ("stok_minimum", "Stok minimum"),
                ("harga_beli", "Harga beli"),
                ("harga_jual", "Harga jual")
            ):
                value = stok_baru.get(field)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"{label} harus berupa bilangan bulat minimal 0.")

        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            cur.execute(
                """SELECT nama_barang, jumlah_beli, satuan, estimasi_harga, status
                   FROM daftar_belanja WHERE id = ?""",
                (item_id,)
            )
            item = cur.fetchone()
            if not item:
                return None

            if item["status"] == "Sudah Dibeli":
                return {"stok_ditambah": False, "pengeluaran_dicatat": False}

            cur.execute(
                "SELECT id, nama_barang FROM stok_barang ORDER BY id ASC"
            )
            stock_item = next(
                (
                    row for row in cur.fetchall()
                    if str(row["nama_barang"]).casefold() == str(item["nama_barang"]).casefold()
                ),
                None
            )
            stok_ditambah = False
            stok_id = None
            jumlah_stok_ditambah = 0
            if stock_item:
                cur.execute(
                    "UPDATE stok_barang SET stok = stok + ? WHERE id = ?",
                    (item["jumlah_beli"], stock_item["id"])
                )
                if cur.rowcount != 1:
                    raise RuntimeError("Penambahan stok gagal.")
                stok_ditambah = True
                stok_id = stock_item["id"]
                jumlah_stok_ditambah = item["jumlah_beli"]
            else:
                if stok_baru is None:
                    raise ValueError(
                        "Lengkapi stok minimum, harga beli, dan harga jual untuk barang baru."
                    )
                kode_barang = f"BELANJA-{item_id}"
                nomor_kode = 1
                while True:
                    cur.execute(
                        "SELECT 1 FROM stok_barang WHERE kode_barang = ?",
                        (kode_barang,)
                    )
                    if not cur.fetchone():
                        break
                    nomor_kode += 1
                    kode_barang = f"BELANJA-{item_id}-{nomor_kode}"
                cur.execute(
                    """INSERT INTO stok_barang
                       (kode_barang, nama_barang, kategori, stok, stok_minimum, harga_beli, harga_jual)
                       VALUES (?, ?, 'Suku Cadang', ?, ?, ?, ?)""",
                    (
                        kode_barang,
                        item["nama_barang"],
                        item["jumlah_beli"],
                        stok_baru["stok_minimum"],
                        stok_baru["harga_beli"],
                        stok_baru["harga_jual"]
                    )
                )
                if cur.rowcount != 1:
                    raise RuntimeError("Pembuatan stok barang baru gagal.")
                stok_ditambah = True
                stok_id = cur.lastrowid
                jumlah_stok_ditambah = item["jumlah_beli"]

            jumlah_pengeluaran = (
                item["estimasi_harga"] if harga_aktual is None else harga_aktual
            )
            pengeluaran_dicatat = jumlah_pengeluaran > 0
            transaksi_id = None
            if pengeluaran_dicatat:
                hari_ini = date.today()
                nama_bulan = (
                    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
                    "Jul", "Agu", "Sep", "Okt", "Nov", "Des"
                )[hari_ini.month - 1]
                tanggal = f"{hari_ini.day:02d} {nama_bulan} {hari_ini.year}"
                transaksi = Transaksi(
                    tanggal=tanggal,
                    jenis="Pengeluaran",
                    keterangan=(
                        f"Pembelian Suku Cadang - {item['nama_barang']} "
                        f"x{item['jumlah_beli']} {item['satuan']}"
                    ),
                    jumlah=jumlah_pengeluaran,
                    status_lunas=1
                )
                cur.execute(
                    """INSERT INTO transaksi
                       (tanggal, tanggal_iso, jenis, keterangan, jumlah, status_lunas)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        transaksi.tanggal,
                        hari_ini.isoformat(),
                        transaksi.jenis,
                        transaksi.keterangan,
                        transaksi.jumlah,
                        transaksi.status_lunas
                    )
                )
                transaksi_id = cur.lastrowid

            cur.execute(
                """UPDATE daftar_belanja
                   SET status = 'Sudah Dibeli', transaksi_id = ?, stok_id = ?,
                       stok_ditambah = ?
                   WHERE id = ?""",
                (transaksi_id, stok_id, jumlah_stok_ditambah, item_id)
            )
            if cur.rowcount != 1:
                raise RuntimeError("Status item belanja gagal diperbarui.")

            conn.commit()
            return {
                "stok_ditambah": stok_ditambah,
                "pengeluaran_dicatat": pengeluaran_dicatat
            }

    def batalkan_belanja(self, item_id: int) -> Optional[dict]:
        with self.db.get_connection() as conn:
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            cur.execute(
                """SELECT status, transaksi_id, stok_id, stok_ditambah
                   FROM daftar_belanja WHERE id = ?""",
                (item_id,)
            )
            item = cur.fetchone()
            if not item:
                return None
            if item["status"] != "Sudah Dibeli":
                raise ValueError("Item ini belum ditandai sudah dibeli.")
            if item["transaksi_id"] is None and item["stok_id"] is None:
                raise ValueError(
                    "Pembelian ini dicatat sebelum fitur batal tersedia. "
                    "Koreksi stok dan pengeluaran secara manual."
                )

            stok_dikurangi = False
            jumlah_stok_ditambah = item["stok_ditambah"] or 0
            if jumlah_stok_ditambah > 0 and item["stok_id"] is not None:
                cur.execute(
                    "SELECT stok FROM stok_barang WHERE id = ?",
                    (item["stok_id"],)
                )
                stock_item = cur.fetchone()
                if stock_item:
                    if stock_item["stok"] < jumlah_stok_ditambah:
                        raise ValueError(
                            "Stok saat ini lebih kecil dari jumlah yang ditambahkan, "
                            "pembelian tidak bisa dibatalkan."
                        )
                    cur.execute(
                        """UPDATE stok_barang SET stok = stok - ?
                           WHERE id = ? AND stok >= ?""",
                        (
                            jumlah_stok_ditambah,
                            item["stok_id"],
                            jumlah_stok_ditambah
                        )
                    )
                    if cur.rowcount != 1:
                        raise RuntimeError("Stok barang gagal dikoreksi.")
                    stok_dikurangi = True

            pengeluaran_dihapus = False
            if item["transaksi_id"] is not None:
                cur.execute(
                    "DELETE FROM transaksi WHERE id = ?",
                    (item["transaksi_id"],)
                )
                pengeluaran_dihapus = cur.rowcount > 0

            cur.execute(
                """UPDATE daftar_belanja
                   SET status = 'Perlu Dibeli', transaksi_id = NULL,
                       stok_id = NULL, stok_ditambah = 0
                   WHERE id = ?""",
                (item_id,)
            )
            if cur.rowcount != 1:
                raise RuntimeError("Status pembelian gagal dibatalkan.")
            conn.commit()
            return {
                "stok_dikurangi": stok_dikurangi,
                "pengeluaran_dihapus": pengeluaran_dihapus
            }

    @staticmethod
    def _validasi_data_pengingat(data: dict) -> dict:
        if not isinstance(data, dict):
            raise ValueError("Data pengingat tidak valid.")

        nama_pelanggan = data.get("nama_pelanggan")
        if not isinstance(nama_pelanggan, str) or not nama_pelanggan.strip():
            raise ValueError("Nama pelanggan wajib diisi.")
        nama_pelanggan = nama_pelanggan.strip()
        if len(nama_pelanggan) > 100:
            raise ValueError("Nama pelanggan maksimal 100 karakter.")

        nomor_whatsapp = normalize_whatsapp_number(data.get("nomor_whatsapp"))
        if not nomor_whatsapp:
            raise ValueError("Nomor WhatsApp wajib diisi.")

        try:
            tanggal_estimasi = normalize_transaction_date(data.get("tanggal_estimasi"))
        except ValueError as error:
            raise ValueError("Tanggal estimasi wajib berupa tanggal yang valid.") from error

        tujuan = data.get("tujuan")
        if tujuan not in {"servis", "ganti_oli", "ganti_kampas_rem", "tune_up", "lainnya"}:
            raise ValueError("Tujuan pengingat tidak valid.")

        detail = data.get("detail", "")
        if not isinstance(detail, str):
            raise ValueError("Detail pengingat harus berupa teks.")
        detail = detail.strip()
        if len(detail) > 120:
            raise ValueError("Detail pengingat maksimal 120 karakter.")

        return {
            "nama_pelanggan": nama_pelanggan,
            "nomor_whatsapp": nomor_whatsapp,
            "tanggal_estimasi": tanggal_estimasi,
            "tujuan": tujuan,
            "detail": detail,
        }

    def get_pengingat_pelanggan(self) -> list:
        with self.db.get_connection() as conn:
            rows = conn.execute(
                """SELECT id, nama_pelanggan, nomor_whatsapp, tanggal_estimasi,
                          tujuan, detail, status
                   FROM pengingat_pelanggan
                   ORDER BY CASE status WHEN 'Aktif' THEN 0 ELSE 1 END,
                            tanggal_estimasi, id DESC"""
            ).fetchall()
            return [dict(row) for row in rows]

    def tambah_pengingat_pelanggan(self, data: dict) -> dict:
        values = self._validasi_data_pengingat(data)
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO pengingat_pelanggan
                   (nama_pelanggan, nomor_whatsapp, tanggal_estimasi, tujuan, detail)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    values["nama_pelanggan"],
                    values["nomor_whatsapp"],
                    values["tanggal_estimasi"],
                    values["tujuan"],
                    values["detail"],
                )
            )
            row = conn.execute(
                """SELECT id, nama_pelanggan, nomor_whatsapp, tanggal_estimasi,
                          tujuan, detail, status
                   FROM pengingat_pelanggan WHERE id = ?""",
                (cursor.lastrowid,)
            ).fetchone()
            return dict(row)

    def ubah_pengingat_pelanggan(self, pengingat_id: int, data: dict) -> Optional[dict]:
        values = self._validasi_data_pengingat(data)
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                """UPDATE pengingat_pelanggan
                   SET nama_pelanggan = ?, nomor_whatsapp = ?, tanggal_estimasi = ?,
                       tujuan = ?, detail = ?
                   WHERE id = ?""",
                (
                    values["nama_pelanggan"],
                    values["nomor_whatsapp"],
                    values["tanggal_estimasi"],
                    values["tujuan"],
                    values["detail"],
                    pengingat_id,
                )
            )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                """SELECT id, nama_pelanggan, nomor_whatsapp, tanggal_estimasi,
                          tujuan, detail, status
                   FROM pengingat_pelanggan WHERE id = ?""",
                (pengingat_id,)
            ).fetchone()
            return dict(row)

    def tandai_pengingat_selesai(self, pengingat_id: int) -> bool:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "UPDATE pengingat_pelanggan SET status = 'Selesai' WHERE id = ?",
                (pengingat_id,)
            )
            return cursor.rowcount > 0

    def hapus_pengingat_pelanggan(self, pengingat_id: int) -> bool:
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                "DELETE FROM pengingat_pelanggan WHERE id = ?",
                (pengingat_id,)
            )
            return cursor.rowcount > 0