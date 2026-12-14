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
/Users/moreno/miniconda3/envs/datamining/bin/python tools/bangkit_nilai_laporan.py && cd dok && pdflatex -interaction=nonstopmode -no-shell-escape skema_pengkondisian.tex && gnuplot gnuplot/lipatan_mae_P3.gp && gnuplot gnuplot/sebar_prediksi_P3.gp && gnuplot gnuplot/residu_P3.gp && gnuplot gnuplot/deret_waktu_P3.gp && gnuplot gnuplot/latensi_cdf.gp && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex && bibtex laporan && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex && pdflatex -interaction=nonstopmode -no-shell-escape laporan.tex
```

## 3. Daftar Versi Alat & Pustaka
- **Target Perangkat Keras**: `ESP32-S3` (`chip revision v0.2`, `16 MB` Flash `SPI mode DIO`, CPU `160 MHz`, MAC `dc:b4:d9:07:24:20` — terverifikasi melalui `espflash board-info` & log boot serial; rujukan: *ESP32-S3 Series Datasheet* Version 2.2 & *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, diakses `2026-12-11`)
- **Python & Pustaka**: `Python 3.15.2` (rincian lihat `hasil/lingkungan.txt`)
- **Rust & ESP-IDF**: `rustc 1.96.0`, `cargo 1.96.0`, `espup 0.17.1`, `espflash 4.4.0` (lihat `firmware/Cargo.lock`)
- **gnuplot**: `gnuplot 6.0 patchlevel 4`
- **Distribusi TeX**: `TeX Live 2026` (`pdflatex` / `bibtex`)

## 4. Peta Berkas Keluaran ke Angka di Laporan
| Tabel / Gambar di Laporan | Berkas Sumber (`.csv`, `.json`, `.dat`, `.gp`) |
| :--- | :--- |
| Audit dataset D3 (`T-DAT-01` s.d. `T-DAT-03`) | `data/checksums.sha256`, `data/kartu_data_D3.md` |
| Versi alat & lingkungan | `hasil/lingkungan.txt` |
| Pembekuan himpunan uji & jeda (`T-VAL-01`, `T-VAL-02`) | `hasil/manifes_uji.json`, `hasil/manifes_uji.json.sha256` |
| Metrik Nested CV & uji akhir P3 (`T-MOD-01`, `T-MOD-02`) | `hasil/metrik_P3.json`, `hasil/skor_per_lipatan.csv`, `dok/dat/skor_per_lipatan.dat` |
| Sebaran prediksi & residu P3 (Tabel 5.2) | `hasil/residu_P3.csv`, `dok/dat/residu_P3.dat` |
| Dampak kuantisasi `f32` vs `int8` & papan (`T-MOD-03`, Tabel 7.2) | `hasil/dampak_kuantisasi_M4.json`, `hasil/model_rs.sha256`, `hasil/firmware_bin_M4.sha256` |
| 120 vektor acuan & hasil papan (`T-INF-01`, `T-INF-02`) | `hasil/vektor_acuan.csv`, `hasil/uji_acuan_papan.csv`, `firmware/src/vektor_acuan.rs` |
| 1000$\times$ waktu inferensi papan (`T-INF-03`) & Gambar 3 CDF | `hasil/waktu_inferensi.csv`, `hasil/serial_M4.log`, `dok/dat/latensi_cdf.dat`, `dok/gnuplot/latensi_cdf.gp` |
| Bukti determinisme 2 jalan (`T-VAL-04`) | `hasil/verifikasi_ulang_T-VAL-04.log` |
| Gambar 1 MAE per lipatan, Gambar 2 sebar, Gambar 3 residu, & Gambar 4 deret waktu P3 | `dok/dat/p3_lipatan_ringkas.dat`, `dok/dat/p3_sebar_*.dat`, `dok/dat/p3_ringkas_uji.dat`, `dok/gnuplot/*.gp`, `dok/nilai.tex` |
| Skema pengkondisian sinyal M7 (`T-LIV-01`) & Berita Acara `I1` | `dok/skema_pengkondisian.tex`, `dok/skema_pengkondisian.pdf`, `kontrak/berita_acara_integrasi_I1_I6.md` |

## 5. Daftar Butir yang Belum Selesai (Status Terbuka)
- **M1**: **Selesai secara teknis di papan fisik** (dataset terverifikasi `checksums.sha256`, `kartu_data_D3.md` lengkap, firmware Jalur B berhasil di-*flash* ke `ESP32-S3` v0.2 dengan `partisi.csv` A/B 16 MB; konfirmasi akhir `tenant`/`device_id` disahkan bersama 5C pada M2).
- **M2**: Draf `kontrak/kontrak_mqtt_v1.0.md`, `kontrak/kontrak_ota_v1.0.md`, dan `tools/penerbit_tiruan.py` telah diuji silang dengan Kelas 5C (**Uji Integrasi `I1` LULUS** pada `2026-12-11T19:58:39Z..20:03:47Z` via `broker.hivemq.com:1883`: 15/15 pesan *stub* valid, 0 ditolak, `synthetic_valid=15`, `resmi_valid=0`; bukti tercatat pada `../4_Test_5C/laporan_I1.md` dan `kontrak/berita_acara_integrasi_I1_I6.md`); menunggu tanda tangan pengesahan administratif dengan pasangan Kelas 5C.
- **M3**: **Selesai penuh** (termasuk pembuktian 2 kali jalan `T-VAL-04` dengan SHA-256 identik `41af1d93...`).
- **M4**: **Selesai penuh** (`model.rs` 12.704 B, `120` vektor acuan lulus `selisih_maks=0.000173 ppm <= 0.05 ppm`, `1000` uji waktu inferensi di papan pada `160 MHz` *cache* panas: `median=492 us`, `p95=493 us`, `maks=501 us`, CDF dirender ke `dok/gbr/latensi_cdf.pdf`).
- **M5–M8**: Perangkat lunak sisi tepi telah disiapkan (RSSI aktual, pembatasan laju `event/alarm`, verifikasi `SELF_TEST` broker, *feature* `--features failtest` / `fail_selftest`, penangkap `T-RPL-01` di `tools/tangkap_uji_papan.py`, penguji `T-OTA-01..07` di `tools/uji_ota.py`, templat `firmware/.env.contoh`, `kontrak/berita_acara_integrasi_I1_I6.md`, dan `dok/catatan_kalibrasi.md`); menunggu sesi broker Kelas 5C dan perakitan sensor fisik M7.

### Perintah Uji Papan Fisik M1/M4 (Sudah Dijalankan pada `/dev/cu.usbmodem5AE60597251`)
```bash
cd firmware && cargo build --release && cd ..
espflash save-image --chip esp32s3 /tmp/iot5_5a_target/xtensa-esp32s3-espidf/release/iot5_edge_5a hasil/iot5_edge_5a_M4.bin
(cd hasil && shasum -a 256 iot5_edge_5a_M4.bin > firmware_bin_M4.sha256)
espflash flash --monitor --partition-table firmware/partisi.csv /tmp/iot5_5a_target/xtensa-esp32s3-espidf/release/iot5_edge_5a | tee hasil/serial_M4.log
/Users/moreno/miniconda3/envs/datamining/bin/python tools/tangkap_uji_papan.py --log hasil/serial_M4.log
```

## 6. Daftar Pernyataan `[PERLU VERIFIKASI]`
- Aktivasi Octal PSRAM 8 MB pada `sdkconfig.defaults` (**`[PERLU VERIFIKASI]`**: belum diaktifkan pada build M1/M4 karena SRAM internal 512 KB sudah memadai; `espflash` & boot log mengonfirmasi flash 16 MB berjalan normal).

## 7. Pernyataan Bebas Kredensial
Arsip dan repositori ini tidak memuat kata sandi, token, kunci privat, maupun sertifikat klien. Kredensial lokal disuntikkan melalui berkas yang diabaikan oleh `.gitignore` (lihat `src/konfigurasi.contoh.yaml`).
