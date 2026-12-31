from datetime import date
from flask import Flask, render_template, request, jsonify
from database.db_manager import DatabaseManager
from models.bengkel_service import BengkelManager, normalize_transaction_date
from models.entities import Transaksi, BarangStok, ItemBelanja


def required_text(payload: dict, field: str, label: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} wajib diisi.")
    return value.strip()


def required_integer(payload: dict, field: str, label: str, minimum: int = 0) -> int:
    value = payload.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"{label} harus berupa bilangan bulat.")
    try:
        value = int(value)
    except ValueError:
        raise ValueError(f"{label} harus berupa bilangan bulat.")
    if value < minimum:
        raise ValueError(f"{label} minimal {minimum}.")
    return value


def format_receipt_date(value: str) -> str:
    try:
        receipt_date = date.fromisoformat(normalize_transaction_date(value))
    except ValueError:
        return value

    month_names = (
        "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
        "Jul", "Agu", "Sep", "Okt", "Nov", "Des"
    )
    return f"{receipt_date.day:02d} {month_names[receipt_date.month - 1]} {receipt_date.year}"


class BukuTokoApp:
    """Kelas Utama Aplikasi Web BukuToko berbasis PBO."""

    def __init__(self, db_path="database/bukutoko.db"):
        self.app = Flask(__name__)
        self.db_manager = DatabaseManager(db_path)
        self.bengkel_service = BengkelManager(self.db_manager)
        self.register_routes()

    def register_routes(self):
        self._routes_stok()
        self._routes_transaksi()
        self._routes_utang()
        self._routes_belanja()
        self._routes_pengingat()
        self._routes_struk()

    def _routes_stok(self):
        @self.app.route("/api/stok", methods=["GET", "POST"])
        def api_stok():
            if request.method == "GET":
                search = request.args.get("search")
                return jsonify(self.bengkel_service.get_all_stok(search))

            payload = request.get_json(silent=True)
            try:
                if not isinstance(payload, dict):
                    raise ValueError("Data stok tidak valid.")
                brg = BarangStok(
                    kode_barang=required_text(payload, "kode_barang", "Kode barang"),
                    nama_barang=required_text(payload, "nama_barang", "Nama barang"),
                    kategori=required_text(payload, "kategori", "Kategori"),
                    stok=required_integer(payload, "stok", "Stok"),
                    stok_minimum=required_integer(payload, "stok_minimum", "Stok minimum"),
                    harga_beli=required_integer(payload, "harga_beli", "Harga beli"),
                    harga_jual=required_integer(payload, "harga_jual", "Harga jual")
                )
                created = self.bengkel_service.tambah_stok(brg)
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify({"status": "success", "data": created}), 201

        @self.app.route("/api/stok/<int:stok_id>", methods=["PUT", "DELETE"])
        def api_ubah_hapus_stok(stok_id):
            if request.method == "DELETE":
                try:
                    deleted = self.bengkel_service.hapus_stok(stok_id)
                except ValueError as error:
                    return jsonify({"status": "error", "message": str(error)}), 409
                if not deleted:
                    return jsonify({"status": "error", "message": "Barang stok tidak ditemukan."}), 404
                return jsonify({"status": "success"})

            payload = request.get_json(silent=True)
            try:
                if not isinstance(payload, dict):
                    raise ValueError("Data stok tidak valid.")
                brg = BarangStok(
                    kode_barang=required_text(payload, "kode_barang", "Kode barang"),
                    nama_barang=required_text(payload, "nama_barang", "Nama barang"),
                    kategori=required_text(payload, "kategori", "Kategori"),
                    stok=required_integer(payload, "stok", "Stok"),
                    stok_minimum=required_integer(payload, "stok_minimum", "Stok minimum"),
                    harga_beli=required_integer(payload, "harga_beli", "Harga beli"),
                    harga_jual=required_integer(payload, "harga_jual", "Harga jual")
                )
                updated = self.bengkel_service.ubah_stok(stok_id, brg)
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            if updated is None:
                return jsonify({"status": "error", "message": "Barang stok tidak ditemukan."}), 404
            return jsonify({"status": "success", "data": updated})

        @self.app.route("/api/stok/<int:stok_id>/tambah", methods=["POST"])
        def api_tambah_jumlah_stok(stok_id):
            payload = request.get_json(silent=True)
            try:
                if not isinstance(payload, dict):
                    raise ValueError("Data penambahan stok tidak valid.")
                jumlah = required_integer(payload, "jumlah", "Jumlah", minimum=1)
                updated = self.bengkel_service.tambah_jumlah_stok(stok_id, jumlah)
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            if updated is None:
                return jsonify({"status": "error", "message": "Barang stok tidak ditemukan."}), 404
            return jsonify({"status": "success", "data": updated})

    def _routes_transaksi(self):
        @self.app.route("/")
        def index():
            return render_template("index.html")

        @self.app.route("/api/pengaturan", methods=["GET", "PUT"])
        def api_pengaturan():
            if request.method == "GET":
                return jsonify(self.bengkel_service.get_pengaturan())

            payload = request.get_json(silent=True)
            if not isinstance(payload, dict):
                return jsonify({
                    "status": "error",
                    "message": "Data pengaturan tidak valid."
                }), 400
            try:
                saved = self.bengkel_service.simpan_pengaturan(payload)
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify({"status": "success", "data": saved})

        @self.app.route("/api/dashboard", methods=["GET"])
        def api_dashboard():
            periode = request.args.get("periode", "7 Hari Terakhir")
            search = request.args.get("search", "").strip()
            summary = self.bengkel_service.get_dashboard_summary()
            transaksi = self.bengkel_service.get_recent_transactions(limit=5, search_query=search if search else None)
            grafik = self.bengkel_service.get_grafik_data(periode)
            return jsonify({
                "summary": summary,
                "transaksi": transaksi,
                "grafik": grafik
            })

        @self.app.route("/api/ringkasan-keuangan", methods=["GET"])
        def api_ringkasan_keuangan():
            periode = request.args.get("periode", "today")
            try:
                summary = self.bengkel_service.get_financial_summary(
                    periode,
                    request.args.get("mulai"),
                    request.args.get("akhir"),
                )
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify(summary)

        @self.app.route("/api/transaksi", methods=["GET", "POST"])
        def api_transaksi():
            if request.method == "GET":
                jenis = request.args.get("jenis")
                search = request.args.get("search")
                data = self.bengkel_service.get_recent_transactions(limit=100, jenis_filter=jenis, search_query=search)
                return jsonify(data)

            payload = request.get_json(silent=True)
            if not isinstance(payload, dict):
                return jsonify({"status": "error", "message": "Data transaksi tidak valid."}), 400
            try:
                jenis = payload.get("jenis")
                if jenis not in ("Pemasukan", "Pengeluaran", "Utang"):
                    raise ValueError("Jenis transaksi tidak valid.")
                jumlah_minimum = 0 if jenis == "Pemasukan" else 1
                jumlah = required_integer(payload, "jumlah", "Jumlah", minimum=jumlah_minimum)
                keterangan = required_text(payload, "keterangan", "Keterangan")
                total_tagihan = None
                nama_pelanggan = None
                nomor_whatsapp = None
                jasa_nama = None
                jasa_biaya = 0
                if jenis == "Pemasukan":
                    nama_pelanggan = payload.get("nama_pelanggan")
                    if not isinstance(nama_pelanggan, str) or not nama_pelanggan.strip():
                        raise ValueError("Nama pelanggan wajib diisi.")
                    nama_pelanggan = nama_pelanggan.strip()

                    if "total_tagihan" not in payload:
                        raise ValueError("Total tagihan wajib diisi.")
                    raw_total_tagihan = payload["total_tagihan"]
                    if isinstance(raw_total_tagihan, bool) or not isinstance(raw_total_tagihan, (int, str)):
                        raise ValueError("Total tagihan harus berupa bilangan bulat.")
                    total_tagihan = int(raw_total_tagihan)
                    if total_tagihan <= 0:
                        raise ValueError("Total tagihan harus lebih dari 0.")
                    nomor_whatsapp = payload.get("nomor_whatsapp")
                    if nomor_whatsapp is not None and not isinstance(nomor_whatsapp, str):
                        raise ValueError("Nomor WhatsApp tidak valid.")
                    jasa_nama = payload.get("jasa_nama")
                    if jasa_nama is not None and not isinstance(jasa_nama, str):
                        raise ValueError("Nama jasa tidak valid.")
                    if jasa_nama is not None:
                        jasa_nama = jasa_nama.strip() or None
                    jasa_biaya = (
                        required_integer(
                            payload, "jasa_biaya", "Biaya jasa", minimum=0
                        )
                        if payload.get("jasa_biaya") is not None
                        else 0
                    )

                if "tanggal_iso" in payload:
                    raw_tanggal_iso = payload["tanggal_iso"]
                    tanggal_iso = normalize_transaction_date(raw_tanggal_iso)
                    if tanggal_iso != raw_tanggal_iso:
                        raise ValueError("Tanggal ISO harus berformat YYYY-MM-DD.")
                    raw_tanggal = payload.get("tanggal", tanggal_iso)
                    if not isinstance(raw_tanggal, str) or not raw_tanggal.strip():
                        raise ValueError("Tanggal transaksi tidak valid.")
                    tanggal = raw_tanggal.strip()
                elif "tanggal" in payload:
                    raw_tanggal = payload["tanggal"]
                    tanggal_iso = normalize_transaction_date(raw_tanggal)
                    tanggal = raw_tanggal.strip()
                else:
                    tanggal_iso = date.today().isoformat()
                    tanggal = tanggal_iso

                status_lunas = 0 if jenis == "Utang" else 1
                trx = Transaksi(
                    tanggal=tanggal,
                    jenis=jenis,
                    keterangan=keterangan,
                    jumlah=jumlah,
                    status_lunas=status_lunas
                )
                barang_dijual = payload.get("barang", [])
                if not isinstance(barang_dijual, list):
                    raise ValueError("Daftar barang transaksi tidak valid.")
                created = self.bengkel_service.tambah_transaksi(
                    trx,
                    barang_dijual,
                    total_tagihan=total_tagihan,
                    nama_pelanggan=nama_pelanggan,
                    nomor_whatsapp=nomor_whatsapp,
                    tanggal_iso=tanggal_iso,
                    jasa_nama=jasa_nama,
                    jasa_biaya=jasa_biaya
                )
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify({"status": "success", "data": created}), 201

        @self.app.route("/api/transaksi/<int:trx_id>", methods=["DELETE"])
        def api_hapus_transaksi(trx_id):
            try:
                ok = self.bengkel_service.hapus_transaksi(trx_id)
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 409
            if not ok:
                return jsonify({"status": "error", "message": "Transaksi tidak ditemukan."}), 404
            return jsonify({"status": "success"})

    def _routes_utang(self):
        @self.app.route("/api/utang", methods=["GET"])
        def api_utang():
            return jsonify(self.bengkel_service.get_utang())

        @self.app.route("/api/utang/<int:utang_id>/bayar", methods=["POST"])
        def api_bayar_utang(utang_id):
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict):
                return jsonify({"status": "error", "message": "Data pembayaran tidak valid."}), 400
            try:
                raw_jumlah = payload.get("jumlah")
                if isinstance(raw_jumlah, bool) or not isinstance(raw_jumlah, (int, str)):
                    raise ValueError("Jumlah cicilan harus berupa bilangan bulat.")
                try:
                    jumlah = int(raw_jumlah)
                except ValueError:
                    raise ValueError("Jumlah cicilan harus berupa bilangan bulat.")
                tanggal = payload.get("tanggal")
                if not isinstance(tanggal, str) or not tanggal.strip():
                    raise ValueError("Tanggal pembayaran wajib diisi.")
                pembayaran = self.bengkel_service.bayar_utang(utang_id, jumlah, tanggal)
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify({"status": "success", "data": pembayaran}), 201

        @self.app.route("/api/utang/<int:utang_id>/riwayat", methods=["GET"])
        def api_riwayat_utang(utang_id):
            try:
                data = self.bengkel_service.get_riwayat_pembayaran_utang(utang_id)
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify(data)

    def _routes_belanja(self):
        @self.app.route("/api/belanja", methods=["GET", "POST"])
        def api_belanja():
            if request.method == "GET":
                return jsonify(self.bengkel_service.get_all_belanja())

            payload = request.get_json(silent=True)
            try:
                if not isinstance(payload, dict):
                    raise ValueError("Data belanja tidak valid.")
                item = ItemBelanja(
                    nama_barang=required_text(payload, "nama_barang", "Nama barang"),
                    jumlah_beli=required_integer(payload, "jumlah_beli", "Jumlah beli", minimum=1),
                    satuan=required_text(payload, "satuan", "Satuan"),
                    estimasi_harga=required_integer(payload, "estimasi_harga", "Estimasi harga")
                )
                created = self.bengkel_service.tambah_belanja(item)
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify({"status": "success", "data": created}), 201

        @self.app.route("/api/belanja/<int:item_id>", methods=["DELETE"])
        def api_hapus_belanja(item_id):
            try:
                deleted = self.bengkel_service.hapus_belanja(item_id)
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 409
            if not deleted:
                return jsonify({"status": "error", "message": "Item belanja tidak ditemukan."}), 404
            return jsonify({"status": "success"})

        @self.app.route("/api/belanja/<int:item_id>/beli", methods=["POST"])
        def api_beli_item(item_id):
            body = request.get_data(cache=True)
            harga_aktual = None
            stok_baru = None
            if body:
                payload = request.get_json(silent=True)
                if not isinstance(payload, dict):
                    return jsonify({
                        "status": "error",
                        "message": "Data pembelian tidak valid."
                    }), 400
                if "harga_aktual" in payload:
                    harga_aktual = payload["harga_aktual"]
                    if (
                        isinstance(harga_aktual, bool)
                        or not isinstance(harga_aktual, int)
                        or harga_aktual < 0
                    ):
                        return jsonify({
                            "status": "error",
                            "message": "Harga aktual harus berupa bilangan bulat minimal 0."
                        }), 400
                if "stok_baru" in payload:
                    data_stok = payload["stok_baru"]
                    if not isinstance(data_stok, dict):
                        return jsonify({
                            "status": "error",
                            "message": "Data stok baru tidak valid."
                        }), 400
                    try:
                        stok_baru = {
                            "stok_minimum": required_integer(
                                data_stok, "stok_minimum", "Stok minimum"
                            ),
                            "harga_beli": required_integer(
                                data_stok, "harga_beli", "Harga beli"
                            ),
                            "harga_jual": required_integer(
                                data_stok, "harga_jual", "Harga jual"
                            )
                        }
                    except (TypeError, ValueError) as error:
                        return jsonify({
                            "status": "error",
                            "message": str(error)
                        }), 400

            try:
                hasil = self.bengkel_service.tandai_belanja_sudah_dibeli(
                    item_id, harga_aktual, stok_baru
                )
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            if hasil is None:
                return jsonify({"status": "error", "message": "Item belanja tidak ditemukan."}), 404
            return jsonify({
                "status": "success",
                "status_belanja": "Sudah Dibeli",
                "stok_ditambah": hasil["stok_ditambah"],
                "pengeluaran_dicatat": hasil["pengeluaran_dicatat"]
            })

        @self.app.route("/api/belanja/<int:item_id>/batal", methods=["POST"])
        def api_batal_belanja(item_id):
            try:
                hasil = self.bengkel_service.batalkan_belanja(item_id)
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            if hasil is None:
                return jsonify({
                    "status": "error",
                    "message": "Item belanja tidak ditemukan."
                }), 404
            return jsonify({
                "status": "success",
                "stok_dikurangi": hasil["stok_dikurangi"],
                "pengeluaran_dihapus": hasil["pengeluaran_dihapus"]
            })

    def _routes_pengingat(self):
        @self.app.route("/api/pengingat", methods=["GET", "POST"])
        def api_pengingat():
            if request.method == "GET":
                return jsonify(self.bengkel_service.get_pengingat_pelanggan())

            payload = request.get_json(silent=True)
            try:
                created = self.bengkel_service.tambah_pengingat_pelanggan(payload)
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            return jsonify({"status": "success", "data": created}), 201

        @self.app.route(
            "/api/pengingat/<int:pengingat_id>",
            methods=["PUT", "DELETE"]
        )
        def api_ubah_hapus_pengingat(pengingat_id):
            if request.method == "DELETE":
                deleted = self.bengkel_service.hapus_pengingat_pelanggan(pengingat_id)
                if not deleted:
                    return jsonify({
                        "status": "error",
                        "message": "Pengingat pelanggan tidak ditemukan."
                    }), 404
                return jsonify({"status": "success"})

            payload = request.get_json(silent=True)
            try:
                updated = self.bengkel_service.ubah_pengingat_pelanggan(
                    pengingat_id, payload
                )
            except (TypeError, ValueError) as error:
                return jsonify({"status": "error", "message": str(error)}), 400
            if updated is None:
                return jsonify({
                    "status": "error",
                    "message": "Pengingat pelanggan tidak ditemukan."
                }), 404
            return jsonify({"status": "success", "data": updated})

        @self.app.route(
            "/api/pengingat/<int:pengingat_id>/selesai",
            methods=["POST"]
        )
        def api_selesaikan_pengingat(pengingat_id):
            updated = self.bengkel_service.tandai_pengingat_selesai(pengingat_id)
            if not updated:
                return jsonify({
                    "status": "error",
                    "message": "Pengingat pelanggan tidak ditemukan."
                }), 404
            return jsonify({"status": "success"})

    def _routes_struk(self):
        @self.app.route("/api/struk/penjualan/<int:id_transaksi>", methods=["GET"])
        def api_struk_penjualan(id_transaksi):
            try:
                struk = self.bengkel_service.get_struk_penjualan(id_transaksi)
            except ValueError as error:
                return jsonify({"status": "error", "message": str(error)}), 409
            if struk is None:
                return jsonify({
                    "status": "error",
                    "message": "Transaksi tidak ditemukan."
                }), 404
            return jsonify(struk)

        @self.app.route("/api/struk/cicilan/<int:id_pembayaran>", methods=["GET"])
        def api_struk_cicilan(id_pembayaran):
            struk = self.bengkel_service.get_struk_cicilan(id_pembayaran)
            if struk is None:
                return jsonify({
                    "status": "error",
                    "message": "Pembayaran cicilan tidak ditemukan."
                }), 404
            return jsonify(struk)

        @self.app.route("/struk/penjualan/<int:id_transaksi>")
        def struk_penjualan(id_transaksi):
            try:
                struk = self.bengkel_service.get_struk_penjualan(id_transaksi)
            except ValueError as error:
                return render_template(
                    "struk.html", error_message=str(error)
                ), 409
            if struk is None:
                return render_template(
                    "struk.html", error_message="Transaksi tidak ditemukan."
                ), 404
            return render_template(
                "struk.html",
                struk=struk,
                jenis="penjualan",
                nomor_struk=struk["nomor_struk"],
                tanggal_struk=format_receipt_date(struk["tanggal"]),
                lebar_kertas_mm=struk["toko"]["lebar_kertas_mm"],
            )

        @self.app.route("/struk/cicilan/<int:id_pembayaran>")
        def struk_cicilan(id_pembayaran):
            struk = self.bengkel_service.get_struk_cicilan(id_pembayaran)
            if struk is None:
                return render_template(
                    "struk.html",
                    error_message="Pembayaran cicilan tidak ditemukan."
                ), 404
            return render_template(
                "struk.html",
                struk=struk,
                jenis="cicilan",
                nomor_struk=f"CICILAN-{id_pembayaran}",
                tanggal_struk=format_receipt_date(struk["tanggal"]),
                lebar_kertas_mm=struk["toko"]["lebar_kertas_mm"],
            )

    def run(self, host="127.0.0.1", port=5000, debug=False):
        self.app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    server = BukuTokoApp()
    server.run()