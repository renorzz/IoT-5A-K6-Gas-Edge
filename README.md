# IoT5_5A — Workspace Kelas 5A (Edge: Python, TinyML, Embedded Rust, MQTT, OTA)

## 1. Identitas Kelompok
- **Kelas**: 5A
- **Tugas Dataset**: **P3 / D3** (*Gas Sensor Array Under Dynamic Gas Mixtures*, DOI: `10.24432/C5WP4C`)
- **Jalur Firmware**: **Jalur B (`std` di atas ESP-IDF)** pada `ESP32-S3-N16R8`
- **Nomor Kelompok**: `6`
- **Anggota & Pembagian Kerja Sebenarnya**:
  1. Moreno Rizkihakiki (`2042241088`) — *Firmware* *embedded* Rust (`ESP32-S3`), akuisisi sensor, inferensi *edge*, MQTT & OTA
  2. Muhammad Alif Al Ayyubi (`2042241070`) — Dokumentasi teknis ($\LaTeX$ & `gnuplot`), kurasi data, kerapian repositori, dan verifikasi pengujian

## 2. Perintah Kompilasi Laporan (Tunggal)
```bash
cd dok && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex && bibtex laporan && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
```

## 3. Daftar Versi Alat & Pustaka
- **Target Perangkat Keras**: `ESP32-S3-N16R8` (16 MB Flash, 8 MB PSRAM — *datasheet* resmi: `[ISI REVISI & TANGGAL UNDUH]`)
- **Python & Pustaka**: `Python 3.15.2` (rincian lihat `hasil/lingkungan.txt`)
- **Rust & ESP-IDF**: `rustc 1.96.0`, `cargo 1.96.0`, `espup 0.17.1`, `espflash 4.4.0` (lihat `firmware/Cargo.lock`)
- **gnuplot**: `gnuplot 6.0 patchlevel 4`
- **Distribusi TeX**: `TeX Live 2026` (`pdflatex` / `bibtex`)

## 4. Peta Berkas Keluaran ke Angka di Laporan
| Tabel / Gambar di Laporan | Berkas Sumber (`.csv`, `.json`, `.dat`, `.gp`) |
| :--- | :--- |
| Audit dataset D3 (`T-DAT-01` s.d. `T-DAT-03`) | `data/checksums.sha256`, `data/kartu_data_D3.md` |
| Versi alat & lingkungan | `hasil/lingkungan.txt` |

## 5. Daftar Butir yang Belum Selesai (Status Terbuka)
- **M1**: Lengkapi revisi *datasheet* `ESP32-S3-N16R8`, tetapkan `tenant` & `device_id` bersama 5C, serta lakukan uji *flash* awal ke papan fisik (`firmware/` Jalur B sudah berhasil dikompilasi `cargo build` dengan `ESP-IDF v5.3.3` & `partisi.csv`, tinggal uji *flash* ke perangkat keras).
- **M2**: Draf `kontrak/kontrak_mqtt_v1.0.md`, `kontrak/kontrak_ota_v1.0.md`, dan `tools/penerbit_tiruan.py` sudah siap; menunggu pemeriksaan silang, pengesahan tanda tangan dengan pasangan Kelas 5C, dan penerimaan broker uji 5C.
- **M3–M8**: Pipeline Python P3/D3 (`src/`), ekspor `model.rs`, telemetri MQTT, OTA 10-state, mode `replay`/`live`, dan laporan $\LaTeX$ + `gnuplot`.

## 6. Daftar Pernyataan `[PERLU VERIFIKASI]`
- Uji *flash* fisik ke `ESP32-S3-N16R8` dan konfigurasi Octal PSRAM pada varian modul yang dipegang (**`[PERLU VERIFIKASI]`**: papan fisik belum dihubungkan/di-*flash* pada sesi ini; kompilasi offline `cargo build` sudah terverifikasi lulus).

## 7. Pernyataan Bebas Kredensial
Arsip dan repositori ini tidak memuat kata sandi, token, kunci privat, maupun sertifikat klien. Kredensial lokal disuntikkan melalui berkas yang diabaikan oleh `.gitignore` (lihat `src/konfigurasi.contoh.yaml`).
