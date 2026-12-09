#!/usr/bin/env python3
"""Pembangkit >= 100 vektor uji acuan (termasuk kasus batas) untuk verifikasi papan (T-INF-01, T-INF-02).

Menghasilkan:
- hasil/vektor_acuan.csv (120 vektor uji dari himpunan uji akhir beku, lengkap dengan
  prediksi Python f32, simulasi int8, dan kategori kasus batas)
- firmware/src/vektor_acuan.rs (ditanam ke firmware untuk uji serial tanpa Wi-Fi)
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np

ROOT_WS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_WS / "tools"))
sys.path.insert(0, str(ROOT_WS / "src"))
from ekspor_bobot import kuantisasi_mlp_compact, simulasi_inferensi_int8
from latih import verifikasi_manifes_beku
from muat import muat_konfigurasi

# Ambang kesetaraan Python int8 vs Papan int8 dinyatakan SEBELUM pengujian (Bagian 7.4).
AMBANG_SELISIH_PAPAN_PPM = 0.05


def pilih_indeks_kasus_batas(X: np.ndarray, y: np.ndarray, kuota: int = 60) -> list[tuple[int, str]]:
    """Memilih indeks sampel secara deterministik mencakup ekstrem min/maks, level terjarang, dan kuantil."""
    terpilih: dict[int, str] = {}

    def tambah(idx: int, label: str) -> None:
        if idx not in terpilih and len(terpilih) < kuota:
            terpilih[int(idx)] = label

    # 1. Target min & max untuk gas utama (col 0) dan etilena (col 1)
    tambah(int(np.argmin(y[:, 0])), "target_gas1_min")
    tambah(int(np.argmax(y[:, 0])), "target_gas1_maks")
    tambah(int(np.argmin(y[:, 1])), "target_eth_min")
    tambah(int(np.argmax(y[:, 1])), "target_eth_maks")

    # 2. Level target terjarang pada himpunan uji (dibulatkan 1 desimal)
    nilai_unik, hitungan = np.unique(np.round(y[:, 0], 1), return_counts=True)
    urutan_jarang = np.argsort(hitungan)
    for u_idx in urutan_jarang[:5]:
        kandidat = np.where(np.round(y[:, 0], 1) == nilai_unik[u_idx])[0]
        if len(kandidat) > 0:
            tambah(int(kandidat[0]), "level_terjarang")

    # 3. Nilai fitur sensor ekstrem (min & max pada beberapa fitur)
    for f_idx in (0, 1, 16, 64):
        tambah(int(np.argmin(X[:, f_idx])), f"fitur_{f_idx}_min")
        tambah(int(np.argmax(X[:, f_idx])), f"fitur_{f_idx}_maks")

    # 4. Lengkapi sisa kuota dengan sampel merata sepanjang blok uji
    sisa = kuota - len(terpilih)
    if sisa > 0:
        grid = np.linspace(0, len(X) - 1, num=kuota * 2, dtype=int)
        for g in grid:
            tambah(int(g), "kuantil_uji")
            if len(terpilih) >= kuota:
                break

    return sorted(terpilih.items(), key=lambda kv: kv[0])


def main() -> None:
    cfg = muat_konfigurasi()
    hasil_dir = ROOT_WS / "hasil"
    verifikasi_manifes_beku(hasil_dir)

    konfig_kampanye = [
        ("ethylene_CO", 0, "co_ppm"),
        ("ethylene_methane", 1, "methane_ppm"),
    ]

    semua_baris: list[dict[str, Any]] = []
    for nama_k, kode_k, gas1_nama in konfig_kampanye:
        npz = np.load(hasil_dir / f"jendela_{nama_k}.npz")
        X_uji = npz["X_uji"]
        y_uji = npz["y_uji"]

        b_gas1 = joblib.load(hasil_dir / f"model_{nama_k}_{gas1_nama}_utama.joblib")
        b_eth = joblib.load(hasil_dir / f"model_{nama_k}_ethylene_ppm_utama.joblib")

        qm_gas1 = kuantisasi_mlp_compact(b_gas1)
        qm_eth = kuantisasi_mlp_compact(b_eth)

        sk1 = np.where(np.abs(b_gas1["skala"]) > 1e-8, b_gas1["skala"], 1.0)
        x_norm = (X_uji - b_gas1["rerata"]) / sk1
        y_f32_g1 = np.maximum(b_gas1["model"].predict(x_norm), 0.0)
        y_f32_eth = np.maximum(b_eth["model"].predict(x_norm), 0.0)
        y_i8_g1 = simulasi_inferensi_int8(X_uji, qm_gas1)
        y_i8_eth = simulasi_inferensi_int8(X_uji, qm_eth)

        pilihan = pilih_indeks_kasus_batas(X_uji, y_uji, kuota=60)
        for idx, kat in pilihan:
            semua_baris.append(
                {
                    "id_vektor": len(semua_baris),
                    "kampanye": nama_k,
                    "kode_kampanye": kode_k,
                    "indeks_uji": idx,
                    "kategori_kasus": kat,
                    "y_acuan_gas1": float(y_uji[idx, 0]),
                    "y_acuan_eth": float(y_uji[idx, 1]),
                    "y_py_f32_gas1": float(y_f32_g1[idx]),
                    "y_py_f32_eth": float(y_f32_eth[idx]),
                    "y_py_int8_gas1": float(y_i8_g1[idx]),
                    "y_py_int8_eth": float(y_i8_eth[idx]),
                    "fitur": X_uji[idx].astype(np.float32),
                }
            )

    # 1. Tulis hasil/vektor_acuan.csv
    csv_path = hasil_dir / "vektor_acuan.csv"
    n_fitur = len(semua_baris[0]["fitur"])
    header = [
        "id_vektor",
        "kampanye",
        "kode_kampanye",
        "indeks_uji",
        "kategori_kasus",
        "y_acuan_gas1",
        "y_acuan_eth",
        "y_py_f32_gas1",
        "y_py_f32_eth",
        "y_py_int8_gas1",
        "y_py_int8_eth",
    ] + [f"f{i:02d}" for i in range(n_fitur)]

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for b in semua_baris:
            row = [
                b["id_vektor"],
                b["kampanye"],
                b["kode_kampanye"],
                b["indeks_uji"],
                b["kategori_kasus"],
                f"{b['y_acuan_gas1']:.6f}",
                f"{b['y_acuan_eth']:.6f}",
                f"{b['y_py_f32_gas1']:.6f}",
                f"{b['y_py_f32_eth']:.6f}",
                f"{b['y_py_int8_gas1']:.6f}",
                f"{b['y_py_int8_eth']:.6f}",
            ] + [f"{float(v):.6e}" for v in b["fitur"]]
            w.writerow(row)

    # 2. Bangkitkan firmware/src/vektor_acuan.rs (pola Listing 7.2)
    rs_lines: list[str] = [
        "// DIBANGKITKAN OTOMATIS OLEH tools/buat_vektor_acuan.py -- JANGAN DIEDIT MANUAL.",
        "// Sumber: hasil/vektor_acuan.csv (120 vektor uji acuan, termasuk kasus batas T-INF-02)",
        "",
        "use crate::model::JUMLAH_FITUR;",
        "",
        f"pub const JUMLAH_VEKTOR_ACUAN: usize = {len(semua_baris)};",
        f"pub const AMBANG_SELISIH_ACUAN_PPM: f32 = {AMBANG_SELISIH_PAPAN_PPM:.4f}_f32;",
        "",
        "pub struct VektorAcuan {",
        "    pub id: usize,",
        "    pub kode_kampanye: u8, // 0 = ethylene_CO, 1 = ethylene_methane",
        "    pub y_py_int8_gas1: f32,",
        "    pub y_py_int8_eth: f32,",
        "    pub fitur: [f32; JUMLAH_FITUR],",
        "}",
        "",
        "pub const VEKTOR_UJI: [VektorAcuan; JUMLAH_VEKTOR_ACUAN] = [",
    ]

    for b in semua_baris:
        f_vals = ", ".join(f"{float(v):.6e}_f32" for v in b["fitur"])
        rs_lines.extend(
            [
                "    VektorAcuan {",
                f"        id: {b['id_vektor']},",
                f"        kode_kampanye: {b['kode_kampanye']},",
                f"        y_py_int8_gas1: {b['y_py_int8_gas1']:.8e}_f32,",
                f"        y_py_int8_eth: {b['y_py_int8_eth']:.8e}_f32,",
                f"        fitur: [{f_vals}],",
                "    },",
            ]
        )

    rs_lines.append("];")
    rs_lines.append("")

    rs_path = ROOT_WS / "firmware" / "src" / "vektor_acuan.rs"
    rs_path.write_text("\n".join(rs_lines), encoding="utf-8")

    print(f"Vektor acuan ditulis: {csv_path} ({len(semua_baris)} vektor)")
    print(f"Modul Rust ditulis  : {rs_path}")


if __name__ == "__main__":
    main()
