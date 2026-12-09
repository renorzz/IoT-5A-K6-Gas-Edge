//! Modul klien OTA 10-keadaan dan manajemen slot A/B (Bagian 10 & Lampiran B).
//!
//! Menjamin seluruh prinsip rancangan O1–O5:
//! - O1: Dua slot (A/B), menulis hanya ke slot pasif.
//! - O2: Verifikasi SHA-256 penuh dari flash sebelum `esp_ota_set_boot_partition`.
//! - O3: Uji mandiri 3-langkah pasca-boot + watchdog rollback (`T-OTA-04`, `T-OTA-05`).
//! - O4: Anti-downgrade (`fw_version_code` monoton naik kecuali `allow_downgrade`).
//! - O5: Melaporkan setiap transisi pada `ota/status` sesuai Tabel B.2.
//! - Penulisan potongan idempoten (`seq * chunk_size_byte`) via `esp_ota_write_with_offset` (`T-OTA-07`).

use crate::akuisisi::ModeOperasi;
use crate::telemetri::{stempel_waktu_utc_iso8601, KonteksTelemetri, SCHEMA_VERSION};
use base64::Engine as _;
use esp_idf_svc::ota::{EspOta, SlotState};
use esp_idf_svc::sys::{
    esp, esp_ota_abort, esp_ota_begin, esp_ota_end, esp_ota_get_next_update_partition,
    esp_ota_handle_t, esp_ota_set_boot_partition, esp_ota_write_with_offset, esp_partition_read,
    esp_partition_t, EspError,
};
use log::{error, info, warn};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::ptr;
use std::time::{Duration, Instant};

/// Kode versi numerik monoton untuk anti-downgrade (O4).
pub const FW_VERSION_CODE_BERJALAN: u32 = 1;

/// Sepuluh keadaan mesin OTA yang wajib dipakai persis pada medan `state` (Gambar 10.1 & Tabel B.2).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[allow(non_camel_case_types)]
pub enum OtaState {
    IDLE,
    OFFERED,
    DOWNLOADING,
    VERIFYING,
    READY_TO_BOOT,
    REBOOTING,
    SELF_TEST,
    CONFIRMED,
    FAILED,
    ROLLED_BACK,
}

impl OtaState {
    #[allow(dead_code)]
    pub fn as_str(&self) -> &'static str {
        match self {
            OtaState::IDLE => "IDLE",
            OtaState::OFFERED => "OFFERED",
            OtaState::DOWNLOADING => "DOWNLOADING",
            OtaState::VERIFYING => "VERIFYING",
            OtaState::READY_TO_BOOT => "READY_TO_BOOT",
            OtaState::REBOOTING => "REBOOTING",
            OtaState::SELF_TEST => "SELF_TEST",
            OtaState::CONFIRMED => "CONFIRMED",
            OtaState::FAILED => "FAILED",
            OtaState::ROLLED_BACK => "ROLLED_BACK",
        }
    }
}

/// Nilai `alasan` yang diizinkan oleh Tabel B.2.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[allow(non_camel_case_types, dead_code)]
pub enum OtaAlasan {
    KampanyeSelesai,
    KampanyeDibatalkan,
    RollbackSelesai,
    ManifesTidakSah,
    VersiTurun,
    UkuranMelebihiSlot,
    UnduhTidakLengkap,
    HashTidakCocok,
    TulisFlashGagal,
    SelfTestGagal,
    SelfTestTimeout,
    BootGagalWatchdog,
}

