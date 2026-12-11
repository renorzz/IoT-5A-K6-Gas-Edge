//! Modul telemetri dan kontrak MQTT v1.0 (Bagian 9 & Lampiran A).
//!
//! Seluruh struktur muatan dan topik di berkas ini mengikuti Lampiran A v1.0:
//! - Pola topik: `iot5/{tenant}/{device_id}/{kategori}/{subtopik}`
//! - 9 medan wajib pada setiap muatan JSON UTF-8 (Tabel A.3)
//! - Pembatasan laju terbit di sisi perangkat (Aturan M6, T-MQTT-02)
//! - Pesan status & wasiat (LWT) `state/online` (Bagian 9.4 & A.3.5)

use crate::akuisisi::ModeOperasi;
use crate::diagnostik::SnapshotKesehatan;
use crate::inferensi::HasilInferensi;
use crate::model;
use serde::Serialize;
use std::collections::BTreeMap;
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const SCHEMA_VERSION: &str = "1.0";
pub const FW_VERSION: &str = env!("CARGO_PKG_VERSION");

/// Kategori topik yang diizinkan oleh Tabel A.1.
#[derive(Debug, Clone, Copy)]
#[allow(dead_code)]
pub enum KategoriTopik {
    Telemetry,
    Event,
    Ota,
    State,
}

impl KategoriTopik {
    pub fn as_str(&self) -> &'static str {
        match self {
            KategoriTopik::Telemetry => "telemetry",
            KategoriTopik::Event => "event",
            KategoriTopik::Ota => "ota",
            KategoriTopik::State => "state",
        }
    }
}

/// Pembentuk nama topik sesuai Tabel A.1: `iot5/{tenant}/{device_id}/{kategori}/{subtopik}`.
pub fn bangun_topik(tenant: &str, device_id: &str, kategori: KategoriTopik, subtopik: &str) -> String {
    format!("iot5/{tenant}/{device_id}/{}/{subtopik}", kategori.as_str())
}

/// Pembatas laju publikasi di sisi perangkat (T-MQTT-02).
#[derive(Debug)]
pub struct PembatasLaju {
    interval_min: Duration,
    terakhir_terbit: Option<Instant>,
}

impl PembatasLaju {
    pub fn per_detik(maks_hz: u32) -> Self {
        let ms = if maks_hz == 0 { 1000 } else { 1000 / maks_hz as u64 };
        Self {
            interval_min: Duration::from_millis(ms.max(1)),
            terakhir_terbit: None,
        }
    }

    pub fn per_interval(interval: Duration) -> Self {
        Self {
            interval_min: interval,
            terakhir_terbit: None,
        }
    }

    /// Mengembalikan `true` jika diizinkan menerbitkan sekarang, lalu memperbarui penanda waktu.
    pub fn boleh_terbit(&mut self) -> bool {
        let sekarang = Instant::now();
        match self.terakhir_terbit {
            Some(lalu) if sekarang.duration_since(lalu) < self.interval_min => false,
            _ => {
                self.terakhir_terbit = Some(sekarang);
                true
            }
        }
    }
}

/// Pembatas laju khusus `event/alarm` (jeda minimum 10 detik per `jenis`, Tabel A.2).
#[derive(Debug, Default)]
pub struct PembatasAlarm {
    terakhir_per_jenis: BTreeMap<&'static str, Instant>,
}

impl PembatasAlarm {
    pub fn boleh_terbit(&mut self, jenis: &'static str) -> bool {
        let sekarang = Instant::now();
        match self.terakhir_per_jenis.get(jenis) {
            Some(&lalu) if sekarang.duration_since(lalu) < Duration::from_secs(10) => false,
            _ => {
                self.terakhir_per_jenis.insert(jenis, sekarang);
                true
            }
        }
    }
}

/// Konteks identitas perangkat dan penghitung monoton `msg_id`.
#[derive(Debug)]
pub struct KonteksTelemetri {
    pub tenant: String,
    pub device_id: String,
    pub fw_version: String,
    pub waktu_boot: Instant,
    pub penghitung_msg: AtomicU32,
}

impl KonteksTelemetri {
    pub fn new(tenant: impl Into<String>, device_id: impl Into<String>) -> Self {
        Self {
            tenant: tenant.into(),
            device_id: device_id.into(),
            fw_version: FW_VERSION.to_string(),
            waktu_boot: Instant::now(),
            penghitung_msg: AtomicU32::new(1),
        }
    }

