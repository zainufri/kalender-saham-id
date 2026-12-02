# Kalender Saham ID

Kalender corporate action saham Indonesia dalam format `.ics`, bisa dilanggani dari Google Calendar, Apple Kalender, atau Outlook. Data diambil dari [Kalender KSEI](https://web.ksei.co.id/ksei-calendar) dan diperbarui otomatis tiap 12 jam lewat GitHub Actions.

> **Penting:** ini proyek pribadi, bukan produk resmi KSEI atau BEI. Data bisa salah, terlambat, atau berubah. Selalu cek keterbukaan informasi resmi BEI/KSEI sebelum mengambil keputusan investasi. Bukan saran investasi.

## Berlangganan

Halaman indeks: https://zainufri.github.io/kalender-saham-id/

| Kalender | Isi | Tautan |
|---|---|---|
| Saham (semua jenis tanggal) | Dividen, HMETD/right, tender offer, jadwal RUPS, dan lainnya, khusus saham | https://zainufri.github.io/kalender-saham-id/corporate-action-id-saham.ics |
| Saham, Cum Date | Hanya Cum Date | https://zainufri.github.io/kalender-saham-id/corporate-action-id-saham-cum.ics |
| Saham, Record Date | Hanya Record Date | https://zainufri.github.io/kalender-saham-id/corporate-action-id-saham-rec.ics |
| Saham, Effective Date | Hanya Effective Date dan tanggal RUPS | https://zainufri.github.io/kalender-saham-id/corporate-action-id-saham-eff.ics |
| RUPS / RUPST / RUPSLB | Jam, tempat, dan agenda rapat dari PDF Panggilan dan Pemberitahuan | https://zainufri.github.io/kalender-saham-id/corporate-action-id-rups.ics |
| Waran terstruktur | Call/put warrant | https://zainufri.github.io/kalender-saham-id/corporate-action-id-waran.ics |
| Obligasi & sukuk | Bunga, pelunasan, amortisasi | https://zainufri.github.io/kalender-saham-id/corporate-action-id-obligasi.ics |
| Semua efek | Gabungan semuanya | https://zainufri.github.io/kalender-saham-id/corporate-action-id.ics |

Untuk kebutuhan saham sehari-hari, cukup berlangganan `corporate-action-id-saham.ics`.

**Cara menambahkan**

- **Google Calendar:** Setelan, Tambahkan kalender, Dari URL, lalu tempel alamat berkas `.ics`.
- **Apple Kalender:** Berkas, Langganan Kalender Baru, tempel alamat dengan awalan `webcal://`.
- **Outlook:** Tambahkan kalender, Berlangganan dari web.

Google Calendar memperbarui langganan dengan lambat (bisa 12 sampai 24 jam), jadi perubahan tidak langsung terlihat.

## Cara membaca event

Judul event berbentuk `[Jenis Tanggal] KODE - Jenis Aksi`, misalnya:

- `[Cum Date] VICI - Cash Dividend`
- `[Record Date] BBCA - Cash Dividend`
- `[Tanggal RUPS] BMBL`
- `[Recording Date RUPSLB] RLCO`

Detail lengkap (nama emiten, rasio dividen, harga pelaksanaan, tempat rapat, agenda) ada di deskripsi event.

Catatan:

- Semua event KSEI berupa event sehari penuh. Hanya event RUPS dari PDF yang memiliki jam.
- `Tanggal RUPS` berasal dari jenis aksi *Proxy Voting* di KSEI. Effective Date-nya dibaca sebagai tanggal rapat.
- Jam rapat dari PDF diasumsikan WIB.
- Rapat yang sama bisa muncul di kalender Saham dan kalender RUPS. Kalau tidak mau dobel, pakai kalender Saham saja dan RUPS sebagai pelengkap untuk agenda dan jam.
- Saham dikenali dari kode tanpa angka (misalnya `BBCA`, `BMAS-R`). Efek lain dengan nama memuat "warrant" masuk ke waran terstruktur, sisanya dianggap obligasi atau sukuk. Ini heuristik, jadi bisa meleset.

## Cara kerja

```
KSEI JSON bulanan ──► rincian per hari (HTML) ──► generate_ca.py ──► .ics per kategori
KSEI halaman Panggilan/Pemberitahuan ──► PDF ──► generate_rups.py ──► .ics RUPS + rups-cache.json
                                                        │
                                          GitHub Actions (tiap 12 jam) ──► GitHub Pages
```

| Berkas | Fungsi |
|---|---|
| `generate_ca.py` | Mengambil JSON kalender bulanan KSEI dan rincian harian, mem-parse accordion HTML, lalu menulis semua `.ics` corporate action |
| `generate_rups.py` | Membaca halaman Panggilan dan Pemberitahuan Rapat, mengekstrak tanggal, jam, tempat, agenda, dan recording date dari PDF, lalu menulis `.ics` RUPS |
| `.github/workflows/publish-ics.yml` | Menjalankan kedua script tiap 12 jam dan menerbitkan folder `site/` ke GitHub Pages |
| `.github/workflows/draft-ksei.yml` | Menjalankan script secara manual untuk memeriksa hasil dan log tanpa menerbitkan |

Halaman RUPS KSEI hanya menampilkan beberapa entri terbaru. Karena itu `generate_rups.py` menyimpan hasilnya di `rups-cache.json`, mengunduh cache terbitan sebelumnya dari GitHub Pages setiap run, lalu menggabungkannya. Rapat yang sudah lewat lebih dari 30 hari dibuang. Pemberitahuan (rencana) otomatis tergantikan oleh Panggilan (pasti) untuk rapat yang sama.

## Menjalankan sendiri

Butuh Python 3.10+ (diuji di 3.12). Hanya `generate_rups.py` yang butuh paket tambahan.

```bash
pip install pypdf
python generate_ca.py
python generate_rups.py
```

Hasilnya ada di folder `site/`. Berkas debug ada di `discovery3/`.

**Variabel lingkungan `generate_ca.py`**

| Variabel | Default | Fungsi |
|---|---|---|
| `MONTHS_AHEAD` | `2` | Berapa bulan ke depan yang diambil |
| `DAYS_BACK` | `7` | Berapa hari ke belakang yang masih disertakan |
| `ACTION_FILTER` | kosong | Filter jenis aksi, mis. `DIVIDEND,RIGHT` (kosong berarti semua) |
| `OUT` | `site/corporate-action-id.ics` | Berkas keluaran utama (turunannya mengikuti nama ini) |

**Variabel lingkungan `generate_rups.py`**

| Variabel | Default | Fungsi |
|---|---|---|
| `OUT_DIR` | `site` | Folder keluaran |
| `KEEP_DAYS` | `30` | Lama rapat yang sudah lewat tetap disimpan |
| `RUPS_CACHE_URL` | kosong | Alamat `rups-cache.json` terbitan sebelumnya |

## Menerbitkan versi sendiri

1. Fork repo ini (atau salin ke repo publik milikmu).
2. Pastikan workflow ada di `.github/workflows/`.
3. Di Settings, Pages, pilih Source **GitHub Actions**.
4. Buka tab Actions, jalankan **Publish ICS** sekali secara manual.

Untuk repo publik, GitHub menonaktifkan workflow terjadwal setelah 60 hari tanpa aktivitas. Kalau kalender berhenti memperbarui diri, aktifkan kembali dari tab Actions. Waktu cron memakai UTC (`0 */12 * * *` berarti 07.00 dan 19.00 WIB).

## Keterbatasan

- Bergantung pada struktur halaman dan endpoint web KSEI yang tidak resmi. Kalau KSEI mengubahnya, parser bisa rusak.
- Format PDF Panggilan dan Pemberitahuan diparse dengan regex. PDF dengan format berbeda akan dilewati, dan nama emitennya dicatat di log.
- Pembagian saham, waran, dan obligasi berdasarkan pola kode efek.

## Lisensi

[MIT](LICENSE)