impl OtaAlasan {
    pub fn as_str(&self) -> &'static str {
        match self {
            OtaAlasan::KampanyeSelesai => "kampanye_selesai",
            OtaAlasan::KampanyeDibatalkan => "kampanye_dibatalkan",
            OtaAlasan::RollbackSelesai => "rollback_selesai",
            OtaAlasan::ManifesTidakSah => "manifes_tidak_sah",
            OtaAlasan::VersiTurun => "versi_turun",
            OtaAlasan::UkuranMelebihiSlot => "ukuran_melebihi_slot",
            OtaAlasan::UnduhTidakLengkap => "unduh_tidak_lengkap",
            OtaAlasan::HashTidakCocok => "hash_tidak_cocok",
            OtaAlasan::TulisFlashGagal => "tulis_flash_gagal",
            OtaAlasan::SelfTestGagal => "self_test_gagal",
            OtaAlasan::SelfTestTimeout => "self_test_timeout",
            OtaAlasan::BootGagalWatchdog => "boot_gagal_watchdog",
        }
    }
}

/// Manifes OTA dari `ota/offer` sesuai Listing B.1.
#[derive(Debug, Clone, Deserialize)]
#[allow(dead_code)]
pub struct ManifesOta {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub ts: String,
    pub fw_version: String,
    pub fw_version_code: u32,
    pub fw_sha256: String,
    pub fw_size_byte: u32,
    pub chunk_size_byte: u32,
    pub chunk_count: u32,
    pub chunk_encoding: String,
    pub min_fw_version_code: u32,
    pub allow_downgrade: bool,
    pub timeout_unduh_s: u64,
    pub timeout_self_test_s: u64,
}

/// Potongan biner dari `ota/chunk` sesuai Listing B.2.
#[derive(Debug, Clone, Deserialize)]
pub struct PotonganOta {
    pub schema_version: String,
    pub campaign_id: String,
    pub device_id: String,
    pub seq: u32,
    pub total: u32,
    pub data: String,
    pub chunk_sha256: String,
}

/// Muatan `ota/status` sesuai Listing B.3.
#[derive(Debug, Serialize)]
pub struct MuatanOtaStatus {
    pub schema_version: String,
    pub device_id: String,
    pub msg_id: String,
    pub ts: String,
    pub ts_sync: bool,
    pub uptime_ms: u64,
    pub campaign_id: String,
    pub state: OtaState,
    pub state_sebelumnya: OtaState,
    pub alasan: Option<String>,
    pub chunk_diterima: u32,
    pub chunk_total: u32,
    pub fw_version_berjalan: String,
    pub fw_version_sasaran: String,
    pub slot_aktif: String,
    pub slot_sasaran: String,
}

/// Muatan `ota/ack` sesuai Lampiran B.3.
#[derive(Debug, Serialize)]
pub struct MuatanOtaAck {
    pub campaign_id: String,
    pub seq: u32,
    pub diterima: bool,
    pub chunk_hash_cocok: bool,
}

/// Penjaga RAII untuk sesi penulisan slot pasif ESP-IDF.
struct SesiFlashOta {
    partisi_pasif: *const esp_partition_t,
    handle: esp_ota_handle_t,
    selesai: bool,
}

impl SesiFlashOta {
    fn mulai(fw_size_byte: usize) -> Result<Self, EspError> {
        let partisi_pasif = unsafe { esp_ota_get_next_update_partition(ptr::null()) };
        if partisi_pasif.is_null() {
            return Err(EspError::from_infallible::<{ esp_idf_svc::sys::ESP_ERR_NOT_FOUND }>());
        }
        let mut handle: esp_ota_handle_t = 0;
        esp!(unsafe { esp_ota_begin(partisi_pasif, fw_size_byte, &mut handle) })?;
        Ok(Self {
            partisi_pasif,
            handle,
            selesai: false,
        })
    }

    fn ukuran_slot_byte(&self) -> u32 {
        unsafe { (*self.partisi_pasif).size }
    }

    /// Penulisan potongan **idempoten** pada offset tetap `seq * chunk_size_byte` (Lampiran B.2).
    fn tulis_offset(&self, offset: u32, data: &[u8]) -> Result<(), EspError> {
        esp!(unsafe {
            esp_ota_write_with_offset(self.handle, data.as_ptr() as *const _, data.len(), offset)
        })
    }

