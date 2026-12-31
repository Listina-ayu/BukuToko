from abc import ABC, abstractmethod


class BaseEntity(ABC):
    """Abstract Base Class untuk seluruh entitas di BukuToko."""

    def __init__(self, entity_id=None):
        self._id = entity_id

    @property
    def id(self):
        return self._id

    @abstractmethod
    def to_dict(self):
        pass

    @staticmethod
    def format_rupiah(nominal: int) -> str:
        return f"Rp {nominal:,.0f}".replace(",", ".")


class Transaksi(BaseEntity):
    """Model PBO merepresentasikan Transaksi Keuangan Bengkel."""

    def __init__(self, tanggal: str, jenis: str, keterangan: str, jumlah: int, status_lunas: int = 1, entity_id=None):
        super().__init__(entity_id)
        self._tanggal = tanggal
        self._jenis = jenis
        self._keterangan = keterangan
        self._jumlah = int(jumlah)
        self._status_lunas = int(status_lunas)

    @property
    def tanggal(self):
        return self._tanggal

    @property
    def jenis(self):
        return self._jenis

    @property
    def keterangan(self):
        return self._keterangan

    @property
    def jumlah(self):
        return self._jumlah

    @property
    def status_lunas(self):
        return self._status_lunas

    def to_dict(self):
        return {
            "id": self._id,
            "tanggal": self._tanggal,
            "jenis": self._jenis,
            "keterangan": self._keterangan,
            "jumlah": self._jumlah,
            "jumlah_formatted": self.format_rupiah(self._jumlah),
            "status_lunas": bool(self._status_lunas)
        }


class BarangStok(BaseEntity):
    """Model PBO merepresentasikan Barang & Suku Cadang di Gudang Bengkel."""

    def __init__(self, kode_barang: str, nama_barang: str, kategori: str, stok: int, stok_minimum: int, harga_beli: int, harga_jual: int, entity_id=None, stok_terjual: int = 0):
        super().__init__(entity_id)
        self.kode_barang = kode_barang
        self.nama_barang = nama_barang
        self.kategori = kategori
        self.stok = int(stok)
        self.stok_terjual = int(stok_terjual)
        self.stok_minimum = int(stok_minimum)
        self.harga_beli = int(harga_beli)
        self.harga_jual = int(harga_jual)

    def cek_status_stok(self) -> str:
        if self.stok == 0:
            return "Habis"
        elif self.stok <= self.stok_minimum:
            return "Menipis"
        return "Aman"

    def to_dict(self):
        return {
            "id": self._id,
            "kode_barang": self.kode_barang,
            "nama_barang": self.nama_barang,
            "kategori": self.kategori,
            "stok": self.stok,
            "stok_terjual": self.stok_terjual,
            "stok_minimum": self.stok_minimum,
            "harga_beli": self.harga_beli,
            "harga_jual": self.harga_jual,
            "harga_jual_formatted": self.format_rupiah(self.harga_jual),
            "status_stok": self.cek_status_stok()
        }


class ItemBelanja(BaseEntity):
    """Model PBO merepresentasikan Item dalam Daftar Belanja Kulakan Bengkel."""

    def __init__(self, nama_barang: str, jumlah_beli: int, satuan: str, estimasi_harga: int, status: str = "Perlu Dibeli", entity_id=None):
        super().__init__(entity_id)
        self.nama_barang = nama_barang
        self.jumlah_beli = int(jumlah_beli)
        self.satuan = satuan
        self.estimasi_harga = int(estimasi_harga)
        self.status = status

    def to_dict(self):
        return {
            "id": self._id,
            "nama_barang": self.nama_barang,
            "jumlah_beli": self.jumlah_beli,
            "satuan": self.satuan,
            "estimasi_harga": self.estimasi_harga,
            "estimasi_formatted": self.format_rupiah(self.estimasi_harga),
            "status": self.status
        }