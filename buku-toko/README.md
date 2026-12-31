# BukuToko

## Tentang aplikasi

BukuToko adalah aplikasi web untuk membantu pencatatan dan pengelolaan operasional bengkel motor. Aplikasi ini menyediakan dashboard ringkasan, pencatatan pemasukan dan pengeluaran, pengelolaan utang serta cicilannya, pengingat jadwal servis pelanggan dengan templat pesan WhatsApp, pengingat tagihan pelanggan melalui WhatsApp (dengan nomor opsional pada pemasukan), manajemen stok suku cadang, daftar belanja, pengaturan informasi toko, dan pembuatan struk penjualan maupun cicilan dengan catatan rekomendasi opsional. Pesan pengingat jadwal dibuka di WhatsApp untuk ditinjau dan dikirim oleh pemilik bengkel.

Aplikasi dibuat dengan Python dan Flask. Data disimpan secara lokal menggunakan SQLite pada `database/bukutoko.db`.

## Menjalankan aplikasi

Pastikan Python dan `pip` sudah terpasang, lalu jalankan perintah berikut dari folder proyek.

Di Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Jika PowerShell menolak aktivasi virtual environment, Anda dapat langsung menjalankan executable-nya:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Buka `http://127.0.0.1:5000` di browser. Database dan tabel akan disiapkan oleh aplikasi saat dijalankan.

Untuk menjalankan pengujian:

```powershell
python -m unittest discover -s tests
```

## Susunan kode

```text
.
├── app.py                         # Aplikasi Flask, route halaman dan API
├── requirements.txt               # Dependensi Python
├── database/
│   ├── __init__.py
│   ├── db_manager.py              # Koneksi, inisialisasi, dan skema SQLite
│   └── bukutoko.db                # File database lokal
├── models/
│   ├── __init__.py
│   ├── entities.py                # Model entitas transaksi, stok, dan belanja
│   └── bengkel_service.py         # Logika bisnis dan akses data aplikasi
├── templates/
│   ├── index.html                 # Halaman utama aplikasi
│   └── struk.html                 # Tampilan struk untuk dicetak
├── static/
│   ├── css/style.css              # Gaya antarmuka
│   ├── js/app.js                  # Interaksi browser dan komunikasi API
│   └── images/                    # Logo dan ilustrasi antarmuka
└── tests/
    └── test_transaction_integrity.py # Pengujian API dan integritas transaksi
```

Alur umumnya: antarmuka di `templates/` dan `static/` mengirim permintaan ke route di `app.py`. Route meneruskan operasi bisnis ke `BengkelManager` di `models/bengkel_service.py`. Service menggunakan model entitas dari `models/entities.py` dan pengelola database dari `database/db_manager.py` untuk membaca atau menyimpan data SQLite.

## Konsep PBO yang digunakan

- **Abstraksi** — `BaseEntity` di `models/entities.py` adalah kelas abstrak (`ABC`). Kelas ini menetapkan antarmuka `to_dict()` sebagai operasi yang harus disediakan entitas turunannya.
- **Pewarisan** — `Transaksi`, `BarangStok`, dan `ItemBelanja` mewarisi `BaseEntity`, sehingga menggunakan identitas (`id`) dan formatter rupiah yang disediakan kelas dasar.
- **Enkapsulasi** — `BaseEntity` menyimpan id pada atribut `_id`; `Transaksi` menyimpan data pada atribut berawalan garis bawah dan menyediakan akses melalui `@property`. Ini mengikuti konvensi atribut nonpublik Python.
- **Polimorfisme** — ketiga kelas turunan mengimplementasikan `to_dict()` masing-masing sesuai data entitasnya. `BengkelManager` menggunakan hasil `to_dict()` untuk mengubah objek transaksi, stok, atau item belanja menjadi data yang dapat dikirim melalui API.
- **Kolaborasi objek** — `BukuTokoApp` membuat dan menggunakan `DatabaseManager` serta `BengkelManager`. Service menerima pengelola database melalui konstruktor sehingga logika bisnis dan akses database memiliki tanggung jawab terpisah.
