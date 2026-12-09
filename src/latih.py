#!/usr/bin/env python3
"""Pelatihan model P3/D3 dengan Validasi Silang Bersarang (Nested Time-Block CV).

Mematuhi Bagian 5.3.3, 6.3, dan Lampiran C:
- Memverifikasi integritas hasil/manifes_uji.json sebelum pelatihan.
- Garis dasar wajib (`Ridge`) dilatih & dibandingkan terhadap model utama (`MLPRegressor` ringkas).
- Penskalaan (`PenskalaDariLipatan`) dan penyetelan hiperparameter dikerjakan
  hanya di dalam lipatan latih (T-VAL-03, gerbang G2).
- Seluruh proses deterministik terhadap `seed` yang tercatat (T-VAL-04).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muat import ROOT_WS, muat_konfigurasi
from praproses import PenskalaDariLipatan, buat_lipatan_blok_waktu_dengan_jeda


def hitung_metrik_regresi(y_acuan: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Menghitung metrik wajib P3 (Tabel 5.2): MAE, RMSE, Bias (galat bertanda), dan R2."""
    y_true = np.asarray(y_acuan, dtype=np.float64)
    y_hat = np.maximum(np.asarray(y_pred, dtype=np.float64), 0.0)
    residu = y_hat - y_true
    return {
        "mae": float(mean_absolute_error(y_true, y_hat)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_hat))),
        "bias": float(np.mean(residu)),
        "r2": float(r2_score(y_true, y_hat)),
    }


def verifikasi_manifes_beku(hasil_dir: Path) -> dict[str, Any]:
    """Memastikan manifes_uji.json cocok dengan manifes_uji.json.sha256."""
    manifes_path = hasil_dir / "manifes_uji.json"
    sha_path = hasil_dir / "manifes_uji.json.sha256"
    if not manifes_path.is_file() or not sha_path.is_file():
        raise FileNotFoundError("manifes_uji.json belum dibekukan; jalankan praproses.py --bekukan dahulu.")
    expected = sha_path.read_text(encoding="utf-8").strip().split()[0].lower()
    aktual = hashlib.sha256(manifes_path.read_bytes()).hexdigest().lower()
    if aktual != expected:
        raise ValueError(f"Hash manifes_uji.json berubah! diharapkan={expected}, aktual={aktual}")
    return json.loads(manifes_path.read_text(encoding="utf-8"))


def buat_estimator(jenis: str, alpha: float, hidden: tuple[int, ...], max_iter: int, seed: int) -> Any:
    if jenis == "ridge":
        return Ridge(alpha=float(alpha), random_state=seed)
    if jenis == "mlp_compact":
        return MLPRegressor(
            hidden_layer_sizes=hidden,
            activation="relu",
            solver="adam",
            alpha=float(alpha),
            max_iter=max_iter,
            early_stopping=False,
            tol=1e-4,
            random_state=seed,
        )
    raise ValueError(f"Jenis model tidak dikenal: {jenis}")


def pilih_alpha_lingkar_dalam(
    X_tr_luar: np.ndarray,
    y_tr_luar: np.ndarray,
    jenis: str,
    alpha_grid: list[float],
    hidden: tuple[int, ...],
    max_iter: int,
    n_lipatan_dalam: int,
    jeda_jendela: int,
    seed: int,
) -> tuple[float, float]:
    """Memilih hiperparameter `alpha` terbaik di lingkar dalam (tanpa melihat uji luar)."""
    lipatan_dalam = buat_lipatan_blok_waktu_dengan_jeda(
        len(X_tr_luar), n_lipatan_dalam, jeda_jendela
    )
    alpha_terbaik = float(alpha_grid[0])
    mae_terbaik = float("inf")

    for alpha in alpha_grid:
        skor_mae: list[float] = []
        for idx_in_tr, idx_in_va in lipatan_dalam:
            skaler = PenskalaDariLipatan().fit(X_tr_luar[idx_in_tr])
            X_in_tr_s = skaler.transform(X_tr_luar[idx_in_tr])
            X_in_va_s = skaler.transform(X_tr_luar[idx_in_va])

            model = buat_estimator(jenis, alpha, hidden, max_iter, seed)
            model.fit(X_in_tr_s, y_tr_luar[idx_in_tr])
            pred = np.maximum(model.predict(X_in_va_s), 0.0)
            skor_mae.append(float(mean_absolute_error(y_tr_luar[idx_in_va], pred)))

        rata_mae = float(np.mean(skor_mae))
        if rata_mae < mae_terbaik:
            mae_terbaik = rata_mae
            alpha_terbaik = float(alpha)

    return alpha_terbaik, mae_terbaik


def ukur_bobot_byte(model: Any, jenis: str, n_fitur: int) -> int:
    """Menghitung ukuran bobot kuantisasi int8 + parameter penskalaan untuk cek anggaran G3."""
    if jenis == "ridge":
        n_param = int(model.coef_.size + 1)
    else:
        n_param = int(sum(w.size for w in model.coefs_) + sum(b.size for b in model.intercepts_))
    # Bobot int8 (1 B/param) + rerata & skala fitur float32 (2 * n_fitur * 4 B) + skala/bias float32
    return n_param + (2 * n_fitur * 4) + 256


