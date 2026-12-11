# Catatan Kalibrasi dan Akuisisi Mode `live` (Milestone M7)

> **Status**: Kerangka protokol pengisian untuk Milestone M7 (`T-LIV-01`).  
> **Batas Klaim (Bagian 8.2)**: Tanpa ruang paparan gas referensi berkalibrasi, keluaran mode `live` dilaporkan sebagai **pembacaan sensor dan dinamika garis dasar/hanyutan**, bukan akurasi pengenalan gas kuantitatif.

---

## 1. Perangkat Keras Akuisisi (`[PERLU VERIFIKASI]` saat perakitan M7)
- **Mikrokontroler**: `ESP32-S3-N16R8`
- **Antarmuka ADC**: `[ADS1115 I2C 16-bit / ADC internal ESP32-S3]`
- **Larik Sensor Gas**: `[DAFTAR TIPE SENSOR, mis. MQ-2 / MQ-7 / TGS2602]`
- **Skema Pengkondisian Sinyal**: `dok/skema_pengkondisian.pdf` *(pembagi tegangan / penguat operasional / catu daya pemanas sensor)*

## 2. Protokol Pengambilan Data `hasil/live_rekaman.csv`
1. Panaskan (*preheat / warm-up*) sensor minimal `[ISI DURASI]` menit hingga garis dasar tegangan stabil.
2. Kompilasi firmware dengan `IOT5_MODE=live` di `firmware/.env`.
3. Rekam pembacaan mentah (`nilai_adc`, `resistansi_kohm`) dan keluaran inferensi ke `hasil/live_rekaman.csv` selama minimal `[ISI DURASI]` menit pada kondisi udara bersih dan paparan uji terkendali (jika tersedia).
4. Catat waktu *warm-up*, nilai garis dasar (*baseline*), dan laju hanyutan (*drift*) pada tabel di bawah.

## 3. Ringkasan Hasil Pengukuran (`[PERLU VERIFIKASI]`)

| Parameter | Nilai Terukur | Berkas Sumber | Keterangan |
| :--- | :--- | :--- | :--- |
| Waktu *warm-up* | `[ISI]` menit | `hasil/live_rekaman.csv` | Menuju kestabilan garis dasar |
| Garis dasar kanal (`kOhm`) | `[ISI]` | `hasil/live_rekaman.csv` | Udara ruangan bersih |
| Hanyutan (*drift*) per jam | `[ISI]` | `hasil/live_rekaman.csv` | Selisih awal vs akhir sesi |
