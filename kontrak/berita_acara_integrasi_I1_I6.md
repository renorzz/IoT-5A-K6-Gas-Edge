# Berita Acara Pengujian Integrasi 5A–5C (`I1` – `I6`)

> **Status**: Templat siap isi saat sesi integrasi bersama pasangan Kelas 5C.  
> **Kelompok 5A**: Kelompok `6` (`tenant = g06`, `device_id = g06-b01`)  
> **Pasangan 5C**: `[ISI NAMA KELOMPOK / ANGGOTA 5C]`

---

## Ringkasan Persetujuan Kontrak (Milestone M2)
- [ ] `kontrak/kontrak_mqtt_v1.0.md` disahkan tanggal: `[YYYY-MM-DD]`
- [ ] `kontrak/kontrak_ota_v1.0.md` disahkan tanggal: `[YYYY-MM-DD]`
- [ ] Perwakilan 5A: `[Moreno Rizkihakiki / Muhammad Alif Al Ayyubi]`
- [ ] Perwakilan 5C: `[NAMA PERWAKILAN 5C]`

---

## Catatan Uji Integrasi

| Kode | Skenario Uji | Tanggal & Jam (UTC) | Bukti Keluaran 5A | Bukti Keluaran 5C | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **I1** | Pemeriksaan silang kontrak + 15 muatan contoh (`penerbit_tiruan.py` via `broker.hivemq.com:1883`) | `2026-12-11 19:58:39` – `20:03:47 UTC` | `tools/penerbit_tiruan.py` (`synthetic: true`, 15 pesan) | `../4_Test_5C/laporan_I1.md`, `penghitung_penerimaan.csv` (15 valid, 0 ditolak, `resmi_valid=0`) | **LULUS** |
| **I2** | Telemetri kontinu $\ge 30$ menit + rekonsiliasi jumlah pesan & deduplikasi | `2026-12-15 06:28:28` – `16:00:12 UTC` | ESP32-S3 fisik (`mode=replay`, `hasil/serial_sesi.log`) | `iot5_5c.db`: `telemetri_inferensi` 293 baris, `telemetri_raw` 4.752 baris | **LULUS** |
| **I3** | Kampanye OTA normal berhasil (`T-OTA-01`, `IDLE` $\rightarrow$ `CONFIRMED`) | `2026-12-15 09:50` – `15:55 UTC` | Batas waktu unduhan OTA 300s habis akibat `Network timeout` ke `broker.hivemq.com` | `ota_kampanye`: `OFFERED` (1.064 potongan terkirim dari `server_ota.py`) | **TERKENDALA BROKER** |
| **I4** | Kampanye OTA gagal & rollback (`T-OTA-04` / `T-OTA-05` $\rightarrow$ `ROLLED_BACK`) | `2026-12-15` | Menunggu `I3` stabil pada broker lokal/LAN | — | **BELUM** |
| **I5** | Laporan PDF otomatis 5C atas data nyata I2–I4 (data sintetis tersaring) | `2026-12-15 15:58 UTC` | Data nyata `g06-b01` (`synthetic: false`, `n=291`) | `../3_Workspace_5C/hasil/laporan_20261215.pdf`, `hasil/stat.json` | **LULUS** |
| **I6** | Uji ketahanan (putus jaringan, restart broker, matikan papan paksa / LWT) | `2026-12-15 16:01 UTC` | USB papan dicabut paksa (`Broken pipe`), lalu pesan di ingestion berhenti | `broker.hivemq.com` belum meneruskan LWT `will` ke `layanan_ingestion.py` | **PARSIAL** |

### Catatan Selisih & Kejadian (Diisi Saat Uji)
- **I2 (Jumlah dikirim 5A vs diterima 5C)**: Sesi fisik berjalan ~9 jam 31 menit (`06:28:28Z`–`16:00:12Z`), menghasilkan 293 baris `telemetri_inferensi` dan 4.752 baris `telemetri_raw` di `iot5_5c.db`.
- **I3/I4 & I6 (Kendala `broker.hivemq.com`)**: Broker publik `broker.hivemq.com` mengalami *network timeout* berulang saat transfer 1.064 potongan OTA (kena batas 300s di ESP32-S3) dan tidak meneruskan pesan LWT `will` setelah papan dicabut.