def latih_satu_target(
    X_dev: np.ndarray,
    y_dev: np.ndarray,
    X_uji: np.ndarray,
    y_uji: np.ndarray,
    t_uji: np.ndarray,
    kampanye: str,
    target_nama: str,
    cfg: dict[str, Any],
    hasil_dir: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Menjalankan Nested CV + evaluasi holdout untuk satu pasangan (kampanye, target)."""
    seed = int(cfg["dataset"]["seed"])
    n_luar = int(cfg["pembagian"]["n_lipatan_luar"])
    n_dalam = int(cfg["pembagian"]["n_lipatan_dalam"])
    w_len = int(cfg["praproses"]["panjang_jendela_sampel"])
    stride = int(cfg["praproses"]["langkah_jendela_sampel"])
    jeda_jendela = max(1, (w_len + stride - 1) // stride)

    hidden = tuple(int(x) for x in cfg["model"]["utama"]["hidden_layer_sizes"])
    max_iter = int(cfg["model"]["utama"]["max_iter"])
    anggaran = int(cfg["model"]["anggaran_bobot_byte"])

    lipatan_luar = buat_lipatan_blok_waktu_dengan_jeda(len(X_dev), n_luar, jeda_jendela)

    ringkasan_model: dict[str, Any] = {}
    baris_lipatan: list[dict[str, Any]] = []
    baris_residu: list[dict[str, Any]] = []

    spesifikasi_model = [
        ("baseline", "ridge", [float(a) for a in cfg["model"]["baseline"]["alpha_grid"]]),
        ("utama", "mlp_compact", [float(a) for a in cfg["model"]["utama"]["alpha_grid"]]),
    ]

    for peran, jenis, alpha_grid in spesifikasi_model:
        skor_luar_list: list[dict[str, float]] = []
        alpha_terpilih_list: list[float] = []

        for k, (idx_tr, idx_va) in enumerate(lipatan_luar, start=1):
            alpha_best, _ = pilih_alpha_lingkar_dalam(
                X_dev[idx_tr],
                y_dev[idx_tr],
                jenis,
                alpha_grid,
                hidden,
                max_iter,
                n_dalam,
                jeda_jendela,
                seed,
            )
            skaler = PenskalaDariLipatan().fit(X_dev[idx_tr])
            model = buat_estimator(jenis, alpha_best, hidden, max_iter, seed)
            model.fit(skaler.transform(X_dev[idx_tr]), y_dev[idx_tr])
            pred_va = np.maximum(model.predict(skaler.transform(X_dev[idx_va])), 0.0)
            m = hitung_metrik_regresi(y_dev[idx_va], pred_va)
            skor_luar_list.append(m)
            alpha_terpilih_list.append(alpha_best)

            baris_lipatan.append(
                {
                    "kampanye": kampanye,
                    "target": target_nama,
                    "peran": peran,
                    "model": jenis,
                    "lipatan": k,
                    "alpha": alpha_best,
                    "n_latih": int(len(idx_tr)),
                    "n_val": int(len(idx_va)),
                    **m,
                }
            )

        # Model final pada blok pengembangan penuh -> dievaluasi pada holdout uji akhir
        alpha_final, _ = pilih_alpha_lingkar_dalam(
            X_dev, y_dev, jenis, alpha_grid, hidden, max_iter, n_dalam, jeda_jendela, seed
        )
        skaler_final = PenskalaDariLipatan().fit(X_dev)
        model_final = buat_estimator(jenis, alpha_final, hidden, max_iter, seed)
        model_final.fit(skaler_final.transform(X_dev), y_dev)
        pred_uji = np.maximum(model_final.predict(skaler_final.transform(X_uji)), 0.0)
        metrik_uji = hitung_metrik_regresi(y_uji, pred_uji)

        bobot_byte = ukur_bobot_byte(model_final, jenis, X_dev.shape[1])
        if bobot_byte > anggaran:
            raise ValueError(
                f"Model {kampanye}/{target_nama}/{jenis} melampaui anggaran ({bobot_byte} > {anggaran} B)"
            )

        bundel_path = hasil_dir / f"model_{kampanye}_{target_nama}_{peran}.joblib"
        joblib.dump(
            {
                "kampanye": kampanye,
                "target": target_nama,
                "peran": peran,
                "jenis": jenis,
                "alpha": alpha_final,
                "seed": seed,
                "rerata": skaler_final.rerata_,
                "skala": skaler_final.skala_,
                "model": model_final,
                "anggaran_bobot_byte": bobot_byte,
            },
            bundel_path,
        )

        for idx_j in range(len(y_uji)):
            baris_residu.append(
                {
                    "kampanye": kampanye,
                    "target": target_nama,
                    "peran": peran,
                    "indeks_jendela": idx_j,
                    "waktu_tengah_s": round(0.5 * float(t_uji[idx_j, 0] + t_uji[idx_j, 1]), 3),
                    "y_acuan": float(y_uji[idx_j]),
                    "y_pred": float(pred_uji[idx_j]),
                    "residu": float(pred_uji[idx_j] - y_uji[idx_j]),
                }
            )

        ringkasan_model[peran] = {
            "jenis": jenis,
            "alpha_per_lipatan": alpha_terpilih_list,
            "alpha_final": alpha_final,
            "ukuran_bobot_estimasi_byte": bobot_byte,
            "cv_luar_rerata": {
                k: float(np.mean([s[k] for s in skor_luar_list]))
                for k in ("mae", "rmse", "bias", "r2")
            },
            "cv_luar_std": {
                k: float(np.std([s[k] for s in skor_luar_list]))
                for k in ("mae", "rmse", "bias", "r2")
            },
            "uji_akhir": metrik_uji,
            "berkas_model": str(bundel_path.relative_to(ROOT_WS)),
        }

    return ringkasan_model, baris_lipatan, baris_residu


def jalankan_pelatihan(cfg: dict[str, Any]) -> Path:
    hasil_dir = ROOT_WS / "hasil"
    manifes = verifikasi_manifes_beku(hasil_dir)

    semua_hasil: dict[str, Any] = {}
    semua_lipatan: list[dict[str, Any]] = []
    semua_residu: list[dict[str, Any]] = []

    for k_cfg in cfg["dataset"]["kampanye"]:
        nama = k_cfg["nama"]
        npz = np.load(hasil_dir / f"jendela_{nama}.npz")
        X_dev = npz["X_dev"]
        y_dev = npz["y_dev"]
        X_uji = npz["X_uji"]
        y_uji = npz["y_uji"]
        t_uji = npz["t_uji"]

        hasil_kampanye: dict[str, Any] = {}
        for idx_t, target_nama in enumerate(k_cfg["target_kolom"]):
            ringkasan, lipatan, residu = latih_satu_target(
                X_dev,
                y_dev[:, idx_t],
                X_uji,
                y_uji[:, idx_t],
                t_uji,
                nama,
                target_nama,
                cfg,
                hasil_dir,
            )
            hasil_kampanye[target_nama] = ringkasan
            semua_lipatan.extend(lipatan)
            semua_residu.extend(residu)

        semua_hasil[nama] = hasil_kampanye

    keluaran = {
        "schema_version": "1.0",
        "dataset": cfg["dataset"]["nama"],
        "seed": int(cfg["dataset"]["seed"]),
        "manifes_sha256": hashlib.sha256(
            (hasil_dir / "manifes_uji.json").read_bytes()
        ).hexdigest(),
        "anggaran_bobot_byte": int(cfg["model"]["anggaran_bobot_byte"]),
        "protokol": manifes["protokol"],
        "hasil": semua_hasil,
        "lipatan_per_model": semua_lipatan,
    }

    metrik_path = hasil_dir / "metrik_P3.json"
    metrik_path.write_text(json.dumps(keluaran, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Simpan ringkasan residu untuk evaluasi.py & grafik sebar gnuplot
    residu_npz_path = hasil_dir / "residu_P3_mentah.npz"
    np.savez_compressed(
        residu_npz_path,
        kampanye=np.array([r["kampanye"] for r in semua_residu]),
        target=np.array([r["target"] for r in semua_residu]),
        peran=np.array([r["peran"] for r in semua_residu]),
        indeks_jendela=np.array([r["indeks_jendela"] for r in semua_residu], dtype=np.int64),
        waktu_tengah_s=np.array([r["waktu_tengah_s"] for r in semua_residu], dtype=np.float64),
        y_acuan=np.array([r["y_acuan"] for r in semua_residu], dtype=np.float64),
        y_pred=np.array([r["y_pred"] for r in semua_residu], dtype=np.float64),
        residu=np.array([r["residu"] for r in semua_residu], dtype=np.float64),
    )

    return metrik_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Pelatihan Nested Time-Block CV untuk P3/D3")
    parser.add_argument(
        "--verifikasi-ulang",
        action="store_true",
        help="Jalankan dua kali berturut-turut untuk membuktikan determinisme seed (T-VAL-04)",
    )
    args = parser.parse_args()

    cfg = muat_konfigurasi()
    path1 = jalankan_pelatihan(cfg)
    teks1 = path1.read_text(encoding="utf-8")
    print(f"Pelatihan selesai: {path1}")

    if args.verifikasi_ulang:
        path2 = jalankan_pelatihan(cfg)
        teks2 = path2.read_text(encoding="utf-8")
        assert teks1 == teks2, "Keluaran metrik_P3.json berbeda saat dijalankan ulang dengan seed sama!"
        print("VERIFIKASI ULANG T-VAL-04 LULUS: metrik_P3.json identik byte-per-byte.")


if __name__ == "__main__":
    main()
