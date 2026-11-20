# Perbaikan Asisten Karier (Gemini)

Perubahan pada versi ini:

1. Form Asisten Karier memakai `data-no-disable` karena mengelola status tombol secara asynchronous. Ini mencegah handler submit global `main.js` menonaktifkan tombol setelah respons cepat dan membuatnya tidak bisa diklik lagi.
2. Tombol **Kirim** dan kolom input dinonaktifkan hanya selama permintaan berlangsung, lalu selalu diaktifkan kembali pada blok `finally`.
3. Chat mengirim riwayat maksimal delapan pesan (empat putaran) agar pertanyaan lanjutan tetap memiliki konteks Gemini.
4. Jika Gemini tidak dipanggil atau gagal, chatbot menampilkan penjelasan yang sesuai: API key belum diisi, API key ditolak, model tidak ditemukan, kuota/rate limit tercapai, gangguan server, atau masalah koneksi.
5. Jika sesi login habis atau backend mengirim HTML, pengguna menerima pesan yang lebih jelas.

## Mengaktifkan Gemini

Di file `.env` yang terletak sejajar dengan `run.py`, isi:

```env
GEMINI_API_KEY=API_KEY_DARI_GOOGLE_AI_STUDIO
GEMINI_MODEL=gemini-3.5-flash-lite
```

Simpan file lalu restart Flask. Jangan menaruh API key di file JavaScript, template HTML, atau mengirimkannya ke orang lain.

Jika `GEMINI_API_KEY` kosong, chatbot tetap memakai FAQ lokal dan menampilkan info bahwa Gemini belum diaktifkan.

## Cara menguji

1. Buka halaman Asisten Karier dan tekan Ctrl+F5.
2. Kirim pesan `Hai`.
3. Setelah jawaban tampil, kirim pertanyaan kedua tanpa memuat ulang halaman. Tombol harus dapat digunakan lagi.
4. Jika balasan bertanda **Asisten Karier (FAQ)**, baca pesan **Info layanan** tepat di bawahnya untuk mengetahui penyebab Gemini belum menghasilkan jawaban.

Perubahan ini tidak memerlukan migrasi database tambahan.
