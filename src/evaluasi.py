#!/usr/bin/env python3
"""Evaluasi dan ekspor berkas keterlacakan metrik P3/D3 (T-MOD-01, T-MOD-02).

Menghasilkan:
- hasil/skor_per_lipatan.csv (metrik per lipatan baseline vs utama)
- hasil/residu_P3.csv (prediksi, acuan, dan residu pada himpunan uji akhir)
- dok/dat/skor_per_lipatan.dat & dok/dat/residu_P3.dat (masukan gnuplot)
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from muat import ROOT_WS


def ekspor_skor_dan_residu() -> None:
    hasil_dir = ROOT_WS / "hasil"
    dat_dir = ROOT_WS / "dok" / "dat"
    dat_dir.mkdir(parents=True, exist_ok=True)

    metrik = json.loads((hasil_dir / "metrik_P3.json").read_text(encoding="utf-8"))
    lipatan_rows = metrik["lipatan_per_model"]

    # 1. hasil/skor_per_lipatan.csv
    csv_skor = hasil_dir / "skor_per_lipatan.csv"
    kolom_skor = [
        "kampanye",
        "target",
        "peran",
        "model",
        "lipatan",
        "alpha",
        "n_latih",
        "n_val",
        "mae",
        "rmse",
        "bias",
        "r2",
    ]
    with csv_skor.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=kolom_skor)
        w.writeheader()
        for r in lipatan_rows:
            w.writerow({k: r[k] for k in kolom_skor})

    # 2. dok/dat/skor_per_lipatan.dat (format spasi untuk gnuplot)
    dat_skor = dat_dir / "skor_per_lipatan.dat"
    with dat_skor.open("w", encoding="utf-8") as f:
        f.write("# kampanye target peran lipatan mae rmse bias r2\n")
        for r in lipatan_rows:
            f.write(
                f"{r['kampanye']} {r['target']} {r['peran']} {r['lipatan']} "
                f"{r['mae']:.6f} {r['rmse']:.6f} {r['bias']:.6f} {r['r2']:.6f}\n"
            )

    # 3. hasil/residu_P3.csv & dok/dat/residu_P3.dat
    npz = np.load(hasil_dir / "residu_P3_mentah.npz")
    csv_res = hasil_dir / "residu_P3.csv"
    dat_res = dat_dir / "residu_P3.dat"

    with csv_res.open("w", newline="", encoding="utf-8") as fc, dat_res.open(
        "w", encoding="utf-8"
    ) as fd:
        wc = csv.writer(fc)
        wc.writerow(
            ["kampanye", "target", "peran", "indeks_jendela", "waktu_tengah_s", "y_acuan", "y_pred", "residu"]
        )
        fd.write("# kampanye target peran indeks_jendela waktu_tengah_s y_acuan y_pred residu\n")

        for i in range(len(npz["y_acuan"])):
            baris = [
                str(npz["kampanye"][i]),
                str(npz["target"][i]),
                str(npz["peran"][i]),
                int(npz["indeks_jendela"][i]),
                f"{float(npz['waktu_tengah_s'][i]):.3f}",
                f"{float(npz['y_acuan'][i]):.6f}",
                f"{float(npz['y_pred'][i]):.6f}",
                f"{float(npz['residu'][i]):.6f}",
            ]
            wc.writerow(baris)
            fd.write(" ".join(map(str, baris)) + "\n")

    # Cetak ringkasan untuk inspeksi cepat
    print("=== RINGKASAN METRIK P3/D3 (Baseline Ridge vs Utama MLP) ===")
    for kampanye, targets in metrik["hasil"].items():
        for t_nama, info in targets.items():
            b = info["baseline"]
            u = info["utama"]
            print(
                f"[{kampanye} | {t_nama}] "
                f"Baseline CV MAE={b['cv_luar_rerata']['mae']:.3f}±{b['cv_luar_std']['mae']:.3f} "
                f"(Uji MAE={b['uji_akhir']['mae']:.3f}, RMSE={b['uji_akhir']['rmse']:.3f}, R2={b['uji_akhir']['r2']:.3f}) | "
                f"Utama CV MAE={u['cv_luar_rerata']['mae']:.3f}±{u['cv_luar_std']['mae']:.3f} "
                f"(Uji MAE={u['uji_akhir']['mae']:.3f}, RMSE={u['uji_akhir']['rmse']:.3f}, R2={u['uji_akhir']['r2']:.3f}, "
                f"bobot={u['ukuran_bobot_estimasi_byte']} B)"
            )


if __name__ == "__main__":
    ekspor_skor_dan_residu()
