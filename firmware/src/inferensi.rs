//! Modul inferensi murni pada edge (Gambar 7.1).
//!
//! ATURAN ARSITEKTUR (Bagian 7.2):
//! Modul ini TIDAK BOLEH mengimpor `jaringan`, `telemetri`, `ota`, atau pustaka Wi-Fi/MQTT,
//! sehingga kesetaraan keluarannya terhadap Python (T-INF-01..03) dapat diuji tanpa jaringan.

use crate::model;
use std::time::Instant;

/// Hasil satu kali inferensi regresi P3/D3 pada papan.
#[derive(Debug, Clone, Copy)]
pub struct HasilInferensi {
    /// Prediksi konsentrasi (ppm) untuk [co_ppm, methane_ppm, ethylene_ppm].
    pub nilai_ppm: [f32; model::JUMLAH_TARGET],
    /// Waktu eksekusi inferensi dalam mikrodetik.
    pub latensi_us: u64,
}

/// Ringkasan statistik sebaran waktu inferensi dari >= 1000 pengulangan (Bagian 7.5).
#[derive(Debug, Clone, Copy)]
pub struct StatistikWaktuInferensi {
    pub jumlah_ulang: usize,
    pub median_us: u64,
    pub p95_us: u64,
    pub maks_us: u64,
    pub cache_panas: bool,
}

/// Menjalankan satu kali inferensi linier terkuantisasi `int8` tanpa alokasi heap.
pub fn jalankan_inferensi(masukan: &[f32; model::JUMLAH_FITUR]) -> HasilInferensi {
    let mulai = Instant::now();

    let mut fitur_norm = [0.0_f32; model::JUMLAH_FITUR];
    for i in 0..model::JUMLAH_FITUR {
        let skala = if model::FITUR_SKALA[i].abs() > f32::EPSILON {
            model::FITUR_SKALA[i]
        } else {
            1.0
        };
        fitur_norm[i] = (masukan[i] - model::FITUR_RERATA[i]) / skala;
    }

    let mut keluar = [0.0_f32; model::JUMLAH_TARGET];
    for t in 0..model::JUMLAH_TARGET {
        let mut akm = 0.0_f32;
        for i in 0..model::JUMLAH_FITUR {
            akm += fitur_norm[i] * (model::BOBOT_Q[t][i] as f32);
        }
        // Konsentrasi gas (ppm) tidak bernilai negatif.
        let y = akm * model::BOBOT_SKALA[t] + model::BIAS[t];
        keluar[t] = if y < 0.0 { 0.0 } else { y };
    }

    HasilInferensi {
        nilai_ppm: keluar,
        latensi_us: mulai.elapsed().as_micros() as u64,
    }
}

/// Pemeriksaan inferensi untuk uji mandiri pasca-boot OTA (Lampiran B.4 butir 2).
/// Mengembalikan `true` bila selisih maksimum terhadap keluaran acuan <= ambang.
pub fn verifikasi_self_test() -> bool {
    let hasil = jalankan_inferensi(&model::VEKTOR_SELF_TEST_MASUKAN);
    let mut selisih_maks = 0.0_f32;
    for t in 0..model::JUMLAH_TARGET {
        let selisih = (hasil.nilai_ppm[t] - model::VEKTOR_SELF_TEST_ACUAN[t]).abs();
        if selisih > selisih_maks {
            selisih_maks = selisih;
        }
    }
    selisih_maks <= model::AMBANG_SELISIH_SELF_TEST
}

/// Mengukur sebaran waktu inferensi dari minimal 1000 pengulangan (T-INF-03).
/// Menggunakan buffer tetap di stack (tanpa alokasi dinamis saat pengukuran).
pub fn ukur_waktu_inferensi(masukan: &[f32; model::JUMLAH_FITUR], pemanasan: usize) -> StatistikWaktuInferensi {
    const N_ULANG: usize = 1000;
    let mut sampel_us = [0_u64; N_ULANG];

    for _ in 0..pemanasan {
        let _ = core::hint::black_box(jalankan_inferensi(core::hint::black_box(masukan)));
    }

    for slot in sampel_us.iter_mut() {
        let h = jalankan_inferensi(core::hint::black_box(masukan));
        *slot = h.latensi_us;
    }

    sampel_us.sort_unstable();
    let median_us = sampel_us[N_ULANG / 2];
    let idx_p95 = ((N_ULANG as f32) * 0.95) as usize;
    let p95_us = sampel_us[idx_p95.min(N_ULANG - 1)];
    let maks_us = sampel_us[N_ULANG - 1];

    StatistikWaktuInferensi {
        jumlah_ulang: N_ULANG,
        median_us,
        p95_us,
        maks_us,
        cache_panas: pemanasan > 0,
    }
}

/// Menghitung perkiraan ukuran memori bobot (byte) di flash dari tipe `model.rs`.
pub const fn ukuran_bobot_byte() -> usize {
    core::mem::size_of_val(&model::FITUR_RERATA)
        + core::mem::size_of_val(&model::FITUR_SKALA)
        + core::mem::size_of_val(&model::BOBOT_Q)
        + core::mem::size_of_val(&model::BOBOT_SKALA)
        + core::mem::size_of_val(&model::BIAS)
}
