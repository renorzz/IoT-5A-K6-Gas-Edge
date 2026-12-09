#!/usr/bin/env python3
"""Pembaca bertahap (chunked) dan pemverifikasi integritas SHA-256 dataset D3 (T-DAT-01, Bagian 5.3.1)."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pandas as pd
import yaml

ROOT_WS = Path(__file__).resolve().parent.parent


def muat_konfigurasi(path_konfig: Path | None = None) -> dict[str, Any]:
    """Memuat konfigurasi dari src/konfigurasi.yaml (jika ada) atau src/konfigurasi.contoh.yaml."""
    if path_konfig is None:
        lokal = ROOT_WS / "src" / "konfigurasi.yaml"
        contoh = ROOT_WS / "src" / "konfigurasi.contoh.yaml"
        path_konfig = lokal if lokal.is_file() else contoh
    with path_konfig.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def verifikasi_sha256_berkas(path_arsip: Path, path_checksums: Path) -> str:
    """Memastikan hash SHA-256 arsip unduhan cocok dengan data/checksums.sha256."""
    expected: dict[str, str] = {}
    with path_checksums.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            digest, fname = line.split(maxsplit=1)
            expected[fname.strip()] = digest.strip().lower()

    nama_file = path_arsip.name
    if nama_file not in expected:
        raise KeyError(f"Checksum untuk {nama_file} tidak ditemukan di {path_checksums}")

    h = hashlib.sha256()
    with path_arsip.open("rb") as f:
        for blok in iter(lambda: f.read(1024 * 1024), b""):
            h.update(blok)
    aktual = h.hexdigest().lower()

    if aktual != expected[nama_file]:
        raise ValueError(
            f"SHA-256 {nama_file} tidak cocok! diharapkan={expected[nama_file]}, aktual={aktual}"
        )
    return aktual


def baca_kampanye_chunked(
    path_arsip: Path,
    nama_berkas_dalam_zip: str,
    chunk_size_baris: int,
) -> Iterator[tuple[np.ndarray, int, int]]:
    """Membaca satu berkas kampanye D3 secara bertahap (chunked).

    Yields:
        (array_float64_shape_Nx19, baris_valid_chunk, baris_dibuang_chunk)
    """
    with zipfile.ZipFile(path_arsip, "r") as zf:
        with zf.open(nama_berkas_dalam_zip, "r") as f:
            reader = pd.read_csv(
                f,
                sep=r"\s+",
                skiprows=1,
                header=None,
                dtype=np.float64,
                chunksize=chunk_size_baris,
                engine="c",
            )
            for chunk_df in reader:
                n_awal = len(chunk_df)
                chunk_bersih = chunk_df.dropna()
                n_valid = len(chunk_bersih)
                n_dibuang = n_awal - n_valid
                if n_valid > 0:
                    yield chunk_bersih.to_numpy(dtype=np.float64), n_valid, n_dibuang


def hitung_total_baris_kampanye(
    path_arsip: Path,
    nama_berkas_dalam_zip: str,
    chunk_size_baris: int,
) -> tuple[int, int, float, float]:
    """Menghitung jumlah baris valid, baris dibuang, serta rentang waktu (t_min, t_max)."""
    total_valid = 0
    total_dibuang = 0
    t_min = float("inf")
    t_max = float("-inf")

    for arr, n_valid, n_dibuang in baca_kampanye_chunked(
        path_arsip, nama_berkas_dalam_zip, chunk_size_baris
    ):
        total_valid += n_valid
        total_dibuang += n_dibuang
        if arr[0, 0] < t_min:
            t_min = float(arr[0, 0])
        if arr[-1, 0] > t_max:
            t_max = float(arr[-1, 0])

    return total_valid, total_dibuang, t_min, t_max
