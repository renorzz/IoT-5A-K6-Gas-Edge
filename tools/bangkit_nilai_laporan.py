#!/usr/bin/env python3
"""Pembangkit berkas dok/nilai.tex dan tabel numerik dok/dat/*.dat untuk gnuplot & LaTeX.

Seluruh angka hasil pada laporan LaTeX diambil dari berkas sumber pengujian
(`hasil/*.json`, `hasil/*.csv`, `hasil/*.sha256`, `data/checksums.sha256`), bukan diketik
secara manual di `dok/laporan.tex` (Bagian 12.4 & Lampiran D.1).
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT_WS = Path(__file__).resolve().parent.parent


def fmt_id(val: float, desimal: int = 2) -> str:
    return f"{val:.{desimal}f}".replace(".", ",")


def main() -> None:
    hasil_dir = ROOT_WS / "hasil"
    dat_dir = ROOT_WS / "dok" / "dat"
    gbr_dir = ROOT_WS / "dok" / "gbr"
    dat_dir.mkdir(parents=True, exist_ok=True)
    gbr_dir.mkdir(parents=True, exist_ok=True)

    manifes = json.loads((hasil_dir / "manifes_uji.json").read_text(encoding="utf-8"))
    metrik = json.loads((hasil_dir / "metrik_P3.json").read_text(encoding="utf-8"))
    kuant = json.loads((hasil_dir / "dampak_kuantisasi_M4.json").read_text(encoding="utf-8"))
    vektor_rows = list(csv.DictReader((hasil_dir / "vektor_acuan.csv").open(encoding="utf-8")))
    lipatan_rows = list(csv.DictReader((hasil_dir / "skor_per_lipatan.csv").open(encoding="utf-8")))
    residu_rows = list(csv.DictReader((hasil_dir / "residu_P3.csv").open(encoding="utf-8")))

    uji_papan_path = hasil_dir / "uji_acuan_papan.csv"
    waktu_papan_path = hasil_dir / "waktu_inferensi.csv"
    fw_sha_path = hasil_dir / "firmware_bin_M4.sha256"

    uji_papan_rows = (
        list(csv.DictReader(uji_papan_path.open(encoding="utf-8")))
        if uji_papan_path.is_file()
        else []
    )
    waktu_papan_rows = (
        list(csv.DictReader(waktu_papan_path.open(encoding="utf-8")))
        if waktu_papan_path.is_file()
        else []
    )

    # 1. Susun dok/dat/p3_lipatan_ringkas.dat (kolom numerik per lipatan 1..4)
    peta_lip: dict[int, dict[str, float]] = {k: {} for k in (1, 2, 3, 4)}
    for r in lipatan_rows:
        lip = int(r["lipatan"])
        kunci = f"{r['kampanye']}__{r['target']}__{r['peran']}"
        peta_lip[lip][kunci] = float(r["mae"])

    with (dat_dir / "p3_lipatan_ringkas.dat").open("w", encoding="utf-8") as f:
        f.write(
            "# lipatan co_base co_mlp eth_co_base eth_co_mlp ch4_base ch4_mlp eth_ch4_base eth_ch4_mlp\n"
        )
        for lip in (1, 2, 3, 4):
            d = peta_lip[lip]
            f.write(
                f"{lip} "
                f"{d['ethylene_CO__co_ppm__baseline']:.6f} {d['ethylene_CO__co_ppm__utama']:.6f} "
                f"{d['ethylene_CO__ethylene_ppm__baseline']:.6f} {d['ethylene_CO__ethylene_ppm__utama']:.6f} "
                f"{d['ethylene_methane__methane_ppm__baseline']:.6f} {d['ethylene_methane__methane_ppm__utama']:.6f} "
                f"{d['ethylene_methane__ethylene_ppm__baseline']:.6f} {d['ethylene_methane__ethylene_ppm__utama']:.6f}\n"
            )

    # 2. Susun dok/dat/p3_sebar_co.dat & p3_sebar_ch4.dat (model utama pada blok uji akhir)
    sebar_pts: dict[str, list[tuple[float, float, float]]] = {"co": [], "ch4": []}
    with (dat_dir / "p3_sebar_co.dat").open("w", encoding="utf-8") as fco, (
        dat_dir / "p3_sebar_ch4.dat"
    ).open("w", encoding="utf-8") as fch4:
        fco.write("# y_acuan y_pred residu\n")
        fch4.write("# y_acuan y_pred residu\n")
        for r in residu_rows:
            if r["peran"] != "utama":
                continue
            ya, yp, res = float(r["y_acuan"]), float(r["y_pred"]), float(r["residu"])
            baris = f"{ya:.6f} {yp:.6f} {res:.6f}\n"
            if r["kampanye"] == "ethylene_CO" and r["target"] == "co_ppm":
                fco.write(baris)
                sebar_pts["co"].append((ya, yp, res))
            elif r["kampanye"] == "ethylene_methane" and r["target"] == "methane_ppm":
                fch4.write(baris)
                sebar_pts["ch4"].append((ya, yp, res))

    # 2b. Ringkasan metrik uji akhir & fit linier di dok/dat/p3_ringkas_uji.dat (agar .gp tidak memuat angka hasil)
    h_co = metrik["hasil"]["ethylene_CO"]["co_ppm"]["utama"]["uji_akhir"]
    h_ch4 = metrik["hasil"]["ethylene_methane"]["methane_ppm"]["utama"]["uji_akhir"]

    def hitung_regresi_linier(pts: list[tuple[float, float, float]]) -> tuple[float, float, float]:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        mx, my = statistics.mean(xs), statistics.mean(ys)
        vx = sum((x - mx) ** 2 for x in xs)
        vy = sum((y - my) ** 2 for y in ys)
        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        slope = cov / vx if vx > 1e-12 else 0.0
        intercept = my - slope * mx
        r_corr = cov / ((vx * vy) ** 0.5) if vx > 1e-12 and vy > 1e-12 else 0.0
        return slope, intercept, r_corr

    sl_co, ic_co, r_co = hitung_regresi_linier(sebar_pts["co"])
    sl_ch4, ic_ch4, r_ch4 = hitung_regresi_linier(sebar_pts["ch4"])
    with (dat_dir / "p3_ringkas_uji.dat").open("w", encoding="utf-8") as fr:
        fr.write("# kode mae rmse bias r2 r_corr slope intercept\n")
        fr.write(
            f"0 {h_co['mae']:.6f} {h_co['rmse']:.6f} {h_co['bias']:.6f} {h_co['r2']:.6f} {r_co:.6f} {sl_co:.6f} {ic_co:.6f}\n"
        )
        fr.write(
            f"1 {h_ch4['mae']:.6f} {h_ch4['rmse']:.6f} {h_ch4['bias']:.6f} {h_ch4['r2']:.6f} {r_ch4:.6f} {sl_ch4:.6f} {ic_ch4:.6f}\n"
        )

    # 2c. Ringkasan per rentang konsentrasi (rerata +- SD) untuk grafik kalibrasi & residu
    for kunci, lebar_bin, nama_berkas in (
        ("co", 50.0, "p3_bin_co.dat"),
        ("ch4", 30.0, "p3_bin_ch4.dat"),
    ):
        bins: dict[float, list[tuple[float, float, float]]] = defaultdict(list)
        for ya, yp, res in sebar_pts[kunci]:
            b = 0.0 if ya == 0.0 else (int((ya - 1e-9) // lebar_bin) + 0.5) * lebar_bin
            bins[b].append((ya, yp, res))
        with (dat_dir / nama_berkas).open("w", encoding="utf-8") as fb:
            fb.write("# x_rerata y_pred_rerata y_pred_sd res_rerata res_sd n\n")
            for b in sorted(bins):
                pts = bins[b]
                if len(pts) < 3:
                    continue
                mx = statistics.mean(p[0] for p in pts)
                my = statistics.mean(p[1] for p in pts)
                sy = statistics.stdev(p[1] for p in pts) if len(pts) > 1 else 0.0
                mr = statistics.mean(p[2] for p in pts)
                sr = statistics.stdev(p[2] for p in pts) if len(pts) > 1 else 0.0
                fb.write(f"{mx:.6f} {my:.6f} {sy:.6f} {mr:.6f} {sr:.6f} {len(pts)}\n")

    # 3. Bangkitkan dok/nilai.tex dari seluruh berkas sumber terverifikasi
    co_k = manifes["kampanye"]["ethylene_CO"]
    ch4_k = manifes["kampanye"]["ethylene_methane"]
    total_baris_d3 = int(co_k["total_baris_valid"]) + int(ch4_k["total_baris_valid"])

    h_co = metrik["hasil"]["ethylene_CO"]["co_ppm"]
    h_eth_co = metrik["hasil"]["ethylene_CO"]["ethylene_ppm"]
    h_ch4 = metrik["hasil"]["ethylene_methane"]["methane_ppm"]
    h_eth_ch4 = metrik["hasil"]["ethylene_methane"]["ethylene_ppm"]

    q_co = kuant["perbandingan_kuantisasi"]["ethylene_CO__co_ppm"]
    q_eth_co = kuant["perbandingan_kuantisasi"]["ethylene_CO__ethylene_ppm"]
    q_ch4 = kuant["perbandingan_kuantisasi"]["ethylene_methane__methane_ppm"]
    q_eth_ch4 = kuant["perbandingan_kuantisasi"]["ethylene_methane__ethylene_ppm"]

    perintah: list[tuple[str, str]] = [
        ("seedPelatihan", str(manifes["seed"])),
        ("panjangJendelaSampel", str(manifes["panjang_jendela_sampel"])),
        ("langkahJendelaSampel", str(manifes["langkah_jendela_sampel"])),
        ("jedaSampel", str(manifes["jeda_sampel"])),
        ("barisEthyleneCO", f"{co_k['total_baris_valid']:,}".replace(",", ".")),
        ("barisEthyleneMethane", f"{ch4_k['total_baris_valid']:,}".replace(",", ".")),
        ("barisGabunganDtiga", f"{total_baris_d3:,}".replace(",", ".")),
        ("selisihMetadataDtiga", f"{co_k['total_baris_valid']:,}".replace(",", ".")),
        ("jendelaDevCO", f"{co_k['jumlah_jendela_pengembangan']:,}".replace(",", ".")),
        ("jendelaUjiCO", f"{co_k['jumlah_jendela_uji_akhir']:,}".replace(",", ".")),
        ("jendelaBuangCO", str(co_k["jumlah_jendela_dibuang_karena_jeda"])),
        ("jendelaDevChEmpat", f"{ch4_k['jumlah_jendela_pengembangan']:,}".replace(",", ".")),
        ("jendelaUjiChEmpat", f"{ch4_k['jumlah_jendela_uji_akhir']:,}".replace(",", ".")),
        ("jendelaBuangChEmpat", str(ch4_k["jumlah_jendela_dibuang_karena_jeda"])),
        ("shaArsipDtigaPendek", manifes["arsip_sha256"][:16]),
        ("shaManifesPendek", metrik["manifes_sha256"][:16]),
        ("shaModelRsPendek", kuant["sha256_model_rs"][:16]),
        ("bobotAktualByte", f"{kuant['ukuran_bobot_aktual_byte']:,}".replace(",", ".")),
        ("anggaranBobotByte", f"{kuant['anggaran_bobot_byte']:,}".replace(",", ".")),
        ("penyanggaKerjaByte", str(kuant["penyangga_kerja_aktual_byte"])),
        ("jumlahVektorAcuan", str(len(vektor_rows))),
        # Metrik CV & Uji Akhir: CO (ethylene_CO)
        ("coBaseCvMae", fmt_id(h_co["baseline"]["cv_luar_rerata"]["mae"])),
        ("coBaseCvStd", fmt_id(h_co["baseline"]["cv_luar_std"]["mae"])),
        ("coBaseUjiMae", fmt_id(h_co["baseline"]["uji_akhir"]["mae"])),
        ("coBaseUjiRmse", fmt_id(h_co["baseline"]["uji_akhir"]["rmse"])),
        ("coBaseUjiBias", fmt_id(h_co["baseline"]["uji_akhir"]["bias"])),
        ("coBaseUjiRdua", fmt_id(h_co["baseline"]["uji_akhir"]["r2"], 3)),
        ("coMlpCvMae", fmt_id(h_co["utama"]["cv_luar_rerata"]["mae"])),
        ("coMlpCvStd", fmt_id(h_co["utama"]["cv_luar_std"]["mae"])),
        ("coMlpUjiMae", fmt_id(h_co["utama"]["uji_akhir"]["mae"])),
        ("coMlpUjiRmse", fmt_id(h_co["utama"]["uji_akhir"]["rmse"])),
        ("coMlpUjiBias", fmt_id(h_co["utama"]["uji_akhir"]["bias"])),
        ("coMlpUjiRdua", fmt_id(h_co["utama"]["uji_akhir"]["r2"], 3)),
        # Ethylene (ethylene_CO)
        ("ethCoBaseCvMae", fmt_id(h_eth_co["baseline"]["cv_luar_rerata"]["mae"])),
        ("ethCoBaseCvStd", fmt_id(h_eth_co["baseline"]["cv_luar_std"]["mae"])),
        ("ethCoBaseUjiMae", fmt_id(h_eth_co["baseline"]["uji_akhir"]["mae"])),
        ("ethCoBaseUjiRmse", fmt_id(h_eth_co["baseline"]["uji_akhir"]["rmse"])),
        ("ethCoBaseUjiBias", fmt_id(h_eth_co["baseline"]["uji_akhir"]["bias"])),
        ("ethCoBaseUjiRdua", fmt_id(h_eth_co["baseline"]["uji_akhir"]["r2"], 3)),
        ("ethCoMlpCvMae", fmt_id(h_eth_co["utama"]["cv_luar_rerata"]["mae"])),
        ("ethCoMlpCvStd", fmt_id(h_eth_co["utama"]["cv_luar_std"]["mae"])),
        ("ethCoMlpUjiMae", fmt_id(h_eth_co["utama"]["uji_akhir"]["mae"])),
        ("ethCoMlpUjiRmse", fmt_id(h_eth_co["utama"]["uji_akhir"]["rmse"])),
        ("ethCoMlpUjiBias", fmt_id(h_eth_co["utama"]["uji_akhir"]["bias"])),
        ("ethCoMlpUjiRdua", fmt_id(h_eth_co["utama"]["uji_akhir"]["r2"], 3)),
        # Metana (ethylene_methane)
        ("chEmpatBaseCvMae", fmt_id(h_ch4["baseline"]["cv_luar_rerata"]["mae"])),
        ("chEmpatBaseCvStd", fmt_id(h_ch4["baseline"]["cv_luar_std"]["mae"])),
        ("chEmpatBaseUjiMae", fmt_id(h_ch4["baseline"]["uji_akhir"]["mae"])),
        ("chEmpatBaseUjiRmse", fmt_id(h_ch4["baseline"]["uji_akhir"]["rmse"])),
        ("chEmpatBaseUjiBias", fmt_id(h_ch4["baseline"]["uji_akhir"]["bias"])),
        ("chEmpatBaseUjiRdua", fmt_id(h_ch4["baseline"]["uji_akhir"]["r2"], 3)),
        ("chEmpatMlpCvMae", fmt_id(h_ch4["utama"]["cv_luar_rerata"]["mae"])),
        ("chEmpatMlpCvStd", fmt_id(h_ch4["utama"]["cv_luar_std"]["mae"])),
        ("chEmpatMlpUjiMae", fmt_id(h_ch4["utama"]["uji_akhir"]["mae"])),
        ("chEmpatMlpUjiRmse", fmt_id(h_ch4["utama"]["uji_akhir"]["rmse"])),
        ("chEmpatMlpUjiBias", fmt_id(h_ch4["utama"]["uji_akhir"]["bias"])),
        ("chEmpatMlpUjiRdua", fmt_id(h_ch4["utama"]["uji_akhir"]["r2"], 3)),
        # Ethylene (ethylene_methane)
        ("ethChEmpatBaseCvMae", fmt_id(h_eth_ch4["baseline"]["cv_luar_rerata"]["mae"])),
        ("ethChEmpatBaseCvStd", fmt_id(h_eth_ch4["baseline"]["cv_luar_std"]["mae"])),
        ("ethChEmpatBaseUjiMae", fmt_id(h_eth_ch4["baseline"]["uji_akhir"]["mae"])),
        ("ethChEmpatBaseUjiRmse", fmt_id(h_eth_ch4["baseline"]["uji_akhir"]["rmse"])),
        ("ethChEmpatBaseUjiBias", fmt_id(h_eth_ch4["baseline"]["uji_akhir"]["bias"])),
        ("ethChEmpatBaseUjiRdua", fmt_id(h_eth_ch4["baseline"]["uji_akhir"]["r2"], 3)),
        ("ethChEmpatMlpCvMae", fmt_id(h_eth_ch4["utama"]["cv_luar_rerata"]["mae"])),
        ("ethChEmpatMlpCvStd", fmt_id(h_eth_ch4["utama"]["cv_luar_std"]["mae"])),
        ("ethChEmpatMlpUjiMae", fmt_id(h_eth_ch4["utama"]["uji_akhir"]["mae"])),
        ("ethChEmpatMlpUjiRmse", fmt_id(h_eth_ch4["utama"]["uji_akhir"]["rmse"])),
        ("ethChEmpatMlpUjiBias", fmt_id(h_eth_ch4["utama"]["uji_akhir"]["bias"])),
        ("ethChEmpatMlpUjiRdua", fmt_id(h_eth_ch4["utama"]["uji_akhir"]["r2"], 3)),
        # Kuantisasi f32 vs simulasi int8
        ("qCoIntDelapanMae", fmt_id(q_co["simulasi_int8"]["mae"])),
        ("qCoSelisihMaks", fmt_id(q_co["selisih_kuantisasi_maks_ppm"], 3)),
        ("qEthCoIntDelapanMae", fmt_id(q_eth_co["simulasi_int8"]["mae"])),
        ("qEthCoSelisihMaks", fmt_id(q_eth_co["selisih_kuantisasi_maks_ppm"], 3)),
        ("qChEmpatIntDelapanMae", fmt_id(q_ch4["simulasi_int8"]["mae"])),
        ("qChEmpatSelisihMaks", fmt_id(q_ch4["selisih_kuantisasi_maks_ppm"], 3)),
        ("qEthChEmpatIntDelapanMae", fmt_id(q_eth_ch4["simulasi_int8"]["mae"])),
        ("qEthChEmpatSelisihMaks", fmt_id(q_eth_ch4["selisih_kuantisasi_maks_ppm"], 3)),
    ]

    if uji_papan_rows:
        d_co = [
            abs(float(r["papan_gas1"]) - float(r["py_gas1"]))
            for r in uji_papan_rows
            if r["kampanye"] == "0"
        ]
        d_eth_co = [
            abs(float(r["papan_eth"]) - float(r["py_eth"]))
            for r in uji_papan_rows
            if r["kampanye"] == "0"
        ]
        d_ch4 = [
            abs(float(r["papan_gas1"]) - float(r["py_gas1"]))
            for r in uji_papan_rows
            if r["kampanye"] == "1"
        ]
        d_eth_ch4 = [
            abs(float(r["papan_eth"]) - float(r["py_eth"]))
            for r in uji_papan_rows
            if r["kampanye"] == "1"
        ]
        d_semua = [float(r["selisih_maks_baris"]) for r in uji_papan_rows]
        perintah.extend(
            [
                ("papanJumlahVektor", str(len(uji_papan_rows))),
                ("papanSelisihMaks", fmt_id(max(d_semua), 4)),
                ("papanSelisihRerata", fmt_id(sum(d_semua) / len(d_semua), 4)),
                ("papanCoSel", f"$\\Delta_{{\\max}}={fmt_id(max(d_co), 4)}\\,\\text{{ppm}}$"),
                ("papanEthCoSel", f"$\\Delta_{{\\max}}={fmt_id(max(d_eth_co), 4)}\\,\\text{{ppm}}$"),
                ("papanChEmpatSel", f"$\\Delta_{{\\max}}={fmt_id(max(d_ch4), 4)}\\,\\text{{ppm}}$"),
                ("papanEthChEmpatSel", f"$\\Delta_{{\\max}}={fmt_id(max(d_eth_ch4), 4)}\\,\\text{{ppm}}$"),
                ("statusTInf", "LULUS"),
            ]
        )
    else:
        perintah.extend(
            [
                ("papanJumlahVektor", "0"),
                ("papanSelisihMaks", "\\emph{[BELUM]}"),
                ("papanSelisihRerata", "\\emph{[BELUM]}"),
                ("papanCoSel", "\\emph{[BELUM]}"),
                ("papanEthCoSel", "\\emph{[BELUM]}"),
                ("papanChEmpatSel", "\\emph{[BELUM]}"),
                ("papanEthChEmpatSel", "\\emph{[BELUM]}"),
                ("statusTInf", "BELUM"),
            ]
        )

    if waktu_papan_rows:
        lat = sorted(float(r["latensi_us"]) for r in waktu_papan_rows)
        n_lat = len(lat)
        med = lat[n_lat // 2] if n_lat % 2 == 1 else 0.5 * (lat[n_lat // 2 - 1] + lat[n_lat // 2])
        p95 = lat[min(int(0.95 * (n_lat - 1)), n_lat - 1)]
        maks = lat[-1]
        with (dat_dir / "latensi_ringkas.dat").open("w", encoding="utf-8") as fl:
            fl.write("# n median_us p95_us maks_us cpu_mhz\n")
            fl.write(f"{n_lat} {med:.3f} {p95:.3f} {maks:.3f} {waktu_papan_rows[0]['cpu_mhz']}\n")
        perintah.extend(
            [
                ("papanWaktuJumlah", str(n_lat)),
                ("papanWaktuMedianUs", fmt_id(med, 1)),
                ("papanWaktuPsembilanlimaUs", fmt_id(p95, 1)),
                ("papanWaktuMaksUs", fmt_id(maks, 1)),
                ("papanCpuMhz", str(waktu_papan_rows[0]["cpu_mhz"])),
                ("papanCachePanas", str(waktu_papan_rows[0]["cache_panas"])),
            ]
        )
    else:
        perintah.extend(
            [
                ("papanWaktuJumlah", "0"),
                ("papanWaktuMedianUs", "\\emph{[BELUM]}"),
                ("papanWaktuPsembilanlimaUs", "\\emph{[BELUM]}"),
                ("papanWaktuMaksUs", "\\emph{[BELUM]}"),
                ("papanCpuMhz", "\\emph{[BELUM]}"),
                ("papanCachePanas", "\\emph{[BELUM]}"),
            ]
        )

    if fw_sha_path.is_file():
        fw_sha = fw_sha_path.read_text(encoding="utf-8").strip().split()[0][:16]
        perintah.append(("shaFirmwarePendek", fw_sha))
    else:
        perintah.append(("shaFirmwarePendek", "\\emph{[BELUM]}"))

    nilai_lines = [
        "% DIBANGKITKAN OTOMATIS OLEH tools/bangkit_nilai_laporan.py -- JANGAN DIEDIT MANUAL.",
        "% Sumber: hasil/manifes_uji.json, hasil/metrik_P3.json, hasil/dampak_kuantisasi_M4.json",
    ]
    for nama, isi in perintah:
        nilai_lines.append(f"\\newcommand{{\\{nama}}}{{{isi}}}")

    nilai_path = ROOT_WS / "dok" / "nilai.tex"
    nilai_path.write_text("\n".join(nilai_lines) + "\n", encoding="utf-8")
    print(f"Berkas nilai.tex dan .dat diperbarui: {nilai_path}")


if __name__ == "__main__":
    main()