    /// Membaca kembali seluruh biner dari partisi pasif untuk verifikasi SHA-256 pra-boot (O2).
    fn hitung_sha256_flash(&self, total_byte: usize) -> Result<String, EspError> {
        let mut hasher = Sha256::new();
        let mut buf = [0_u8; 4096];
        let mut offset = 0_usize;

        while offset < total_byte {
            let baca = (total_byte - offset).min(buf.len());
            esp!(unsafe {
                esp_partition_read(
                    self.partisi_pasif,
                    offset,
                    buf.as_mut_ptr() as *mut _,
                    baca,
                )
            })?;
            hasher.update(&buf[..baca]);
            offset += baca;
        }

        let digest = hasher.finalize();
        Ok(format_hex_lower(&digest))
    }

    fn aktifkan_boot(mut self) -> Result<(), EspError> {
        esp!(unsafe { esp_ota_end(self.handle) })?;
        esp!(unsafe { esp_ota_set_boot_partition(self.partisi_pasif) })?;
        self.selesai = true;
        Ok(())
    }
}

impl Drop for SesiFlashOta {
    fn drop(&mut self) {
        if !self.selesai {
            unsafe {
                let _ = esp_ota_abort(self.handle);
            }
        }
    }
}

/// Pengelola mesin keadaan klien OTA 10-state.
pub struct PengelolaOta {
    pub state: OtaState,
    pub state_sebelumnya: OtaState,
    pub slot_aktif: String,
    pub slot_sasaran: String,
    pub campaign_id: String,
    pub fw_version_sasaran: String,
    manifes_aktif: Option<ManifesOta>,
    sesi_flash: Option<SesiFlashOta>,
    potongan_diterima: Vec<bool>,
    jumlah_unik: u32,
    mulai_unduh: Option<Instant>,
}

impl PengelolaOta {
    pub fn new(slot_aktif: impl Into<String>, slot_sasaran: impl Into<String>) -> Self {
        Self {
            state: OtaState::IDLE,
            state_sebelumnya: OtaState::IDLE,
            slot_aktif: slot_aktif.into(),
            slot_sasaran: slot_sasaran.into(),
            campaign_id: String::new(),
            fw_version_sasaran: crate::telemetri::FW_VERSION.to_string(),
            manifes_aktif: None,
            sesi_flash: None,
            potongan_diterima: Vec::new(),
            jumlah_unik: 0,
            mulai_unduh: None,
        }
    }

    /// Menentukan apakah slot berjalan saat ini berstatus `Unverified` (boot pertama OTA -> `SELF_TEST`).
    pub fn cek_apakah_pending_verify(ota_hal: &EspOta) -> bool {
        match ota_hal.get_running_slot() {
            Ok(slot) => matches!(slot.state, SlotState::Unverified),
            Err(e) => {
                warn!("Gagal memeriksa status slot OTA berjalan: {e:?}");
                false
            }
        }
    }

    pub fn susun_status(&self, ctx: &KonteksTelemetri, alasan: Option<OtaAlasan>) -> MuatanOtaStatus {
        let (ts, ts_sync) = stempel_waktu_utc_iso8601();
        let total = self.manifes_aktif.as_ref().map(|m| m.chunk_count).unwrap_or(0);
        MuatanOtaStatus {
            schema_version: SCHEMA_VERSION.to_string(),
            device_id: ctx.device_id.clone(),
            msg_id: ctx.next_msg_id(Some("ota")),
            ts,
            ts_sync,
            uptime_ms: ctx.uptime_ms(),
            campaign_id: self.campaign_id.clone(),
            state: self.state,
            state_sebelumnya: self.state_sebelumnya,
            alasan: alasan.map(|a| a.as_str().to_string()),
            chunk_diterima: self.jumlah_unik,
            chunk_total: total,
            fw_version_berjalan: ctx.fw_version.clone(),
            fw_version_sasaran: self.fw_version_sasaran.clone(),
            slot_aktif: self.slot_aktif.clone(),
            slot_sasaran: self.slot_sasaran.clone(),
        }
    }

