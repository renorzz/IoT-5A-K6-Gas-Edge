//! Modul inferensi murni pada edge (Gambar 7.1).
//!
//! ATURAN ARSITEKTUR (Bagian 7.2):
//! Modul ini TIDAK BOLEH mengimpor `jaringan`, `telemetri`, `ota`, atau pustaka Wi-Fi/MQTT,
//! sehingga kesetaraan keluarannya terhadap Python (T-INF-01..03) dapat diuji tanpa jaringan.

use crate::model::{self, BobotMlpInt8};
use crate::vektor_acuan;
use log::info;
use std::time::Instant;

/// Pilihan kampanye model D3 saat inferensi.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[allow(dead_code)]
pub enum KampanyeD3 {
    EthyleneCo,
    EthyleneMethane,
}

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
    pub cpu_mhz: u32,
}

/// Hasil uji kesetaraan >= 100 vektor acuan pada papan terhadap simulasi int8 Python (T-INF-01).
#[derive(Debug, Clone, Copy)]
pub struct RingkasanUjiAcuan {
    pub jumlah_vektor: usize,
    pub selisih_maks_ppm: f32,
    pub selisih_rerata_ppm: f32,
    pub jumlah_melebihi_ambang: usize,
    pub lulus: bool,
}

/// Mengevaluasi satu MLP (80 -> 32 ReLU -> 1) terkuantisasi `int8` tanpa alokasi heap.
#[inline]
fn evaluasi_mlp_int8(x_norm: &[f32; model::JUMLAH_FITUR], b: &BobotMlpInt8) -> f32 {
    let mut a1 = [0.0_f32; model::JUMLAH_HIDDEN];
    for h in 0..model::JUMLAH_HIDDEN {
        let mut akm = 0.0_f32;
        let baris = &b.w1_q[h];
        for i in 0..model::JUMLAH_FITUR {
            akm += x_norm[i] * (baris[i] as f32);
        }
        let z1 = akm * b.w1_skala[h] + b.b1[h];
        a1[h] = if z1 > 0.0 { z1 } else { 0.0 };
    }

    let mut akm2 = 0.0_f32;
    for h in 0..model::JUMLAH_HIDDEN {
        akm2 += a1[h] * (b.w2_q[h] as f32);
    }
    let y = akm2 * b.w2_skala + b.b2;
    if y > 0.0 { y } else { 0.0 }
}

/// Menormalisasi 80 fitur masukan memakai parameter lipatan latih kampanye terkait.
#[inline]
fn normalisasi_fitur(
    masukan: &[f32; model::JUMLAH_FITUR],
    rerata: &[f32; model::JUMLAH_FITUR],
    skala: &[f32; model::JUMLAH_FITUR],
) -> [f32; model::JUMLAH_FITUR] {
    let mut x_norm = [0.0_f32; model::JUMLAH_FITUR];
    for i in 0..model::JUMLAH_FITUR {
        let sk = if skala[i].abs() > 1e-7 { skala[i] } else { 1.0 };
        x_norm[i] = (masukan[i] - rerata[i]) / sk;
    }
    x_norm
}

/// Menjalankan satu kali inferensi regresi P3/D3 pada papan (tanpa alokasi heap).
pub fn jalankan_inferensi(
    masukan: &[f32; model::JUMLAH_FITUR],
    kampanye: KampanyeD3,
) -> HasilInferensi {
    let mulai = Instant::now();

    let nilai_ppm = match kampanye {
        KampanyeD3::EthyleneCo => {
            let x_norm = normalisasi_fitur(
                masukan,
                &model::SKALER_CO_RERATA,
                &model::SKALER_CO_SKALA,
            );
            let co = evaluasi_mlp_int8(&x_norm, &model::MODEL_CO_DARI_CO);
            let eth = evaluasi_mlp_int8(&x_norm, &model::MODEL_ETH_DARI_CO);
            [co, 0.0_f32, eth]
        }
        KampanyeD3::EthyleneMethane => {
            let x_norm = normalisasi_fitur(
                masukan,
                &model::SKALER_CH4_RERATA,
                &model::SKALER_CH4_SKALA,
            );
            let ch4 = evaluasi_mlp_int8(&x_norm, &model::MODEL_CH4_DARI_CH4);
            let eth = evaluasi_mlp_int8(&x_norm, &model::MODEL_ETH_DARI_CH4);
            [0.0_f32, ch4, eth]
        }
    };

    HasilInferensi {
        nilai_ppm,
        latensi_us: mulai.elapsed().as_micros() as u64,
    }
}

/// Pemeriksaan inferensi untuk uji mandiri pasca-boot OTA (Lampiran B.4 butir 2).
pub fn verifikasi_self_test() -> bool {
    let hasil = jalankan_inferensi(&model::VEKTOR_SELF_TEST_MASUKAN, KampanyeD3::EthyleneCo);
    let mut selisih_maks = 0.0_f32;
    for t in 0..model::JUMLAH_TARGET {
        let selisih = (hasil.nilai_ppm[t] - model::VEKTOR_SELF_TEST_ACUAN[t]).abs();
        if selisih > selisih_maks {
            selisih_maks = selisih;
        }
    }
    selisih_maks <= model::AMBANG_SELISIH_SELF_TEST
}

