# IoT5_5A — Workspace Kelas 5A (Edge: Python, TinyML, Embedded Rust, MQTT, OTA)

## 1. Identitas Kelompok
- **Kelas**: 5A
- **Nomor Kelompok**: `[ISI NOMOR KELOMPOK]`
- **Anggota & Pembagian Kerja Sebenarnya**:
  1. Moreno Rizkihakiki (`2042241088`) — `[ISI PERAN]`
  2. `[ISI ANGGOTA 2]` — `[ISI PERAN]`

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
| `[ISI]` | `[ISI]` |

## 5. Daftar Butir yang Belum Selesai (Status Terbuka)
- Proyek baru diinisialisasi (`M1` dalam persiapan).

## 6. Daftar Pernyataan `[PERLU VERIFIKASI]`
- Belum ada (akan diisi sesuai hasil verifikasi perangkat & gnuplot).

## 7. Pernyataan Bebas Kredensial
Arsip dan repositori ini tidak memuat kata sandi, token, kunci privat, maupun sertifikat klien. Kredensial lokal disuntikkan melalui berkas yang diabaikan oleh `.gitignore` (lihat `src/konfigurasi.contoh.yaml`).
