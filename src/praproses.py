#!/usr/bin/env python3
"""Pra-pemrosesan bebas kebocoran data untuk P3 / D3 (Bagian 5.3.2 & Bagian 6.2.3).

Menjamin:
1. Konversi aman kOhm = 40000 / max(S_i, min_si_klip) atas temuan nilai S_i <= 0.
2. Pembentukan jendela waktu HANYA di dalam blok kontinu masing-masing (tidak pernah menyeberangi jeda).
3. Parameter penskalaan (`mean`, `std`) dihitung HANYA dari lipatan latih (`T-VAL-03`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muat import ROOT_WS, baca_kampanye_chunked, muat_konfigurasi, verifikasi_sha256_berkas


@dataclass(frozen=True)
class RentangBlok:
    """Rentang indeks baris [mulai, akhir) pada deret waktu kontinu."""

    mulai: int
    akhir: int


class PenskalaDariLipatan:
    """StandardScaler yang hanya boleh di-fit pada data latih (mencegah kebocoran penskalaan)."""

    def __init__(self, eps: float = 1e-8) -> None:
        self.eps = eps
        self.rerata_: np.ndarray | None = None
        self.skala_: np.ndarray | None = None

    def fit(self, X_latih: np.ndarray) -> "PenskalaDariLipatan":
        self.rerata_ = np.mean(X_latih, axis=0, dtype=np.float64)
        std = np.std(X_latih, axis=0, dtype=np.float64)
        self.skala_ = np.where(std > self.eps, std, 1.0)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        if self.rerata_ is None or self.skala_ is None:
            raise RuntimeError("Penskala belum di-fit pada lipatan latih.")
        return ((X - self.rerata_) / self.skala_).astype(np.float32)

    def fit_transform(self, X_latih: np.ndarray) -> np.ndarray:
        return self.fit(X_latih).transform(X_latih)


def konversi_resistansi_kohm(sensor_mentah: np.ndarray, min_si_klip: float) -> np.ndarray:
    """Mengubah bacaan mentah S_i menjadi kOhm = 40000 / max(S_i, min_si_klip)."""
    aman = np.maximum(sensor_mentah, min_si_klip)
    return 40_000.0 / aman


def ekstrak_fitur_jendela(
    resistansi_blok: np.ndarray,
    panjang_jendela: int,
    langkah: int,
    waktu_blok: np.ndarray,
    target_blok: np.ndarray,
    offset_baris_global: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Membangun fitur jendela di dalam SATU blok kontinu tanpa menyeberangi batas."""
    n = len(resistansi_blok)
    if n < panjang_jendela:
        return (
            np.empty((0, 80), dtype=np.float32),
            np.empty((0, target_blok.shape[1]), dtype=np.float32),
            np.empty((0, 2), dtype=np.int64),
            np.empty((0, 2), dtype=np.float64),
        )

    ujung_len = max(1, panjang_jendela // 5)  # 20% awal vs 20% akhir untuk delta transien
    fitur_list: list[np.ndarray] = []
    target_list: list[np.ndarray] = []
    indeks_list: list[tuple[int, int]] = []
    waktu_list: list[tuple[float, float]] = []

    for s in range(0, n - panjang_jendela + 1, langkah):
        e = s + panjang_jendela
        seg = resistansi_blok[s:e]  # (W, 16)

        f_mean = np.mean(seg, axis=0)
        f_std = np.std(seg, axis=0)
        f_min = np.min(seg, axis=0)
        f_max = np.max(seg, axis=0)
        f_delta = np.mean(seg[-ujung_len:], axis=0) - np.mean(seg[:ujung_len], axis=0)

        # Susunan fitur per sensor: [mean(16), std(16), min(16), max(16), delta_ujung(16)] = 80 fitur
        fitur_list.append(np.concatenate([f_mean, f_std, f_min, f_max, f_delta]).astype(np.float32))
        target_list.append(np.mean(target_blok[s:e], axis=0).astype(np.float32))
        indeks_list.append((offset_baris_global + s, offset_baris_global + e))
        waktu_list.append((float(waktu_blok[s]), float(waktu_blok[e - 1])))

    return (
        np.vstack(fitur_list),
        np.vstack(target_list),
        np.asarray(indeks_list, dtype=np.int64),
        np.asarray(waktu_list, dtype=np.float64),
    )


def tentukan_batas_blok_utama(
    total_baris: int,
    fraksi_uji: float,
    jeda_sampel: int,
    panjang_jendela: int,
) -> dict[str, Any]:
    """Membagi satu kampanye menjadi blok pengembangan (latih+CV) dan blok uji akhir dengan jeda.

    Menjamin jeda >= panjang_jendela sehingga tidak ada satu jendela pun yang menyentuh kedua sisi.
    """
    if jeda_sampel < panjang_jendela:
        raise ValueError(f"jeda_sampel ({jeda_sampel}) wajib >= panjang_jendela ({panjang_jendela})")

    n_uji = int(total_baris * fraksi_uji)
    uji_mulai = total_baris - n_uji
    gap_akhir = uji_mulai
    gap_mulai = gap_akhir - jeda_sampel
    dev_akhir = gap_mulai

    if dev_akhir < panjang_jendela or (total_baris - uji_mulai) < panjang_jendela:
        raise ValueError("Jumlah baris terlalu kecil untuk pembagian blok waktu dengan jeda.")

    return {
        "blok_pengembangan": [0, dev_akhir],
        "blok_jeda_dibuang": [gap_mulai, gap_akhir],
        "blok_uji_akhir": [uji_mulai, total_baris],
        "lebar_jeda_sampel": jeda_sampel,
    }


def proses_kampanye_ke_jendela(
    cfg: dict[str, Any],
    kampanye_cfg: dict[str, Any],
) -> dict[str, Any]:
    """Membaca berkas kampanye secara chunked lalu membangun jendela terpisah dev & uji akhir."""
    path_arsip = ROOT_WS / cfg["dataset"]["arsip"]
    chunk_size = int(cfg["dataset"]["chunk_size_baris"])
    prap = cfg["praproses"]
    w_len = int(prap["panjang_jendela_sampel"])
    stride = int(prap["langkah_jendela_sampel"])
    jeda = int(prap["jeda_sampel"])
    min_si = float(prap["min_si_klip"])
    fraksi_uji = float(cfg["pembagian"]["fraksi_uji_akhir"])

    # Kumpulkan per-chunk setelah konversi langsung (hemat memori: konversi + ringkas bertahap)
    chunks_waktu: list[np.ndarray] = []
    chunks_target: list[np.ndarray] = []
    chunks_res: list[np.ndarray] = []
    total_valid = 0
    total_dibuang_nan = 0

    for arr, n_valid, n_dibuang in baca_kampanye_chunked(
        path_arsip, kampanye_cfg["berkas"], chunk_size
    ):
        total_valid += n_valid
        total_dibuang_nan += n_dibuang
        chunks_waktu.append(arr[:, 0].astype(np.float64))
        chunks_target.append(arr[:, 1:3].astype(np.float32))
        chunks_res.append(konversi_resistansi_kohm(arr[:, 3:19], min_si).astype(np.float32))

    waktu = np.concatenate(chunks_waktu)
    target = np.concatenate(chunks_target)
    resistansi = np.concatenate(chunks_res)

    batas = tentukan_batas_blok_utama(total_valid, fraksi_uji, jeda, w_len)
    d0, d1 = batas["blok_pengembangan"]
    u0, u1 = batas["blok_uji_akhir"]

    X_dev, y_dev, idx_dev, t_dev = ekstrak_fitur_jendela(
        resistansi[d0:d1], w_len, stride, waktu[d0:d1], target[d0:d1], d0
    )
    X_uji, y_uji, idx_uji, t_uji = ekstrak_fitur_jendela(
        resistansi[u0:u1], w_len, stride, waktu[u0:u1], target[u0:u1], u0
    )

    # Hitung berapa banyak jendela yang terbuang akibat jeda (untuk audit T-VAL-01 / pertanyaan A9)
    n_tanpa_jeda = ((total_valid - w_len) // stride) + 1
    n_dengan_jeda = len(X_dev) + len(X_uji)
    jendela_dibuang_jeda = max(0, n_tanpa_jeda - n_dengan_jeda)

    return {
        "nama": kampanye_cfg["nama"],
        "berkas": kampanye_cfg["berkas"],
        "target_kolom": kampanye_cfg["target_kolom"],
        "total_baris_valid": int(total_valid),
        "total_baris_dibuang_nan": int(total_dibuang_nan),
        "batas": batas,
        "waktu_dev_s": [float(waktu[d0]), float(waktu[d1 - 1])],
        "waktu_uji_s": [float(waktu[u0]), float(waktu[u1 - 1])],
        "jumlah_jendela_dev": int(len(X_dev)),
        "jumlah_jendela_uji": int(len(X_uji)),
        "jumlah_jendela_dibuang_jeda": int(jendela_dibuang_jeda),
        "X_dev": X_dev,
        "y_dev": y_dev,
        "idx_dev": idx_dev,
        "t_dev": t_dev,
        "X_uji": X_uji,
        "y_uji": y_uji,
        "idx_uji": idx_uji,
        "t_uji": t_uji,
    }


def buat_lipatan_blok_waktu_dengan_jeda(
    n_jendela: int,
    n_lipatan: int,
    jeda_jendela: int,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Membuat lipatan validasi silang blok waktu dengan jeda >= `jeda_jendela` di kedua sisi blok val.

    Setiap lipatan mengembalikan `(indeks_latih, indeks_validasi)` yang terpisah oleh jeda waktu penuh.
    """
    if n_lipatan < 2:
        raise ValueError("n_lipatan minimal 2")
    ukuran_blok = n_jendela // n_lipatan
    if ukuran_blok < 10:
        raise ValueError("Ukuran blok validasi terlalu kecil")

    lipatan: list[tuple[np.ndarray, np.ndarray]] = []
    for k in range(n_lipatan):
        v_mulai = k * ukuran_blok
        v_akhir = n_jendela if k == n_lipatan - 1 else (k + 1) * ukuran_blok

        latih_kiri_akhir = max(0, v_mulai - jeda_jendela)
        latih_kanan_mulai = min(n_jendela, v_akhir + jeda_jendela)

        idx_latih = np.concatenate(
            [
                np.arange(0, latih_kiri_akhir, dtype=np.int64),
                np.arange(latih_kanan_mulai, n_jendela, dtype=np.int64),
            ]
        )
        idx_val = np.arange(v_mulai, v_akhir, dtype=np.int64)
        if len(idx_latih) == 0 or len(idx_val) == 0:
            raise ValueError(f"Lipatan ke-{k} kosong setelah jeda diterapkan.")
        lipatan.append((idx_latih, idx_val))

    return lipatan


def hasilkan_manifes_dan_cache(cfg: dict[str, Any]) -> Path:
    """Memverifikasi hash arsip, memproses kedua kampanye, dan menulis manifes_uji.json (+ .sha256)."""
    path_arsip = ROOT_WS / cfg["dataset"]["arsip"]
    path_cs = ROOT_WS / cfg["dataset"]["checksums"]
    sha_arsip = verifikasi_sha256_berkas(path_arsip, path_cs)

    hasil_dir = ROOT_WS / "hasil"
    hasil_dir.mkdir(parents=True, exist_ok=True)

    manifes_kampanye: dict[str, Any] = {}
    for k_cfg in cfg["dataset"]["kampanye"]:
        data_k = proses_kampanye_ke_jendela(cfg, k_cfg)
        nama = data_k["nama"]

        npz_path = hasil_dir / f"jendela_{nama}.npz"
        np.savez_compressed(
            npz_path,
            X_dev=data_k["X_dev"],
            y_dev=data_k["y_dev"],
            idx_dev=data_k["idx_dev"],
            t_dev=data_k["t_dev"],
            X_uji=data_k["X_uji"],
            y_uji=data_k["y_uji"],
            idx_uji=data_k["idx_uji"],
            t_uji=data_k["t_uji"],
        )

        manifes_kampanye[nama] = {
            "berkas": data_k["berkas"],
            "target_kolom": data_k["target_kolom"],
            "total_baris_valid": data_k["total_baris_valid"],
            "total_baris_dibuang_nan": data_k["total_baris_dibuang_nan"],
            "blok_pengembangan_baris": data_k["batas"]["blok_pengembangan"],
            "blok_jeda_dibuang_baris": data_k["batas"]["blok_jeda_dibuang"],
            "blok_uji_akhir_baris": data_k["batas"]["blok_uji_akhir"],
            "waktu_pengembangan_s": data_k["waktu_dev_s"],
            "waktu_uji_akhir_s": data_k["waktu_uji_s"],
            "jumlah_jendela_pengembangan": data_k["jumlah_jendela_dev"],
            "jumlah_jendela_uji_akhir": data_k["jumlah_jendela_uji"],
            "jumlah_jendela_dibuang_karena_jeda": data_k["jumlah_jendela_dibuang_jeda"],
        }

    manifes = {
        "schema_version": "1.0",
        "dataset": cfg["dataset"]["nama"],
        "dataset_doi": cfg["dataset"]["doi"],
        "arsip_sha256": sha_arsip,
        "protokol": cfg["pembagian"]["protokol"],
        "panjang_jendela_sampel": int(cfg["praproses"]["panjang_jendela_sampel"]),
        "langkah_jendela_sampel": int(cfg["praproses"]["langkah_jendela_sampel"]),
        "jeda_sampel": int(cfg["praproses"]["jeda_sampel"]),
        "min_si_klip": float(cfg["praproses"]["min_si_klip"]),
        "seed": int(cfg["dataset"]["seed"]),
        "dibekukan_pada": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kampanye": manifes_kampanye,
        "catatan": (
            "Himpunan uji akhir 20% blok waktu terakhir dibekukan sebelum penyetelan model. "
            "Jeda >= 1 panjang jendela penuh dibuang di batas blok."
        ),
    }

    manifes_path = hasil_dir / "manifes_uji.json"
    manifes_bytes = (json.dumps(manifes, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    manifes_path.write_bytes(manifes_bytes)

    sha_manifes = hashlib.sha256(manifes_bytes).hexdigest()
    (hasil_dir / "manifes_uji.json.sha256").write_text(
        f"{sha_manifes}  manifes_uji.json\n", encoding="utf-8"
    )
    return manifes_path


def jalankan_uji_unit() -> None:
    """Uji unit anti-kebocoran T-VAL-01 (jeda blok waktu) dan T-VAL-03 (penskalaan per lipatan)."""
    # 1. Uji T-VAL-03: penskalaan hanya bergantung pada lipatan latih
    rng = np.random.default_rng(20262027)
    X_latih = rng.normal(loc=10.0, scale=2.5, size=(120, 8))
    X_uji_a = rng.normal(loc=500.0, scale=100.0, size=(30, 8))
    X_uji_b = rng.normal(loc=-500.0, scale=0.1, size=(30, 8))

    s1 = PenskalaDariLipatan().fit(X_latih)
    s2 = PenskalaDariLipatan().fit(X_latih)
    assert np.allclose(s1.rerata_, np.mean(X_latih, axis=0))
    assert np.allclose(s1.skala_, np.std(X_latih, axis=0))
    assert np.allclose(s1.transform(X_uji_a), s2.transform(X_uji_a))
    # Mengubah skala data uji tidak pernah memengaruhi rerata/skala
    assert np.allclose(s1.rerata_, s2.rerata_) and not np.allclose(
        s1.transform(X_uji_a), s1.transform(X_uji_b)
    )

    # 2. Uji T-VAL-01: tidak ada jendela yang menyeberangi batas blok / menyentuh jeda
    w_len, stride, jeda = 100, 50, 100
    batas = tentukan_batas_blok_utama(2000, 0.2, jeda, w_len)
    d0, d1 = batas["blok_pengembangan"]
    u0, u1 = batas["blok_uji_akhir"]
    assert d1 + jeda == u0

    dummy_res = np.ones((2000, 16), dtype=np.float32)
    dummy_t = np.arange(2000, dtype=np.float64) * 0.01
    dummy_y = np.zeros((2000, 2), dtype=np.float32)
    _, _, idx_dev, _ = ekstrak_fitur_jendela(
        dummy_res[d0:d1], w_len, stride, dummy_t[d0:d1], dummy_y[d0:d1], d0
    )
    _, _, idx_uji, _ = ekstrak_fitur_jendela(
        dummy_res[u0:u1], w_len, stride, dummy_t[u0:u1], dummy_y[u0:u1], u0
    )
    assert int(idx_dev[:, 1].max()) <= d1
    assert int(idx_uji[:, 0].min()) >= u0
    assert int(idx_uji[:, 0].min()) - int(idx_dev[:, 1].max()) >= jeda

    # 3. Uji lipatan CV blok waktu dengan jeda
    lipatan = buat_lipatan_blok_waktu_dengan_jeda(100, 4, jeda_jendela=2)
    for idx_tr, idx_va in lipatan:
        assert len(set(idx_tr.tolist()) & set(idx_va.tolist())) == 0
        for v in idx_va:
            assert np.min(np.abs(idx_tr - v)) > 2

    print("SELURUH UJI UNIT ANTI-KEBOCORAN (T-VAL-01, T-VAL-03) LULUS.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pra-pemrosesan & pembekuan manifes D3")
    parser.add_argument("--uji-unit", action="store_true", help="Jalankan uji unit T-VAL-01 & T-VAL-03")
    parser.add_argument("--bekukan", action="store_true", help="Hasilkan cache jendela & manifes_uji.json")
    args = parser.parse_args()

    if args.uji_unit:
        jalankan_uji_unit()
    if args.bekukan:
        cfg = muat_konfigurasi()
        path = hasilkan_manifes_dan_cache(cfg)
        print(f"Manifes uji beku ditulis ke: {path}")


if __name__ == "__main__":
    main()
