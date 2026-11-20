-- Migrasi aman SI-PENAKERLA untuk database yang sudah berisi data.
-- Pastikan DB_NAME pada file .env juga bernilai si_penakerla.
-- Jika nama database berbeda, ubah nama pada perintah USE di bawah ini.
-- Tidak menghapus tabel atau data yang sudah ada. Tidak memasukkan data dummy.

USE si_penakerla;

-- Tabel pengalaman kerja (diperlukan oleh profil, CV, dan konteks asisten karier).
CREATE TABLE IF NOT EXISTS pengalaman_kerja (
    id INT PRIMARY KEY AUTO_INCREMENT,
    pencari_kerja_id INT NOT NULL,
    nama_perusahaan VARCHAR(200) NOT NULL,
    posisi VARCHAR(100) NOT NULL,
    tahun_mulai INT NOT NULL,
    tahun_selesai INT,
    deskripsi TEXT,
    FOREIGN KEY (pencari_kerja_id) REFERENCES pencari_kerja(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Skill terstruktur milik pencari kerja.
CREATE TABLE IF NOT EXISTS keahlian_pencari (
    id INT PRIMARY KEY AUTO_INCREMENT,
    pencari_kerja_id INT NOT NULL,
    nama_skill VARCHAR(100) NOT NULL,
    kategori VARCHAR(60),
    tingkat ENUM('Pemula', 'Menengah', 'Mahir', 'Ahli') NOT NULL DEFAULT 'Menengah',
    pengalaman_tahun DECIMAL(4,1) NOT NULL DEFAULT 0,
    UNIQUE KEY unique_skill_pencari (pencari_kerja_id, nama_skill),
    FOREIGN KEY (pencari_kerja_id) REFERENCES pencari_kerja(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Portofolio proyek/karya.
CREATE TABLE IF NOT EXISTS portofolio_kerja (
    id INT PRIMARY KEY AUTO_INCREMENT,
    pencari_kerja_id INT NOT NULL,
    judul VARCHAR(150) NOT NULL,
    deskripsi TEXT,
    tautan VARCHAR(500),
    tahun YEAR,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pencari_kerja_id) REFERENCES pencari_kerja(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Lowongan yang diimpor dari feed RSS/Atom eksternal.
CREATE TABLE IF NOT EXISTS lowongan_eksternal (
    id INT PRIMARY KEY AUTO_INCREMENT,
    sumber VARCHAR(200) NOT NULL,
    source_key VARCHAR(255) NOT NULL,
    source_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    posisi VARCHAR(200) NOT NULL,
    perusahaan VARCHAR(200),
    deskripsi TEXT,
    lokasi VARCHAR(200),
    url_lamaran VARCHAR(1000) NOT NULL,
    tanggal_publikasi DATETIME,
    terakhir_diambil DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_external_hash (source_hash),
    INDEX idx_external_date (tanggal_publikasi, terakhir_diambil)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
