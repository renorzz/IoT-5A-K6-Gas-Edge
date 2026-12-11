#!/usr/bin/env python3
"""Penangkap dan pengurai keluaran uji papan ESP32-S3 (Milestone M4: T-INF-01 s.d. T-INF-03).

Membaca log serial papan (dari `--log`, `--stdin` hasil pipe `espflash monitor`,
atau `--serial /dev/cu.usbmodem...`) dan menulis:
1. `hasil/uji_acuan_papan.csv` (>= 100 vektor acuan & selisih terhadap simulasi Python)
2. `hasil/waktu_inferensi.csv` (>= 1000 pengulangan waktu inferensi + frekuensi CPU & status cache)
3. `dok/dat/latensi_cdf.dat` (pasangan nilai & proporsi kumulatif untuk gnuplot Gambar 2)
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import Iterable

import numpy as np

ROOT_WS = Path(__file__).resolve().parent.parent
AMBANG_SELISIH_PPM = 0.05

RE_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
RE_ACUAN = re.compile(r"UJI_ACUAN_CSV:([^\r\n]+)")
RE_WAKTU = re.compile(r"WAKTU_INF_CSV:([^\r\n]+)")
RE_REPLAY = re.compile(
    r"\[replay #(\d+)\]\s+sumber=Some\(\"([^\"]+)\"\),\s+"
    r"co=([0-9eE.+-]+)\s+ppm,\s+ch4=([0-9eE.+-]+)\s+ppm,\s+"
    r"c2h4=([0-9eE.+-]+)\s+ppm,\s+latensi=(\d+)\s+us"
)


def urai_baris_log(baris_iter: Iterable[str]) -> tuple[list[list[str]], list[list[str]]]:
    """Mengurai baris log serial menjadi daftar baris uji acuan dan waktu inferensi."""
    baris_acuan: list[list[str]] = []
    baris_waktu: list[list[str]] = []

    for raw in baris_iter:
        bersih = RE_ANSI.sub("", raw)
        m_a = RE_ACUAN.search(bersih)
        if m_a:
            kol = [k.strip() for k in m_a.group(1).split(",")]
            if len(kol) == 8:
                baris_acuan.append(kol)
        m_w = RE_WAKTU.search(bersih)
        if m_w:
            kol = [k.strip() for k in m_w.group(1).split(",")]
            if len(kol) == 4:
                baris_waktu.append(kol)
        if "BENCH_M4_SELESAI" in bersih:
            break

    return baris_acuan, baris_waktu


def urai_baris_replay(baris_iter: Iterable[str], batas_baris: int = 120) -> list[list[str]]:
    """Mengurai baris log `[replay #...]` untuk T-RPL-01 menjadi baris CSV."""
    baris_replay: list[list[str]] = []
    for raw in baris_iter:
        bersih = RE_ANSI.sub("", raw)
        m = RE_REPLAY.search(bersih)
        if m:
            baris_replay.append(
                [m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)]
            )
            if len(baris_replay) >= batas_baris:
                break
    return baris_replay


def simpan_keluaran_replay(baris_replay: list[list[str]], hasil_dir: Path) -> dict[str, int]:
    """Menulis hasil/replay_hasil.csv untuk bukti T-RPL-01."""
    hasil_dir.mkdir(parents=True, exist_ok=True)
    path_replay = hasil_dir / "replay_hasil.csv"
    with path_replay.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["indeks", "sumber_cuplikan", "co_ppm", "methane_ppm", "ethylene_ppm", "latensi_us"])
        w.writerows(baris_replay)
    return {"jumlah_replay": len(baris_replay)}


def simpan_keluaran_m4(
    baris_acuan: list[list[str]],
    baris_waktu: list[list[str]],
    hasil_dir: Path,
    dat_dir: Path,
) -> dict[str, float | int | bool]:
    """Menulis hasil/uji_acuan_papan.csv, hasil/waktu_inferensi.csv, dan dok/dat/latensi_cdf.dat."""
    hasil_dir.mkdir(parents=True, exist_ok=True)
    dat_dir.mkdir(parents=True, exist_ok=True)

    # 1. hasil/uji_acuan_papan.csv (T-INF-01, T-INF-02)
    path_acuan = hasil_dir / "uji_acuan_papan.csv"
    with path_acuan.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "id",
                "kampanye",
                "py_gas1",
                "papan_gas1",
                "py_eth",
                "papan_eth",
                "selisih_maks_baris",
                "latensi_us",
            ]
        )
        w.writerows(baris_acuan)

    selisih_arr = np.array([float(r[6]) for r in baris_acuan], dtype=np.float64) if baris_acuan else np.array([])
    selisih_maks = float(np.max(selisih_arr)) if len(selisih_arr) else float("nan")
    selisih_rerata = float(np.mean(selisih_arr)) if len(selisih_arr) else float("nan")
    melebihi = int(np.sum(selisih_arr > AMBANG_SELISIH_PPM)) if len(selisih_arr) else 0

    # 2. hasil/waktu_inferensi.csv (T-INF-03)
    path_waktu = hasil_dir / "waktu_inferensi.csv"
    with path_waktu.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["iterasi", "latensi_us", "cache_panas", "cpu_mhz"])
        w.writerows(baris_waktu)

    lat_us = np.array([float(r[1]) for r in baris_waktu], dtype=np.float64) if baris_waktu else np.array([])
    if len(lat_us):
        urut = np.sort(lat_us)
        n = len(urut)
        median_us = float(np.median(urut))
        p95_us = float(np.percentile(urut, 95))
        maks_us = float(urut[-1])

        # 3. dok/dat/latensi_cdf.dat (Lampiran D.2.3: pasangan nilai & proporsi kumulatif)
        path_cdf = dat_dir / "latensi_cdf.dat"
        with path_cdf.open("w", encoding="utf-8") as f:
            f.write("# latensi_us proporsi_kumulatif\n")
            for i, val in enumerate(urut, start=1):
                f.write(f"{val:.3f} {i / n:.6f}\n")
    else:
        median_us = p95_us = maks_us = float("nan")

    return {
        "jumlah_vektor": len(baris_acuan),
        "selisih_maks_ppm": selisih_maks,
        "selisih_rerata_ppm": selisih_rerata,
        "melebihi_ambang": melebihi,
        "lulus_acuan": len(baris_acuan) >= 100 and melebihi == 0,
        "jumlah_waktu": len(baris_waktu),
        "median_us": median_us,
        "p95_us": p95_us,
        "maks_us": maks_us,
        "lulus_waktu": len(baris_waktu) >= 1000,
    }


def jalankan_uji_unit() -> None:
    """Uji unit pengurai log serial dengan data sintetis di memori (tanpa menulis hasil/)."""
    import tempfile

    sintetis_log = [
        "I (1200) iot5_edge_5a: UJI_ACUAN_CSV_HEADER:id,kampanye,py_gas1,papan_gas1,py_eth,papan_eth,selisih_maks_baris,latensi_us",
    ]
    for i in range(105):
        sintetis_log.append(
            f"\x1b[32mI (1205) iot5_edge_5a: UJI_ACUAN_CSV:{i},0,10.000000,10.000100,2.000000,2.000050,0.000100,410\x1b[0m"
        )
    sintetis_log.append("I (1300) iot5_edge_5a: WAKTU_INF_CSV_HEADER:iterasi,latensi_us,cache_panas,cpu_mhz")
    for i in range(1000):
        sintetis_log.append(f"\x1b[32mI (1305) iot5_edge_5a: WAKTU_INF_CSV:{i},{400 + (i % 25)},true,240\x1b[0m")
    sintetis_log.append("I (1400) iot5_edge_5a: BENCH_M4_SELESAI")

    acuan, waktu = urai_baris_log(sintetis_log)
    assert acuan[0][7] == "410"
    assert waktu[0][3] == "240"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        ringkas = simpan_keluaran_m4(acuan, waktu, tmp_path / "hasil", tmp_path / "dat")
        assert ringkas["lulus_acuan"] is True
        assert ringkas["lulus_waktu"] is True
        assert (tmp_path / "hasil" / "uji_acuan_papan.csv").is_file()
        assert (tmp_path / "hasil" / "waktu_inferensi.csv").is_file()
        assert (tmp_path / "dat" / "latensi_cdf.dat").is_file()

        log_replay = [
            'I (2000) iot5_edge_5a: [replay #0] sumber=Some("D3:vektor_acuan:id000:kamp0"), co=12.345 ppm, ch4=0.000 ppm, c2h4=1.234 ppm, latensi=492 us',
            'I (7000) iot5_edge_5a: [replay #1] sumber=Some("D3:vektor_acuan:id001:kamp1"), co=0.000 ppm, ch4=45.678 ppm, c2h4=2.345 ppm, latensi=493 us',
        ]
        baris_rpl = urai_baris_replay(log_replay, batas_baris=10)
        assert len(baris_rpl) == 2
        ringkas_rpl = simpan_keluaran_replay(baris_rpl, tmp_path / "hasil")
        assert ringkas_rpl["jumlah_replay"] == 2
        assert (tmp_path / "hasil" / "replay_hasil.csv").is_file()

    print("UJI UNIT PARSER M4 & REPLAY LULUS (105 vektor acuan, 1000 sampel waktu, replay CSV terverifikasi).")


def baca_dari_serial(port: str, baud: int) -> Iterable[str]:
    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Pustaka 'pyserial' belum terpasang. Pasang `pip install pyserial` atau "
            "gunakan `--stdin` / `--log <berkas.log>`."
        ) from exc

    with serial.Serial(port, baud, timeout=1.0) as ser:
        while True:
            raw = ser.readline().decode("utf-8", errors="replace")
            if raw:
                sys.stdout.write(raw)
                sys.stdout.flush()
                yield raw
                if "BENCH_M4_SELESAI" in raw:
                    break


def main() -> None:
    parser = argparse.ArgumentParser(description="Tangkap & urai keluaran uji M4 ESP32-S3")
    sumber = parser.add_mutually_exclusive_group(required=True)
    sumber.add_argument("--log", type=Path, help="Baca dari berkas log serial tersimpan")
    sumber.add_argument("--stdin", action="store_true", help="Baca dari stdin (pipe espflash monitor)")
    sumber.add_argument("--serial", help="Baca langsung dari port serial (mis. /dev/cu.usbmodem101)")
    sumber.add_argument("--uji-unit", action="store_true", help="Jalankan uji unit parser di memori")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate serial (default: 115200)")
    parser.add_argument(
        "--mode",
        choices=("m4", "replay"),
        default="m4",
        help="Mode tangkapan: m4 (uji acuan & latensi) atau replay (T-RPL-01)",
    )
    parser.add_argument(
        "--jumlah-replay",
        type=int,
        default=120,
        help="Jumlah baris [replay #...] yang ditangkap pada --mode replay (default: 120)",
    )
    args = parser.parse_args()

    if args.uji_unit:
        jalankan_uji_unit()
        return

    if args.mode == "replay":
        if args.log:
            with args.log.open("r", encoding="utf-8", errors="replace") as f:
                baris_rpl = urai_baris_replay(f, batas_baris=args.jumlah_replay)
        elif args.stdin:
            baris_rpl = urai_baris_replay(sys.stdin, batas_baris=args.jumlah_replay)
        else:
            baris_rpl = urai_baris_replay(
                baca_dari_serial(args.serial, args.baud), batas_baris=args.jumlah_replay
            )
        ringkas_rpl = simpan_keluaran_replay(baris_rpl, ROOT_WS / "hasil")
        print("=== RINGKASAN TANGKAPAN REPLAY T-RPL-01 ===")
        for k, v in ringkas_rpl.items():
            print(f"  {k}: {v}")
        return

    if args.log:
        with args.log.open("r", encoding="utf-8", errors="replace") as f:
            acuan, waktu = urai_baris_log(f)
    elif args.stdin:
        acuan, waktu = urai_baris_log(sys.stdin)
    else:
        acuan, waktu = urai_baris_log(baca_dari_serial(args.serial, args.baud))

    ringkas = simpan_keluaran_m4(acuan, waktu, ROOT_WS / "hasil", ROOT_WS / "dok" / "dat")
    print("=== RINGKASAN TANGKAPAN UJI PAPAN M4 ===")
    for k, v in ringkas.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