/// Menjalankan 120 vektor uji acuan (Listing 7.2) dan mencetak baris CSV ke serial untuk T-INF-01/02.
pub fn jalankan_uji_vektor_acuan(cetak_baris_csv: bool) -> RingkasanUjiAcuan {
    let mut selisih_maks = 0.0_f32;
    let mut jumlah_selisih = 0.0_f64;
    let mut n_gagal = 0_usize;

    if cetak_baris_csv {
        info!("UJI_ACUAN_CSV_HEADER:id,kampanye,py_gas1,papan_gas1,py_eth,papan_eth,selisih_maks_baris,latensi_us");
    }

    for v in vektor_acuan::VEKTOR_UJI.iter() {
        let kamp = if v.kode_kampanye == 0 {
            KampanyeD3::EthyleneCo
        } else {
            KampanyeD3::EthyleneMethane
        };
        let h = jalankan_inferensi(&v.fitur, kamp);
        let papan_gas1 = if v.kode_kampanye == 0 {
            h.nilai_ppm[0]
        } else {
            h.nilai_ppm[1]
        };
        let papan_eth = h.nilai_ppm[2];

        let d1 = (papan_gas1 - v.y_py_int8_gas1).abs();
        let d2 = (papan_eth - v.y_py_int8_eth).abs();
        let d_baris = if d1 > d2 { d1 } else { d2 };

        if d_baris > selisih_maks {
            selisih_maks = d_baris;
        }
        jumlah_selisih += (d1 as f64) + (d2 as f64);
        if d_baris > vektor_acuan::AMBANG_SELISIH_ACUAN_PPM {
            n_gagal += 1;
        }

        if cetak_baris_csv {
            info!(
                "UJI_ACUAN_CSV:{},{},{:.6},{:.6},{:.6},{:.6},{:.6},{}",
                v.id,
                v.kode_kampanye,
                v.y_py_int8_gas1,
                papan_gas1,
                v.y_py_int8_eth,
                papan_eth,
                d_baris,
                h.latensi_us
            );
            if v.id % 20 == 19 {
                std::thread::sleep(std::time::Duration::from_millis(10));
            }
        }
    }

    let n = vektor_acuan::JUMLAH_VEKTOR_ACUAN;
    let selisih_rerata = (jumlah_selisih / ((2 * n) as f64)) as f32;

    RingkasanUjiAcuan {
        jumlah_vektor: n,
        selisih_maks_ppm: selisih_maks,
        selisih_rerata_ppm: selisih_rerata,
        jumlah_melebihi_ambang: n_gagal,
        lulus: n_gagal == 0,
    }
}

/// Mengukur sebaran waktu inferensi dari minimal 1000 pengulangan (T-INF-03).
/// Mencetak setiap baris pengulangan ke serial bila `cetak_baris_csv = true` untuk `waktu_inferensi.csv`.
pub fn ukur_waktu_inferensi(
    masukan: &[f32; model::JUMLAH_FITUR],
    pemanasan: usize,
    cpu_mhz: u32,
    cetak_baris_csv: bool,
) -> StatistikWaktuInferensi {
    const N_ULANG: usize = 1000;
    let mut sampel_us = vec![0_u64; N_ULANG];

    let dingin = jalankan_inferensi(core::hint::black_box(masukan), KampanyeD3::EthyleneCo);
    if cetak_baris_csv {
        info!("BENCH_COLD_CACHE_US:{}", dingin.latensi_us);
    }

    for _ in 0..pemanasan {
        let _ = core::hint::black_box(jalankan_inferensi(
            core::hint::black_box(masukan),
            KampanyeD3::EthyleneCo,
        ));
    }

    let cache_panas = pemanasan > 0;
    for slot in sampel_us.iter_mut() {
        let h = jalankan_inferensi(core::hint::black_box(masukan), KampanyeD3::EthyleneCo);
        *slot = h.latensi_us;
    }

    if cetak_baris_csv {
        info!("WAKTU_INF_CSV_HEADER:iterasi,latensi_us,cache_panas,cpu_mhz");
        for (idx, &us) in sampel_us.iter().enumerate() {
            info!("WAKTU_INF_CSV:{},{},{},{}", idx, us, cache_panas, cpu_mhz);
            if idx % 25 == 24 {
                std::thread::sleep(std::time::Duration::from_millis(10));
            }
        }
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
        cache_panas,
        cpu_mhz,
    }
}

/// Menghitung total ukuran memori bobot & skaler terkuantisasi di flash (byte).
pub const fn ukuran_bobot_byte() -> usize {
    core::mem::size_of_val(&model::SKALER_CO_RERATA)
        + core::mem::size_of_val(&model::SKALER_CO_SKALA)
        + core::mem::size_of_val(&model::SKALER_CH4_RERATA)
        + core::mem::size_of_val(&model::SKALER_CH4_SKALA)
        + 4 * core::mem::size_of::<BobotMlpInt8>()
}