    fn pindah_state(&mut self, baru: OtaState) {
        self.state_sebelumnya = self.state;
        self.state = baru;
    }

    fn reset_sesi_ke_idle(&mut self) {
        self.sesi_flash = None;
        self.manifes_aktif = None;
        self.potongan_diterima.clear();
        self.jumlah_unik = 0;
        self.mulai_unduh = None;
        self.pindah_state(OtaState::IDLE);
    }

    /// Memproses pesan `ota/offer` (Tabel B.1).
    /// Mengembalikan daftar pesan `ota/status` yang wajib diterbitkan secara berurutan.
    pub fn tangani_offer(&mut self, ctx: &KonteksTelemetri, manifes: ManifesOta) -> Vec<MuatanOtaStatus> {
        let mut keluaran = Vec::new();

        self.campaign_id = manifes.campaign_id.clone();
        self.fw_version_sasaran = manifes.fw_version.clone();
        self.pindah_state(OtaState::OFFERED);
        keluaran.push(self.susun_status(ctx, None));

        // 1. Validasi bentuk manifes
        if manifes.schema_version != SCHEMA_VERSION
            || manifes.device_id != ctx.device_id
            || manifes.chunk_encoding != "base64"
            || manifes.fw_size_byte == 0
            || manifes.chunk_size_byte == 0
            || manifes.chunk_count == 0
        {
            self.pindah_state(OtaState::FAILED);
            keluaran.push(self.susun_status(ctx, Some(OtaAlasan::ManifesTidakSah)));
            self.reset_sesi_ke_idle();
            keluaran.push(self.susun_status(ctx, Some(OtaAlasan::KampanyeDibatalkan)));
            return keluaran;
        }

        // 2. Anti-downgrade & min_fw_version_code (O4, T-OTA-06)
        if FW_VERSION_CODE_BERJALAN < manifes.min_fw_version_code
            || (!manifes.allow_downgrade && manifes.fw_version_code <= FW_VERSION_CODE_BERJALAN)
        {
            self.pindah_state(OtaState::FAILED);
            keluaran.push(self.susun_status(ctx, Some(OtaAlasan::VersiTurun)));
            self.reset_sesi_ke_idle();
            keluaran.push(self.susun_status(ctx, Some(OtaAlasan::KampanyeDibatalkan)));
            return keluaran;
        }

        // 3. Periksa ukuran partisi pasif sebelum menghapus slot (Tabel B.1)
        let partisi_pasif = unsafe { esp_ota_get_next_update_partition(ptr::null()) };
        if partisi_pasif.is_null() {
            self.pindah_state(OtaState::FAILED);
            keluaran.push(self.susun_status(ctx, Some(OtaAlasan::TulisFlashGagal)));
            self.reset_sesi_ke_idle();
            return keluaran;
        }
        let ukuran_slot = unsafe { (*partisi_pasif).size };
        if manifes.fw_size_byte > ukuran_slot {
            self.pindah_state(OtaState::FAILED);
            keluaran.push(self.susun_status(ctx, Some(OtaAlasan::UkuranMelebihiSlot)));
            self.reset_sesi_ke_idle();
            return keluaran;
        }

        // 4. Mulai penulisan ke slot pasif (esp_ota_begin menghapus slot pasif)
        match SesiFlashOta::mulai(manifes.fw_size_byte as usize) {
            Ok(sesi) => {
                if manifes.fw_size_byte > sesi.ukuran_slot_byte() {
                    self.pindah_state(OtaState::FAILED);
                    keluaran.push(self.susun_status(ctx, Some(OtaAlasan::UkuranMelebihiSlot)));
                    self.reset_sesi_ke_idle();
                    return keluaran;
                }
                self.potongan_diterima = vec![false; manifes.chunk_count as usize];
                self.jumlah_unik = 0;
                self.manifes_aktif = Some(manifes);
                self.sesi_flash = Some(sesi);
                self.mulai_unduh = Some(Instant::now());
                self.pindah_state(OtaState::DOWNLOADING);
                keluaran.push(self.susun_status(ctx, None));
            }
            Err(e) => {
                error!("esp_ota_begin gagal: {e:?}");
                self.pindah_state(OtaState::FAILED);
                keluaran.push(self.susun_status(ctx, Some(OtaAlasan::TulisFlashGagal)));
                self.reset_sesi_ke_idle();
            }
        }

        keluaran
    }

