# Kartu Data Dataset D3 — Gas Sensor Array Under Dynamic Gas Mixtures

Dokumen ini memenuhi uji **`T-DAT-01`**, **`T-DAT-02`**, dan **`T-DAT-03`** pada Lampiran C untuk tugas **P3 / D3**. Seluruh angka dihitung langsung secara *chunked* dari arsip `data/D3_dynamic_mixtures.zip` (tanpa mengandalkan ringkasan metadata UCI semata).

---

## 1. Identitas, Lisensi, dan Atribusi Wajib (CC BY 4.0)
- **Nama Resmi Dataset**: *Gas Sensor Array Under Dynamic Gas Mixtures* (UCI Machine Learning Repository)
- **DOI**: `10.24432/C5WP4C`
- **Lisensi**: Creative Commons Attribution 4.0 International (**CC BY 4.0**)
- **Donor / Peneliti Asal**: Jordi Fonollosa, Sadique Sheik, Ramón Huerta, Santiago Marco (2015) — *Reservoir computing compensates slow response of chemosensor arrays exposed to fast varying gas concentrations in continuous monitoring*, Sensors and Actuators B: Chemical, 215, 618–629.
- **Tanggal Unduh**: `2026-12-08` (diakses langsung dari repositori resmi UCI: `https://archive.ics.uci.edu/dataset/322/gas+sensor+array+under+dynamic+gas+mixtures`)
- **Berkas Arsip & SHA-256 (`T-DAT-01`)**:
  - `data/D3_dynamic_mixtures.zip` (`369.001.314` byte / `352 MiB`)
  - SHA-256 terverifikasi 2 kali (`data/checksums.sha256`): `8b6323b801363e11343ba1a5a7718e76666b715e753b3a40dbdfd1838d953fe7`

---

## 2. Hasil Hitungan Sendiri vs. Metadata UCI (`T-DAT-02`)

Metadata UCI sering mencantumkan jumlah instans sebesar **4.178.504 baris** pada 100 Hz. Hasil hitungan langsung terhadap kedua berkas di dalam arsip adalah sebagai berikut:

| Berkas di Arsip | Ukuran Tak Terkompresi | Jumlah Baris Data | Baris Rusak / NaN | Rentang Waktu (`Time`) | Selisih vs. 4.178.504 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `ethylene_CO.txt` | 642.945.087 B | **4.208.261** | 0 | `0.00` – `42087.55` s (`11,69` jam) | +29.757 baris |
| `ethylene_methane.txt` | 638.311.247 B | **4.178.504** | 0 | `0.00` – `41790.19` s (`11,61` jam) | **0 baris** (tepat sama) |
| **Total Gabungan** | **1.281.256.334 B** | **8.386.765** | **0** | 2 kampanye terpisah | **+4.208.261 baris** |

**Catatan Penting**:
- Angka `4.178.504` pada metadata UCI merujuk tepat pada berkas `ethylene_methane.txt` saja, sedangkan kampanye `ethylene_CO.txt` menambah `4.208.261` baris.
- Kedua berkas berurutan monoton pada kolom waktu (`non_monotonic = 0`) dengan 19 kolom:
  - **Kolom 1 (Pengenal Waktu / Urutan Blok)**: `Time (seconds)` dalam satuan **detik (`s`)** pada pencuplikan `100 Hz` — menjadi dasar variabel pengelompokan **blok waktu berurutan dengan jeda** (`K4`, `K7`) karena deret sensor memiliki autokorelasi transien lambat sehingga pengacakan baris akan membocorkan tetangga waktu.
  - **Kolom 2–3 (Target Regresi)**: `CO conc (ppm)` atau `Methane conc (ppm)` serta `Ethylene conc (ppm)` dalam satuan **`ppm`**.
  - **Kolom 4–19 (Masukan Sensor)**: 16 kanal pembacaan konduktansi mentah `S01`–`S16` (4 tipe sensor Figaro $\times$ 4 unit: `TGS2600`, `TGS2602`, `TGS2610`, `TGS2620`, dikonversi ke resistansi $\text{k}\Omega = 40000 / \max(S_i, 1{,}0)$).
- Sesuai aturan protokol P3, kedua berkas kampanye **tidak boleh digabung sembarangan** dan wajib dipecah menggunakan *time-block split* dengan jeda ($\ge 1$ panjang jendela penuh dibuang di antara blok latih dan uji).

---

## 3. Distribusi Target Konsentrasi & Kasus Terjarang (`T-DAT-03`)

