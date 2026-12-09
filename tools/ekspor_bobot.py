#!/usr/bin/env python3
"""Kuantisasi int8 simetris & pembangkit otomatis firmware/src/model.rs (Bagian 7.3, T-MOD-03).

ATURAN KERAS:
- Mengambil parameter langsung dari hasil/model_*_utama.joblib (bukan salin manual).
- Memeriksa anggaran memori (gerbang G3) terhadap `anggaran_bobot_byte` di konfigurasi.
- Membandingkan metrik Python f32 vs Simulasi int8 pada himpunan uji akhir beku (Tabel 7.2).
- Bersifat deterministik: menjalankan ulang menghasilkan SHA-256 `model.rs` yang identik.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np

ROOT_WS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_WS / "src"))
from latih import hitung_metrik_regresi, verifikasi_manifes_beku
from muat import muat_konfigurasi


def kuantisasi_simetris_int8_vektor(v: np.ndarray) -> tuple[np.ndarray, float]:
    """Kuantisasi int8 simetris pada rentang [-127, 127]."""
    v32 = np.asarray(v, dtype=np.float32)
    maks_abs = float(np.max(np.abs(v32)))
    skala = float(np.float32(maks_abs / 127.0)) if maks_abs > 1e-12 else 1.0
    q = np.clip(np.rint(v32 / np.float32(skala)), -127, 127).astype(np.int8)
    return q, skala


def kuantisasi_mlp_compact(bundel: dict[str, Any]) -> dict[str, Any]:
    """Mengkuantisasi model MLP (80 -> 32 ReLU -> 1) menjadi bobot int8 + skala f32."""
    mlp = bundel["model"]
    w1 = np.asarray(mlp.coefs_[0], dtype=np.float32)       # (80, 32)
    b1 = np.asarray(mlp.intercepts_[0], dtype=np.float32)  # (32,)
    w2 = np.asarray(mlp.coefs_[1][:, 0], dtype=np.float32) # (32,)
    b2 = float(np.float32(mlp.intercepts_[1][0]))

    n_fitur, n_hidden = w1.shape
    w1_q = np.zeros((n_hidden, n_fitur), dtype=np.int8)
    w1_skala = np.zeros((n_hidden,), dtype=np.float32)

    for h in range(n_hidden):
        q_row, sk = kuantisasi_simetris_int8_vektor(w1[:, h])
        w1_q[h, :] = q_row
        w1_skala[h] = np.float32(sk)

    w2_q, w2_skala = kuantisasi_simetris_int8_vektor(w2)

    return {
        "rerata": np.asarray(bundel["rerata"], dtype=np.float32),
        "skala": np.asarray(bundel["skala"], dtype=np.float32),
        "w1_q": w1_q,
        "w1_skala": w1_skala,
        "b1": b1,
        "w2_q": w2_q,
        "w2_skala": np.float32(w2_skala),
        "b2": np.float32(b2),
    }


def simulasi_inferensi_int8(X_mentah: np.ndarray, qm: dict[str, Any]) -> np.ndarray:
    """Simulasi aritmetika int8 persis seperti yang dijalankan di firmware/src/inferensi.rs."""
    x = np.asarray(X_mentah, dtype=np.float32)
    skala_aman = np.where(np.abs(qm["skala"]) > np.float32(1e-7), qm["skala"], np.float32(1.0))
    x_norm = ((x - qm["rerata"]) / skala_aman).astype(np.float32)

    # Lapis tersembunyi (32 neuron, ReLU)
    acc1 = x_norm @ qm["w1_q"].astype(np.float32).T
    z1 = acc1 * qm["w1_skala"] + qm["b1"]
    a1 = np.maximum(np.float32(0.0), z1).astype(np.float32)

    # Lapis keluaran (1 target, klip >= 0.0)
    acc2 = a1 @ qm["w2_q"].astype(np.float32)
    y = acc2 * qm["w2_skala"] + qm["b2"]
    return np.maximum(np.float32(0.0), y).astype(np.float32)


def fmt_array_f32(arr: np.ndarray, per_baris: int = 8) -> str:
    vals = [f"{float(v):.8e}_f32" for v in arr.ravel()]
    baris = [", ".join(vals[i : i + per_baris]) for i in range(0, len(vals), per_baris)]
    return "[\n    " + ",\n    ".join(baris) + ",\n]"


def fmt_array_i8(arr: np.ndarray, per_baris: int = 16) -> str:
    vals = [f"{int(v)}" for v in arr.ravel()]
    baris = [", ".join(vals[i : i + per_baris]) for i in range(0, len(vals), per_baris)]
    return "[" + ",\n        ".join(baris) + "]"


def fmt_matriks_i8(mat: np.ndarray) -> str:
    rows = [f"    {fmt_array_i8(mat[r])}" for r in range(mat.shape[0])]
    return "[\n" + ",\n".join(rows) + ",\n]"


def format_konstanta_model_rust(
    nama_const: str,
    qm: dict[str, Any],
    n_fitur: int,
    n_hidden: int,
) -> str:
    return (
        f"pub const {nama_const}: BobotMlpInt8 = BobotMlpInt8 {{\n"
        f"    w1_q: {fmt_matriks_i8(qm['w1_q'])},\n"
        f"    w1_skala: {fmt_array_f32(qm['w1_skala'])},\n"
        f"    b1: {fmt_array_f32(qm['b1'])},\n"
        f"    w2_q: {fmt_array_i8(qm['w2_q'])},\n"
        f"    w2_skala: {float(qm['w2_skala']):.8e}_f32,\n"
        f"    b2: {float(qm['b2']):.8e}_f32,\n"
        f"}};\n"
        f"// ({nama_const}: {n_hidden} neuron x {n_fitur} fitur)\n"
    )


def main() -> None:
    cfg = muat_konfigurasi()
    hasil_dir = ROOT_WS / "hasil"
    verifikasi_manifes_beku(hasil_dir)
    anggaran_byte = int(cfg["model"]["anggaran_bobot_byte"])
    seed = int(cfg["dataset"]["seed"])

    pasangan = [
        ("ethylene_CO", "co_ppm", "MODEL_CO_DARI_CO"),
        ("ethylene_CO", "ethylene_ppm", "MODEL_ETH_DARI_CO"),
        ("ethylene_methane", "methane_ppm", "MODEL_CH4_DARI_CH4"),
        ("ethylene_methane", "ethylene_ppm", "MODEL_ETH_DARI_CH4"),
    ]

    semua_qm: dict[str, dict[str, Any]] = {}
    skaler_kampanye: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    ringkasan_kuantisasi: dict[str, Any] = {}
    hash_sumber = hashlib.sha256()

    for kampanye, target_nama, nama_const in pasangan:
        joblib_path = hasil_dir / f"model_{kampanye}_{target_nama}_utama.joblib"
        hash_sumber.update(joblib_path.read_bytes())
        bundel = joblib.load(joblib_path)

        qm = kuantisasi_mlp_compact(bundel)
        semua_qm[nama_const] = qm
        if kampanye not in skaler_kampanye:
            skaler_kampanye[kampanye] = (qm["rerata"], qm["skala"])

        npz = np.load(hasil_dir / f"jendela_{kampanye}.npz")
        X_uji = npz["X_uji"]
        y_uji_all = npz["y_uji"]
        t_idx = 0 if target_nama in ("co_ppm", "methane_ppm") else 1
        y_uji = y_uji_all[:, t_idx]

        # Prediksi Python f32 vs Simulasi int8
        sk = bundel["rerata"], bundel["skala"]
        x_norm_f32 = (X_uji - sk[0]) / np.where(np.abs(sk[1]) > 1e-8, sk[1], 1.0)
        y_f32 = np.maximum(bundel["model"].predict(x_norm_f32), 0.0)
        y_int8 = simulasi_inferensi_int8(X_uji, qm)

        m_f32 = hitung_metrik_regresi(y_uji, y_f32)
        m_int8 = hitung_metrik_regresi(y_uji, y_int8)
        selisih_maks = float(np.max(np.abs(y_f32 - y_int8)))
        selisih_rerata = float(np.mean(np.abs(y_f32 - y_int8)))

        ringkasan_kuantisasi[f"{kampanye}__{target_nama}"] = {
            "sumber_model": str(joblib_path.relative_to(ROOT_WS)),
            "python_f32": m_f32,
            "simulasi_int8": m_int8,
            "selisih_kuantisasi_maks_ppm": selisih_maks,
            "selisih_kuantisasi_rerata_ppm": selisih_rerata,
        }

    # Hitung ukuran memori aktual & verifikasi gerbang mutu G3
    n_fitur = int(skaler_kampanye["ethylene_CO"][0].shape[0])
    n_hidden = int(semua_qm["MODEL_CO_DARI_CO"]["w1_q"].shape[0])
    ukuran_skaler = 2 * (n_fitur * 4 * 2)  # 2 kampanye * (rerata + skala) * f32
    ukuran_per_model = (n_hidden * n_fitur) + (n_hidden * 4) + (n_hidden * 4) + n_hidden + 4 + 4
    total_bobot_byte = ukuran_skaler + 4 * ukuran_per_model
    penyangga_kerja_byte = (n_fitur + n_hidden) * 4

    if total_bobot_byte > anggaran_byte:
        raise ValueError(
            f"Gerbang G3 GAGAL: ukuran bobot {total_bobot_byte} B > anggaran {anggaran_byte} B"
        )

    # Satu vektor acuan tertanam untuk uji mandiri pasca-boot OTA (Lampiran B.4 butir 2)
    npz_co = np.load(hasil_dir / "jendela_ethylene_CO.npz")
    idx_st = min(100, len(npz_co["X_uji"]) - 1)
    v_st = npz_co["X_uji"][idx_st]
    y_st_co = float(simulasi_inferensi_int8(v_st[None, :], semua_qm["MODEL_CO_DARI_CO"])[0])
    y_st_eth = float(simulasi_inferensi_int8(v_st[None, :], semua_qm["MODEL_ETH_DARI_CO"])[0])

    sha_gabungan = hash_sumber.hexdigest()

    # Bangkitkan firmware/src/model.rs secara deterministik
    lines: list[str] = [
        "// DIBANGKITKAN OTOMATIS OLEH tools/ekspor_bobot.py -- JANGAN DIEDIT MANUAL.",
        "// sumber_model : hasil/model_*_utama.joblib (4 model P3/D3)",
        f"// sha256_sumber: {sha_gabungan}",
        f"// seed         : {seed}",
        "// skema        : int8 simetris per neuron tersembunyi (MLP 80 -> 32 ReLU -> 1)",
        "",
        f"pub const MODEL_ID: &str = \"P3-D3-mlp-int8-v1\";",
        f"pub const MODEL_SHA256: &str = \"{sha_gabungan}\";",
        "",
        f"pub const JUMLAH_FITUR: usize = {n_fitur};",
        f"pub const JUMLAH_HIDDEN: usize = {n_hidden};",
        "pub const JUMLAH_TARGET: usize = 3;",
        "pub const NAMA_TARGET: [&str; JUMLAH_TARGET] = [\"co_ppm\", \"methane_ppm\", \"ethylene_ppm\"];",
        "",
        f"pub const ANGGARAN_BOBOT_BYTE: usize = {anggaran_byte};",
        "#[allow(dead_code)]",
        "pub const ANGGARAN_PENYANGGA_BYTE: usize = 16 * 1024;",
        "#[allow(dead_code)]",
        "pub const ANGGARAN_WAKTU_MS: f32 = 10.0;",
        "",
        "#[derive(Clone, Copy)]",
        "pub struct BobotMlpInt8 {",
        "    pub w1_q: [[i8; JUMLAH_FITUR]; JUMLAH_HIDDEN],",
        "    pub w1_skala: [f32; JUMLAH_HIDDEN],",
        "    pub b1: [f32; JUMLAH_HIDDEN],",
        "    pub w2_q: [i8; JUMLAH_HIDDEN],",
        "    pub w2_skala: f32,",
        "    pub b2: f32,",
        "}",
        "",
        f"pub const SKALER_CO_RERATA: [f32; JUMLAH_FITUR] = {fmt_array_f32(skaler_kampanye['ethylene_CO'][0])};",
        f"pub const SKALER_CO_SKALA: [f32; JUMLAH_FITUR] = {fmt_array_f32(skaler_kampanye['ethylene_CO'][1])};",
        "",
        f"pub const SKALER_CH4_RERATA: [f32; JUMLAH_FITUR] = {fmt_array_f32(skaler_kampanye['ethylene_methane'][0])};",
        f"pub const SKALER_CH4_SKALA: [f32; JUMLAH_FITUR] = {fmt_array_f32(skaler_kampanye['ethylene_methane'][1])};",
        "",
    ]

    for _, _, nama_const in pasangan:
        lines.append(format_konstanta_model_rust(nama_const, semua_qm[nama_const], n_fitur, n_hidden))

    lines.extend(
        [
            "/// Vektor acuan tertanam untuk uji mandiri pasca-boot OTA (Lampiran B.4 butir 2).",
            f"pub const VEKTOR_SELF_TEST_MASUKAN: [f32; JUMLAH_FITUR] = {fmt_array_f32(v_st)};",
            f"pub const VEKTOR_SELF_TEST_ACUAN: [f32; JUMLAH_TARGET] = [{y_st_co:.8e}_f32, 0.0_f32, {y_st_eth:.8e}_f32];",
            "pub const AMBANG_SELISIH_SELF_TEST: f32 = 0.05;",
            "",
        ]
    )

    model_rs_path = ROOT_WS / "firmware" / "src" / "model.rs"
    isi_rs = "\n".join(lines)
    model_rs_path.write_text(isi_rs, encoding="utf-8")

    sha_model_rs = hashlib.sha256(isi_rs.encode("utf-8")).hexdigest()
    (hasil_dir / "model_rs.sha256").write_text(
        f"{sha_model_rs}  firmware/src/model.rs\n", encoding="utf-8"
    )

    laporan_m4 = {
        "schema_version": "1.0",
        "sha256_sumber_model": sha_gabungan,
        "sha256_model_rs": sha_model_rs,
        "ukuran_bobot_aktual_byte": total_bobot_byte,
        "anggaran_bobot_byte": anggaran_byte,
        "penyangga_kerja_aktual_byte": penyangga_kerja_byte,
        "perbandingan_kuantisasi": ringkasan_kuantisasi,
    }
    (hasil_dir / "dampak_kuantisasi_M4.json").write_text(
        json.dumps(laporan_m4, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"Ekspor model.rs selesai: {model_rs_path}")
    print(f"SHA-256 firmware/src/model.rs: {sha_model_rs}")
    print(f"Ukuran bobot: {total_bobot_byte} B / {anggaran_byte} B | Penyangga kerja: {penyangga_kerja_byte} B")
    for k, v in ringkasan_kuantisasi.items():
        print(
            f"  [{k}] f32 MAE={v['python_f32']['mae']:.4f} -> int8 MAE={v['simulasi_int8']['mae']:.4f} "
            f"(selisih maks={v['selisih_kuantisasi_maks_ppm']:.5f} ppm)"
        )


if __name__ == "__main__":
    main()