    /// Memproses potongan biner `ota/chunk` secara idempoten (T-OTA-07).
    /// Mengembalikan `(Option<MuatanOtaAck>, Vec<MuatanOtaStatus>, bool siap_reboot)`.
    pub fn tangani_chunk(
        &mut self,
        ctx: &KonteksTelemetri,
        potongan: PotonganOta,
    ) -> (Option<MuatanOtaAck>, Vec<MuatanOtaStatus>, bool) {
        let mut status_list = Vec::new();
        if self.state != OtaState::DOWNLOADING {
            return (None, status_list, false);
        }

        let Some(manifes) = self.manifes_aktif.as_ref() else {
            return (None, status_list, false);
        };
        if potongan.schema_version != SCHEMA_VERSION
            || potongan.campaign_id != manifes.campaign_id
            || potongan.device_id != ctx.device_id
            || potongan.total != manifes.chunk_count
            || potongan.seq >= manifes.chunk_count
        {
            return (None, status_list, false);
        }

        // Dekode base64 & verifikasi hash potongan
        let Ok(biner) = base64::engine::general_purpose::STANDARD.decode(&potongan.data) else {
            let ack = MuatanOtaAck {
                campaign_id: manifes.campaign_id.clone(),
                seq: potongan.seq,
                diterima: false,
                chunk_hash_cocok: false,
            };
            return (Some(ack), status_list, false);
        };

        let hash_potongan = format_hex_lower(&Sha256::digest(&biner));
        let hash_cocok = hash_potongan.eq_ignore_ascii_case(&potongan.chunk_sha256);
        if !hash_cocok {
            let ack = MuatanOtaAck {
                campaign_id: manifes.campaign_id.clone(),
                seq: potongan.seq,
                diterima: false,
                chunk_hash_cocok: false,
            };
            return (Some(ack), status_list, false);
        }

        // Hitung offset tetap dari `seq * chunk_size_byte` (idempoten pada duplikat/out-of-order)
        let offset = potongan.seq * manifes.chunk_size_byte;
        let tulis_res = {
            let Some(sesi) = self.sesi_flash.as_ref() else {
                return (None, status_list, false);
            };
            sesi.tulis_offset(offset, &biner)
        };

        if let Err(e) = tulis_res {
            error!("Gagal tulis offset {offset} ke flash: {e:?}");
            self.pindah_state(OtaState::FAILED);
            status_list.push(self.susun_status(ctx, Some(OtaAlasan::TulisFlashGagal)));
            self.reset_sesi_ke_idle();
            return (None, status_list, false);
        }

        let idx = potongan.seq as usize;
        if !self.potongan_diterima[idx] {
            self.potongan_diterima[idx] = true;
            self.jumlah_unik += 1;
        }

        let ack = MuatanOtaAck {
            campaign_id: manifes.campaign_id.clone(),
            seq: potongan.seq,
            diterima: true,
            chunk_hash_cocok: true,
        };

        // Jika seluruh potongan telah diterima, lanjutkan ke VERIFYING -> READY_TO_BOOT (O2)
        if self.jumlah_unik == manifes.chunk_count {
            let total_byte = manifes.fw_size_byte as usize;
            let target_sha = manifes.fw_sha256.clone();

            self.pindah_state(OtaState::VERIFYING);
            status_list.push(self.susun_status(ctx, None));

            let sha_res = {
                let Some(sesi) = self.sesi_flash.as_ref() else {
                    return (Some(ack), status_list, false);
                };
                sesi.hitung_sha256_flash(total_byte)
            };

            let sha_aktual = match sha_res {
                Ok(h) => h,
                Err(e) => {
                    error!("Gagal baca ulang flash untuk verifikasi SHA-256: {e:?}");
                    self.pindah_state(OtaState::FAILED);
                    status_list.push(self.susun_status(ctx, Some(OtaAlasan::TulisFlashGagal)));
                    self.reset_sesi_ke_idle();
                    return (Some(ack), status_list, false);
                }
            };

            if !sha_aktual.eq_ignore_ascii_case(&target_sha) {
                warn!("SHA-256 OTA tidak cocok! diharapkan={target_sha}, aktual={sha_aktual}");
                self.pindah_state(OtaState::FAILED);
                status_list.push(self.susun_status(ctx, Some(OtaAlasan::HashTidakCocok)));
                self.reset_sesi_ke_idle();
                status_list.push(self.susun_status(ctx, Some(OtaAlasan::KampanyeDibatalkan)));
                return (Some(ack), status_list, false);
            }

            if let Some(sesi_owned) = self.sesi_flash.take() {
                if let Err(e) = sesi_owned.aktifkan_boot() {
                    error!("Gagal menandai slot pasif bootable: {e:?}");
                    self.pindah_state(OtaState::FAILED);
                    status_list.push(self.susun_status(ctx, Some(OtaAlasan::TulisFlashGagal)));
                    self.reset_sesi_ke_idle();
                    return (Some(ack), status_list, false);
                }
            }

            self.pindah_state(OtaState::READY_TO_BOOT);
            status_list.push(self.susun_status(ctx, None));

            self.pindah_state(OtaState::REBOOTING);
            status_list.push(self.susun_status(ctx, None));

            return (Some(ack), status_list, true);
        }

        (Some(ack), status_list, false)
    }

