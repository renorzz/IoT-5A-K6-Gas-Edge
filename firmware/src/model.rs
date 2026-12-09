//! Placeholder struktur model hasil bangkitan `tools/ekspor_bobot.py` (M4).
//!
//! ATURAN KERAS (Bagian 7.3):
//! Berkas ini nantinya DIBANGKITKAN OTOMATIS oleh `tools/ekspor_bobot.py`
//! setelah model P3/D3 selesai dilatih dan dikuantisasi di Python (M3–M4).
//! DILARANG menyalin bobot secara manual.
//!
//! Nilai di bawah adalah placeholder struktural (nol) untuk kerangka M1 agar
//! firmware dapat dikompilasi dan diuji pemisahan modulnya sebelum M4.

/// Pengenal model dan status hash bobot (diisi otomatis oleh ekspor_bobot.py).
pub const MODEL_ID: &str = "P3-D3-belum-dilatih";
pub const MODEL_SHA256: &str = "0000000000000000000000000000000000000000000000000000000000000000";

/// Dimensi fitur dan keluaran regresi P3/D3:
/// 16 kanal sensor (placeholder 1 fitur per kanal sebelum ekstraksi jendela M3 ditetapkan).
pub const JUMLAH_FITUR: usize = 16;
/// 3 target konsentrasi (ppm) pada D3: [CO, Metana, Etilena].
pub const JUMLAH_TARGET: usize = 3;

/// Nama target regresi sesuai kampanye D3 (ethylene_CO.txt & ethylene_methane.txt).
pub const NAMA_TARGET: [&str; JUMLAH_TARGET] = ["co_ppm", "methane_ppm", "ethylene_ppm"];

/// Anggaran memori rancangan (Bagian 7.3.1 — diverifikasi ulang pada gerbang G3).
pub const ANGGARAN_BOBOT_BYTE: usize = 64 * 1024;
#[allow(dead_code)]
pub const ANGGARAN_PENYANGGA_BYTE: usize = 16 * 1024;
#[allow(dead_code)]
pub const ANGGARAN_WAKTU_MS: f32 = 10.0;

/// Parameter penskalaan fitur (diisi HANYA dari lipatan latih pada M3–M4).
pub const FITUR_RERATA: [f32; JUMLAH_FITUR] = [0.0; JUMLAH_FITUR];
pub const FITUR_SKALA: [f32; JUMLAH_FITUR] = [1.0; JUMLAH_FITUR];

/// Bobot terkuantisasi int8 simetris dan skala dekuantisasinya.
pub const BOBOT_Q: [[i8; JUMLAH_FITUR]; JUMLAH_TARGET] = [[0; JUMLAH_FITUR]; JUMLAH_TARGET];
pub const BOBOT_SKALA: [f32; JUMLAH_TARGET] = [1.0; JUMLAH_TARGET];
pub const BIAS: [f32; JUMLAH_TARGET] = [0.0; JUMLAH_TARGET];

/// Satu vektor acuan tertanam untuk uji mandiri pasca-boot OTA (Lampiran B.4 butir 2).
/// Nilai aktual dan keluaran acuan akan diisi oleh `tools/ekspor_bobot.py`.
pub const VEKTOR_SELF_TEST_MASUKAN: [f32; JUMLAH_FITUR] = [1.0; JUMLAH_FITUR];
pub const VEKTOR_SELF_TEST_ACUAN: [f32; JUMLAH_TARGET] = [0.0; JUMLAH_TARGET];
pub const AMBANG_SELISIH_SELF_TEST: f32 = 0.01;