### 3.1 Kampanye `ethylene_CO.txt` (`n = 4.208.261`)
- **CO (`CO conc (ppm)`)**:
  - Rentang: `0.00` – `533.33 ppm` | Mean: `127.6202` | Std: `160.7772` | Nilai unik: `21`
  - Konsentrasi `0.00 ppm`: `2.451.505` baris (`58,25%`)
  - Level terbanyak non-nol: `306.67 ppm` (`239.997`), `240.00 ppm` (`238.002`), `266.67 ppm` (`157.802`)
  - **Level terjarang**: `386.67 ppm` (`9.500` baris / `0,23%`), `453.33 ppm` (`10.100`), `400.00 ppm` (`11.800`)
- **Etilena (`Ethylene conc (ppm)`)**:
  - Rentang: `0.00` – `20.00 ppm` | Mean: `5.3204` | Std: `5.6241` | Nilai unik: `10`
  - Konsentrasi `0.00 ppm`: `2.040.188` baris (`48,48%`)
  - **Level terjarang**: `20.00 ppm` (`19.300` baris / `0,46%`), `13.33 ppm` (`26.301`), `15.00 ppm` (`58.900`)

### 3.2 Kampanye `ethylene_methane.txt` (`n = 4.178.504`)
- **Metana (`Methane conc (ppm)`)**:
  - Rentang: `0.00` – `296.67 ppm` | Mean: `58.0850` | Std: `76.6394` | Nilai unik: `50`
  - Konsentrasi `0.00 ppm`: `2.328.752` baris (`55,73%`)
  - Level terbanyak non-nol: `100.00 ppm` (`233.499`), `83.33 ppm` (`206.101`), `73.33 ppm` (`200.488`)
  - **Level terjarang**: `146.67 ppm` (`8.500` baris / `0,20%`), `276.67 ppm` (`8.600`), `110.00 ppm` (`8.700`)
- **Etilena (`Ethylene conc (ppm)`)**:
  - Rentang: `0.00` – `20.00 ppm` | Mean: `4.3695` | Std: `5.5213` | Nilai unik: `10`
  - Konsentrasi `0.00 ppm`: `2.375.544` baris (`56,85%`)
  - **Level terjarang**: `20.00 ppm` (`18.000` baris / `0,43%`), `15.00 ppm` (`28.200`), `13.33 ppm` (`38.000`)

---

## 4. Temuan Anomali Kanal Sensor & Implikasi Praproses

Rumus konversi baku pada dokumentasi UCI adalah $R\,(\text{k}\Omega) = 40000 / S_i$. Namun, audit langsung menemukan adanya **nilai pembacaan mentah $S_i \le 0$** pada kanal `S01`–`S08`:

| Kanal | `ethylene_CO.txt` (min / max / jml $\le 0$) | `ethylene_methane.txt` (min / max / jml $\le 0$) |
| :--- | :--- | :--- |
| `S01` | `-52.62` / `3553.64` / `161` | `-56.48` / `3402.56` / `162` |
| `S02` | `-36.49` / `28116.51` / **`834.334`** | `1568.88` / `9825.75` / `0` |
| `S03` | `-45.04` / `8641.34` / `264` | `-47.78` / `5567.44` / `103` |
| `S04` | `-8.94` / `9221.02` / `17` | `-6.83` / `6127.68` / `5` |
| `S05` | `-12.19` / `2904.04` / `60` | `-12.68` / `4420.84` / `25` |
| `S06` | `-42.14` / `3502.11` / `170` | `-41.98` / `5707.53` / `97` |
| `S07` | `-23.22` / `9883.50` / `165` | `-15.28` / `5304.14` / `53` |
| `S08` | `-13.82` / `10521.04` / `67` | `-11.87` / `5820.37` / `12` |
| `S09`–`S16` | Seluruhnya $> 0$ (`159.74` – `55139.95`) | Seluruhnya $> 0$ (`423.98` – `5108.82`) |

**Keputusan Desain untuk `src/praproses.py` (M3)**:
1. **Dilarang** membagi `40000 / S_i` secara langsung tanpa penjagaan karena akan memicu pembagian nol (`inf`/`NaN`) atau nilai resistansi negatif.
2. Sebelum praproses di M3, keputusan penanganan nilai $S_i \le 0$ (apakah memakai sinyal mentah $S_i$ langsung, atau *masking*/kliping pada ambang positif sebelum konversi $k\Omega$) harus dicatat eksplisit dan dihitung parameternya hanya dari lipatan latih.
