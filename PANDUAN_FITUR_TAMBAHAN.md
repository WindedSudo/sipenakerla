# Panduan Fitur Tambahan SI-PENAKERLA

## Fitur yang ditambahkan

1. **Keahlian pekerja** — pencari kerja dapat menyimpan nama skill, kategori, tingkat penguasaan, dan lama pengalaman.
2. **Portofolio pekerja** — pencari kerja dapat menyimpan judul proyek/karya, deskripsi, tahun, dan tautan eksternal. Data tampil pada CV dan dapat dilihat perusahaan yang berhak membuka CV pelamar.
3. **Pencocokan lowongan** — skor sekarang mempertimbangkan pendidikan (30%), skill (45%), lokasi (15%), serta pengalaman relevan (10%). Skor adalah heuristik berbasis aturan, bukan model AI dan bukan jaminan diterima.
4. **Asisten Karier** — tersedia FAQ lokal tanpa API key. Integrasi AI menggunakan Gemini API dari Google AI Studio (free tier untuk model yang memenuhi syarat).
5. **Lowongan eksternal** — admin dapat mengimpor lowongan dari RSS/Atom publik. Lowongan eksternal ditampilkan di menu terpisah dan proses lamaran tetap dilakukan di situs sumber.

## Cara memasang pada database yang sudah ada

1. Buat backup database dan folder proyek terlebih dahulu.
2. Salin berkas proyek yang diperbarui ke folder aplikasi. Simpan file `.env` milik sendiri; file tersebut sengaja tidak disertakan pada paket.
3. Pastikan `DB_NAME` pada `.env` adalah `si_penakerla` (atau sesuaikan perintah `USE` pada file migrasi dengan nama database yang benar).
4. Di phpMyAdmin, klik database `si_penakerla` pada panel kiri sampai halaman database terbuka, lalu pilih tab **Import** dan unggah `database/migration_fitur_lanjutan.sql`. File migrasi ini membuat tabel pengalaman, skill, portofolio, dan lowongan eksternal tanpa menghapus data lama.
5. Pastikan tabel `keahlian_pencari`, `portofolio_kerja`, `pengalaman_kerja`, dan `lowongan_eksternal` sudah terlihat pada daftar tabel.
6. Jangan menjalankan `database/schema.sql` pada database yang sudah berisi data, karena file tersebut melakukan `DROP TABLE` untuk proses instalasi database baru.
7. Install dependensi sesuai `requirements.txt`, kemudian jalankan aplikasi seperti biasa dengan `python run.py`.

Untuk instalasi database baru, tabel fitur tambahan sudah tercantum pada `database/schema.sql`.

## Mengaktifkan AI pada Asisten Karier (opsional)

1. Buka [Google AI Studio](https://aistudio.google.com/apikey), masuk dengan akun Google, lalu buat/copy API key Gemini.
2. Tambahkan konfigurasi berikut ke file `.env` yang sudah ada:

```env
GEMINI_API_KEY=isi_api_key_dari_google_ai_studio
GEMINI_MODEL=gemini-3.5-flash-lite
```

3. Simpan `.env`, lalu restart Flask.
4. Bila jawaban masih memakai FAQ, chatbot sekarang menampilkan alasan yang dapat ditindaklanjuti (API key belum ada, key ditolak, model tidak ditemukan, kuota habis, atau koneksi bermasalah).

Model default `gemini-3.5-flash-lite` tercantum pada tabel free tier resmi Google untuk input dan output teks. Penggunaan gratis tetap memiliki batas kuota/rate limit yang dapat berubah dan bergantung pada project/akun; periksa halaman Usage dan Rate limits di AI Studio. Tanpa `GEMINI_API_KEY`, asisten tetap menggunakan FAQ lokal.

Konteks yang dikirim ke Gemini dibatasi pada pendidikan, kecamatan, keahlian, dan ringkasan posisi/tahun pengalaman. NIK, tanggal lahir, alamat lengkap, email, dan file CV tidak diambil dari profil. Pesan yang diketik pengguna dikirim ke Google ketika integrasi aktif. Pada free tier, Google menyatakan konten dapat digunakan untuk meningkatkan produknya, jadi jangan masukkan data pribadi/sensitif atau rahasia ke dalam chat. Simpan API key hanya di server pada `.env` dan jangan pernah memasukkannya ke JavaScript/browser atau repository publik.

## Mengaktifkan impor lowongan eksternal (opsional)

Tambahkan URL feed RSS/Atom publik yang boleh digunakan menurut ketentuan situs sumber ke `.env`. Pisahkan beberapa feed dengan tanda titik koma.

```env
JOB_FEED_URLS=https://feed-pertama.example/jobs.xml;https://feed-kedua.example/atom.xml
```

Contoh URL di atas hanya menunjukkan format, bukan sumber feed yang sudah diverifikasi. Setelah konfigurasi disimpan, login sebagai admin lalu buka **Impor Lowongan** dan tekan **Sinkronisasi Feed**.

Pembaca feed membatasi ukuran respons, menolak DTD/entity XML, dan membatasi feed ke HTTP/HTTPS dengan host publik. Redirect lintas host ditolak. Implementasi ini membaca RSS/Atom; belum melakukan crawling HTML bebas. Bila portal tujuan tidak menyediakan feed atau API publik, perlu dibuat adapter khusus berdasarkan ketentuan akses dan struktur situs tersebut.

## Lokasi menu

- Pencari kerja: **Keahlian & Portofolio**, **Asisten Karier**, **Lowongan Eksternal**.
- Admin: **Impor Lowongan**.
- Perusahaan: portofolio dan skill terstruktur muncul di CV pelamar yang dapat diakses perusahaan.