    pub fn uptime_ms(&self) -> u64 {
        self.waktu_boot.elapsed().as_millis() as u64
    }

    pub fn next_msg_id(&self, awalan: Option<&str>) -> String {
        let seq = self.penghitung_msg.fetch_add(1, Ordering::Relaxed);
        match awalan {
            Some(tag) => format!("{}-{tag}-{seq:09}", self.device_id),
            None => format!("{}-{seq:09}", self.device_id),
        }
    }

    pub fn header_wajib(&self, mode: ModeOperasi, synthetic: bool, awalan_id: Option<&str>) -> HeaderMuatan {
        let (ts, ts_sync) = stempel_waktu_utc_iso8601();
        HeaderMuatan {
            schema_version: SCHEMA_VERSION.to_string(),
            device_id: self.device_id.clone(),
            msg_id: self.next_msg_id(awalan_id),
            ts,
            ts_sync,
            uptime_ms: self.uptime_ms(),
            fw_version: self.fw_version.clone(),
            mode: mode.as_str().to_string(),
            synthetic,
        }
    }
}

/// 9 medan wajib pada setiap muatan JSON UTF-8 (Tabel A.3).
#[derive(Debug, Clone, Serialize)]
pub struct HeaderMuatan {
    pub schema_version: String,
    pub device_id: String,
    pub msg_id: String,
    pub ts: String,
    pub ts_sync: bool,
    pub uptime_ms: u64,
    pub fw_version: String,
    pub mode: String,
    pub synthetic: bool,
}

/// Muatan `telemetry/inference` untuk tugas regresi P3/D3 (Listing A.1).
/// Untuk tugas regresi: `label` dan `skor` bernilai `null`, `nilai` berisi objek ppm per gas.
#[derive(Debug, Serialize)]
pub struct MuatanInferensi {
    #[serde(flatten)]
    pub header: HeaderMuatan,
    pub model_id: String,
    pub model_sha256: String,
    pub tugas: String,
    pub label: Option<String>,
    pub label_idx: Option<usize>,
    pub skor: Option<Vec<f32>>,
    pub nilai: BTreeMap<String, f32>,
    pub nilai_satuan: String,
    pub latensi_inferensi_us: u64,
    pub sumber_cuplikan: Option<String>,
}

/// Muatan `telemetry/raw` (Listing A.2).
#[derive(Debug, Serialize)]
pub struct MuatanRaw {
    #[serde(flatten)]
    pub header: HeaderMuatan,
    pub kanal: Vec<String>,
    pub nilai_adc: Vec<i32>,
    pub nilai_satuan: String,
    pub resistansi_kohm: Vec<f32>,
    pub suhu_c: Option<f32>,
    pub kelembapan_rh: Option<f32>,
    pub catatan: String,
}

/// Muatan `telemetry/health` (Lampiran A.3.3).
#[derive(Debug, Serialize)]
pub struct MuatanHealth {
    #[serde(flatten)]
    pub header: HeaderMuatan,
    pub heap_bebas_byte: u32,
    pub rssi_dbm: i32,
    pub reconnect_count: u32,
    pub publish_gagal_count: u32,
    pub reset_reason: String,
    pub slot_aktif: String,
}

/// Muatan `event/alarm` (Lampiran A.3.4).
#[derive(Debug, Serialize)]
pub struct MuatanAlarm {
    #[serde(flatten)]
    pub header: HeaderMuatan,
    pub jenis: String,
    pub tingkat: String,
    pub nilai_pemicu: f32,
    pub ambang: f32,
    pub pesan: String,
}

/// Muatan `state/online` (Listing A.3) — digunakan untuk boot, shutdown, dan LWT (`will`).
#[derive(Debug, Serialize)]
pub struct MuatanStateOnline {
    #[serde(flatten)]
    pub header: HeaderMuatan,
    pub status: String,
    pub alasan: String,
    pub slot_aktif: String,
}