    /// Memeriksa batas waktu unduh pada keadaan `DOWNLOADING` (T-OTA-03).
    pub fn periksa_timeout_unduh(&mut self, ctx: &KonteksTelemetri) -> Vec<MuatanOtaStatus> {
        let mut status_list = Vec::new();
        if self.state != OtaState::DOWNLOADING {
            return status_list;
        }
        if let (Some(mulai), Some(manifes)) = (self.mulai_unduh, self.manifes_aktif.as_ref()) {
            let batas = Duration::from_secs(manifes.timeout_unduh_s.max(5));
            if mulai.elapsed() > batas {
                warn!("Batas waktu unduhan OTA habis ({:?})", batas);
                self.pindah_state(OtaState::FAILED);
                status_list.push(self.susun_status(ctx, Some(OtaAlasan::UnduhTidakLengkap)));
                self.reset_sesi_ke_idle();
                status_list.push(self.susun_status(ctx, Some(OtaAlasan::KampanyeDibatalkan)));
            }
        }
        status_list
    }
}

/// Menjalankan 3 pemeriksaan uji mandiri pasca-boot (Lampiran B.4):
/// 1. Pembacaan perangkat keras (ADC dalam rentang wajar).
/// 2. Inferensi atas 1 vektor acuan tertanam menghasilkan keluaran cocok.
/// 3. Jaringan & MQTT terbentuk (diterima sebagai argumen dari loop jaringan).
pub fn jalankan_self_test_lokal() -> bool {
    let sampel = crate::akuisisi::baca_sensor_live_kerangka();
    if sampel.mode != ModeOperasi::Live || !sampel.valid_rentang {
        error!("Self-test OTA gagal pada langkah 1 (pembacaan ADC/perangkat keras).");
        return false;
    }

    if !crate::inferensi::verifikasi_self_test() {
        error!("Self-test OTA gagal pada langkah 2 (inferensi vektor acuan).");
        return false;
    }

    info!("Self-test OTA langkah 1 (ADC) dan 2 (inferensi acuan) LULUS.");
    true
}

fn format_hex_lower(bytes: &[u8]) -> String {
    let mut s = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        use std::fmt::Write as _;
        let _ = write!(&mut s, "{b:02x}");
    }
    s
}
