//! Modul akuisisi sensor dan pemutaran ulang cuplikan UCI (Bagian 8).
//!
//! Mendukung dua mode kerja wajib (Tabel 8.1):
//! 1. `Mode::Replay`: memutar cuplikan D3 yang ditanam/serial (`synthetic: false`).
//! 2. `Mode::Live`: membaca larik sensor nyata melalui ADC / I2C (mis. ADS1115).

use crate::model;

/// Dua mode operasi perangkat sesuai kontrak Lampiran A & Bagian 8.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ModeOperasi {
    Replay,
    Live,
}

impl ModeOperasi {
    pub fn as_str(&self) -> &'static str {
        match self {
            ModeOperasi::Replay => "replay",
            ModeOperasi::Live => "live",
        }
    }
}

/// Satu paket pembacaan sensor yang siap diteruskan ke `inferensi` dan `telemetry/raw`.
#[derive(Debug, Clone)]
pub struct SampelAkuisisi {
    pub mode: ModeOperasi,
    pub kode_kampanye: u8,
    pub nilai_adc: Vec<i32>,
    pub resistansi_kohm: Vec<f32>,
    pub vektor_fitur: [f32; model::JUMLAH_FITUR],
    pub sumber_cuplikan: Option<String>,
    pub valid_rentang: bool,
}

/// Nama kanal sensor baku selama satu sesi (Lampiran A.3.2).
pub const KANAL_SENSOR: [&str; 16] = [
    "s00", "s01", "s02", "s03", "s04", "s05", "s06", "s07",
    "s08", "s09", "s10", "s11", "s12", "s13", "s14", "s15",
];

/// Konversi aman dari pembacaan mentah $S_i$ ke resistansi $\text{k}\Omega = 40000 / S_i$.
/// Mengacu temuan `data/kartu_data_D3.md`: kanal S01–S08 pada D3 memiliki nilai <= 0,
/// sehingga nilai <= ambang minimum diklip agar tidak memicu pembagian nol / NaN.
pub fn konversi_kohm_aman(pembacaan_si: f32) -> f32 {
    const AMBANG_MIN_SI: f32 = 1.0; // Identik dengan min_si_klip = 1.0 di src/praproses.py & konfigurasi
    let aman = if pembacaan_si > AMBANG_MIN_SI {
        pembacaan_si
    } else {
        AMBANG_MIN_SI
    };
    40_000.0 / aman
}

/// Membaca satu cuplikan mode `replay` (mengambil vektor acuan tertanam dari D3).
pub fn baca_cuplikan_replay(indeks: usize) -> SampelAkuisisi {
    let daftar = &crate::vektor_acuan::VEKTOR_UJI;
    let idx = indeks % daftar.len();
    let fitur = daftar[idx].fitur;
    SampelAkuisisi {
        mode: ModeOperasi::Replay,
        kode_kampanye: daftar[idx].kode_kampanye,
        nilai_adc: vec![0; 16],
        resistansi_kohm: fitur[..16].to_vec(),
        vektor_fitur: fitur,
        sumber_cuplikan: Some(format!(
            "D3:vektor_acuan:id{:03}:kamp{}",
            daftar[idx].id, daftar[idx].kode_kampanye
        )),
        valid_rentang: true,
    }
}

/// Membaca larik sensor nyata melalui ADC/ADS1115 (kerangka M1 — driver I2C diikat di M7).
/// Untuk uji mandiri pasca-boot (Lampiran B.4 butir 1), mengembalikan status keterbacaan rentang.
pub fn baca_sensor_live_kerangka() -> SampelAkuisisi {
    // [PERLU VERIFIKASI]: Driver ADS1115 I2C nyata akan dihubungkan saat skema rangkaian
    // pengkondisian sinyal M7 ditetapkan.
    let adc_mentah = vec![1024_i32; 4];
    let kohm: Vec<f32> = adc_mentah.iter().map(|&v| konversi_kohm_aman(v as f32)).collect();
    let mut fitur = [0.0_f32; model::JUMLAH_FITUR];
    for (i, &r) in kohm.iter().enumerate().take(model::JUMLAH_FITUR) {
        fitur[i] = r;
    }

    let valid = adc_mentah.iter().all(|&v| (0..=32767).contains(&v));

    SampelAkuisisi {
        mode: ModeOperasi::Live,
        kode_kampanye: 0,
        nilai_adc: adc_mentah,
        resistansi_kohm: kohm,
        vektor_fitur: fitur,
        sumber_cuplikan: None,
        valid_rentang: valid,
    }
}