pub fn susun_muatan_inferensi(
    ctx: &KonteksTelemetri,
    mode: ModeOperasi,
    hasil: &HasilInferensi,
    sumber_cuplikan: Option<String>,
) -> MuatanInferensi {
    let mut nilai = BTreeMap::new();
    for (idx, nama) in model::NAMA_TARGET.iter().enumerate() {
        nilai.insert((*nama).to_string(), hasil.nilai_ppm[idx]);
    }

    MuatanInferensi {
        header: ctx.header_wajib(mode, false, None),
        model_id: model::MODEL_ID.to_string(),
        model_sha256: model::MODEL_SHA256.to_string(),
        tugas: "regresi".to_string(),
        label: None,
        label_idx: None,
        skor: None,
        nilai,
        nilai_satuan: "ppm".to_string(),
        latensi_inferensi_us: hasil.latensi_us,
        sumber_cuplikan,
    }
}

pub fn susun_muatan_raw(
    ctx: &KonteksTelemetri,
    mode: ModeOperasi,
    kanal: &[String],
    nilai_adc: &[i32],
    resistansi_kohm: &[f32],
) -> MuatanRaw {
    MuatanRaw {
        header: ctx.header_wajib(mode, false, None),
        kanal: kanal.to_vec(),
        nilai_adc: nilai_adc.to_vec(),
        nilai_satuan: "LSB".to_string(),
        resistansi_kohm: resistansi_kohm.to_vec(),
        suhu_c: None,
        kelembapan_rh: None,
        catatan: "Daftar kanal wajib tetap selama satu sesi.".to_string(),
    }
}

pub fn susun_muatan_health(
    ctx: &KonteksTelemetri,
    mode: ModeOperasi,
    snap: &SnapshotKesehatan,
) -> MuatanHealth {
    MuatanHealth {
        header: ctx.header_wajib(mode, false, None),
        heap_bebas_byte: snap.heap_bebas_byte,
        rssi_dbm: snap.rssi_dbm,
        reconnect_count: snap.reconnect_count,
        publish_gagal_count: snap.publish_gagal_count,
        reset_reason: snap.reset_reason.to_string(),
        slot_aktif: snap.slot_aktif.clone(),
    }
}

pub fn susun_muatan_state_online(
    ctx: &KonteksTelemetri,
    mode: ModeOperasi,
    status: &str,
    alasan: &str,
    slot_aktif: &str,
) -> MuatanStateOnline {
    MuatanStateOnline {
        header: ctx.header_wajib(mode, false, Some("state")),
        status: status.to_string(),
        alasan: alasan.to_string(),
        slot_aktif: slot_aktif.to_string(),
    }
}

pub fn susun_muatan_alarm(
    ctx: &KonteksTelemetri,
    mode: ModeOperasi,
    jenis: &str,
    tingkat: &str,
    nilai_pemicu: f32,
    ambang: f32,
    pesan: &str,
) -> MuatanAlarm {
    MuatanAlarm {
        header: ctx.header_wajib(mode, false, Some("alarm")),
        jenis: jenis.to_string(),
        tingkat: tingkat.to_string(),
        nilai_pemicu,
        ambang,
        pesan: pesan.to_string(),
    }
}

/// Menghasilkan cap waktu UTC ISO 8601 dan status sinkronisasi `ts_sync`.
/// Jika SNTP belum sinkron (< tahun 2023), mengembalikan `ts_sync = false` sesuai aturan M4.
pub fn stempel_waktu_utc_iso8601() -> (String, bool) {
    const AMBANG_EPOCH_VALID_S: u64 = 1_700_000_000; // ~2023-11-14T22:13:20Z
    let durasi = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default();
    let total_detik = durasi.as_secs();

    if total_detik < AMBANG_EPOCH_VALID_S {
        return ("1970-01-01T00:00:00Z".to_string(), false);
    }

    let hari = (total_detik / 86_400) as i64;
    let sisa_hari = (total_detik % 86_400) as u32;
    let jam = sisa_hari / 3_600;
    let menit = (sisa_hari % 3_600) / 60;
    let detik = sisa_hari % 60;

    let (tahun, bulan, tanggal) = sipil_dari_hari_unix(hari);
    (
        format!("{tahun:04}-{bulan:02}-{tanggal:02}T{jam:02}:{menit:02}:{detik:02}Z"),
        true,
    )
}

/// Konversi jumlah hari sejak 1970-01-01 ke (tahun, bulan, tanggal) kalender Gregorian (algoritma Hinnant).
fn sipil_dari_hari_unix(z: i64) -> (i64, u32, u32) {
    let z = z + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let tahun = y + if m <= 2 { 1 } else { 0 };
    (tahun, m as u32, d as u32)
}
