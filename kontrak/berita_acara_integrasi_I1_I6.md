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
| **I2** | Telemetri kontinu $\ge 30$ menit + rekonsiliasi jumlah pesan & deduplikasi | `[ISI]` | Log serial papan + `telemetry/health` | Ekspor DB & penghitung duplikat | `[BELUM]` |
| **I3** | Kampanye OTA normal berhasil (`T-OTA-01`, `IDLE` $\rightarrow$ `CONFIRMED`) | `[ISI]` | `hasil/ota_status_T-OTA-01.log` | Log kampanye server OTA 5C | `[BELUM]` |
| **I4** | Kampanye OTA gagal & rollback (`T-OTA-04` / `T-OTA-05` $\rightarrow$ `ROLLED_BACK`) | `[ISI]` | `hasil/ota_status_T-OTA-04.log`, `T-OTA-05.log` | Log kampanye & status 5C | `[BELUM]` |
| **I5** | Laporan PDF otomatis 5C atas data nyata I2–I4 (data sintetis tersaring) | `[ISI]` | `hasil/live_rekaman.csv`, `.dat` | PDF laporan otomatis 5C | `[BELUM]` |
| **I6** | Uji ketahanan (putus jaringan, restart broker, matikan papan paksa / LWT) | `[ISI]` | Log reconnect & `state/online` (`will`) | Log broker & tabel `state/online` | `[BELUM]` |

### Catatan Selisih & Kejadian (Diisi Saat Uji)
- **I2 (Jumlah dikirim 5A vs diterima 5C)**: `[ISI JUMLAH & PENJELASAN SELISIH]`
- **I6 (Waktu pemulihan LWT / reconnect)**: `[ISI WAKTU]`
