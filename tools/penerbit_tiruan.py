#!/usr/bin/env python3
"""Penerbit tiruan (stub) Kelas 5A — Milestone M2 (Tugas P3/D3).

Menerbitkan muatan JSON UTF-8 sesuai kontrak_mqtt_v1.0.md dan kontrak_ota_v1.0.md
agar pasangan Kelas 5C dapat menguji ingestion, validasi skema, deduplikasi, dan
dasbor sebelum papan ESP32-S3 siap.

ATURAN WAJIB (Bagian 1.5 & 17.1):
1. Seluruh muatan yang diterbitkan skrip ini WAJIB memuat `"synthetic": true`.
2. Kredensial broker dibaca dari variabel lingkungan (IOT5_*) atau konfigurasi
   lokal yang masuk .gitignore — dilarang menulis sandi/token di dalam skrip.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import ssl
import sys
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
FW_VERSION = "0.1.0-stub"
MAKS_UKURAN_MUATAN_BYTE = 4096
KANAL_SENSOR = [f"s{i:02d}" for i in range(16)]


def baca_konfigurasi_lokal(path_yaml: Path) -> dict[str, Any]:
    """Membaca src/konfigurasi.yaml jika ada dan PyYAML terpasang."""
    if not path_yaml.is_file():
        return {}
    try:
        import yaml  # type: ignore
    except ImportError:
        return {}
    with path_yaml.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data if isinstance(data, dict) else {}


def ambil_pengaturan(args: argparse.Namespace) -> dict[str, Any]:
    """Menggabungkan argumen CLI, env var IOT5_*, dan konfigurasi lokal tanpa rahasia hardcoded."""
    root_ws = Path(__file__).resolve().parent.parent
    cfg = baca_konfigurasi_lokal(root_ws / "src" / "konfigurasi.yaml")
    mqtt_cfg = cfg.get("mqtt", {}) if isinstance(cfg.get("mqtt"), dict) else {}

    host = args.host or os.getenv("IOT5_MQTT_HOST") or mqtt_cfg.get("broker_host") or "localhost"
    port_raw = args.port or os.getenv("IOT5_MQTT_PORT") or mqtt_cfg.get("broker_port") or 1883
    use_tls_env = os.getenv("IOT5_MQTT_TLS", "").lower() in {"1", "true", "yes"}
    use_tls = bool(args.tls or use_tls_env or mqtt_cfg.get("use_tls", False))
    if args.no_tls:
        use_tls = False

    tenant = args.tenant or os.getenv("IOT5_TENANT") or mqtt_cfg.get("tenant") or "g06"
    device_id = args.device_id or os.getenv("IOT5_DEVICE_ID") or mqtt_cfg.get("device_id") or "g06-b01"
    username = os.getenv("IOT5_MQTT_USERNAME") or mqtt_cfg.get("username") or ""
    password = os.getenv("IOT5_MQTT_PASSWORD") or mqtt_cfg.get("password") or ""

    return {
        "host": str(host),
        "port": int(port_raw),
        "use_tls": use_tls,
        "tenant": str(tenant),
        "device_id": str(device_id),
        "username": str(username),
        "password": str(password),
    }


class PembangunMuatanStub:
    """Pembangun muatan kontrak v1.0 untuk P3/D3 dengan `synthetic: true` permanen."""

    def __init__(self, tenant: str, device_id: str, mode: str = "replay") -> None:
        if mode not in {"replay", "live"}:
            raise ValueError("mode wajib 'replay' atau 'live'")
        self.tenant = tenant
        self.device_id = device_id
        self.mode = mode
        self.t0 = time.monotonic()
        self.seq = 1

    def topik(self, kategori: str, subtopik: str) -> str:
        return f"iot5/{self.tenant}/{self.device_id}/{kategori}/{subtopik}"

    def _next_msg_id(self, awalan: str | None = None) -> str:
        n = self.seq
        self.seq += 1
        if awalan:
            return f"{self.device_id}-{awalan}-{n:09d}"
        return f"{self.device_id}-{n:09d}"

    def _header(self, awalan: str | None = None) -> dict[str, Any]:
        ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "schema_version": SCHEMA_VERSION,
            "device_id": self.device_id,
            "msg_id": self._next_msg_id(awalan),
            "ts": ts,
            "ts_sync": True,
            "uptime_ms": int((time.monotonic() - self.t0) * 1000),
            "fw_version": FW_VERSION,
            "mode": self.mode,
            "synthetic": True,  # WAJIB true untuk penerbit tiruan (Bagian 1.5)
        }

    def state_online(self, status: str, alasan: str, slot_aktif: str = "ota_0") -> dict[str, Any]:
        muatan = self._header("state")
        muatan.update({"status": status, "alasan": alasan, "slot_aktif": slot_aktif})
        return muatan

    def telemetry_raw(self, langkah: int) -> dict[str, Any]:
        nilai_adc = [int(1500 + 250 * math.sin(0.2 * langkah + i)) for i in range(16)]
        resistansi_kohm = [round(40000.0 / max(v, 1), 4) for v in nilai_adc]
        muatan = self._header()
        muatan.update(
            {
                "kanal": KANAL_SENSOR,
                "nilai_adc": nilai_adc,
                "nilai_satuan": "LSB",
                "resistansi_kohm": resistansi_kohm,
                "suhu_c": None,
                "kelembapan_rh": None,
                "catatan": "Data sintetis penerbit tiruan M2 (bukan pembacaan fisik).",
            }
        )
        return muatan

    def telemetry_inference_p3(self, langkah: int) -> dict[str, Any]:
        co = round(max(0.0, 120.0 + 40.0 * math.sin(0.15 * langkah)), 3)
        ch4 = round(max(0.0, 60.0 + 25.0 * math.cos(0.12 * langkah)), 3)
        c2h4 = round(max(0.0, 5.0 + 2.0 * math.sin(0.25 * langkah)), 3)
        muatan = self._header()
        muatan.update(
            {
                "model_id": "P3-D3-stub",
                "model_sha256": "0" * 64,
                "tugas": "regresi",
                "label": None,
                "label_idx": None,
                "skor": None,
                "nilai": {
                    "co_ppm": co,
                    "methane_ppm": ch4,
                    "ethylene_ppm": c2h4,
                },
                "nilai_satuan": "ppm",
                "latensi_inferensi_us": 420,
                "sumber_cuplikan": (
                    f"D3:sintetis_m2:baris{langkah:05d}" if self.mode == "replay" else None
                ),
            }
        )
        return muatan

    def telemetry_health(self, slot_aktif: str = "ota_0") -> dict[str, Any]:
        muatan = self._header()
        muatan.update(
            {
                "heap_bebas_byte": 245760,
                "rssi_dbm": -58,
                "reconnect_count": 0,
                "publish_gagal_count": 0,
                "reset_reason": "power_on",
                "slot_aktif": slot_aktif,
            }
        )
        return muatan

    def event_alarm(self, nilai_pemicu: float, ambang: float) -> dict[str, Any]:
        muatan = self._header("alarm")
        muatan.update(
            {
                "jenis": "konsentrasi_tinggi",
                "tingkat": "peringatan",
                "nilai_pemicu": nilai_pemicu,
                "ambang": ambang,
                "pesan": "Simulasi ambang terlampaui oleh penerbit tiruan M2.",
            }
        )
        return muatan

    def ota_status(self, state: str = "IDLE", alasan: str | None = None) -> dict[str, Any]:
        muatan = self._header("ota")
        muatan.update(
            {
                "campaign_id": "ota-stub-00",
                "state": state,
                "state_sebelumnya": "IDLE",
                "alasan": alasan,
                "chunk_diterima": 0,
                "chunk_total": 0,
                "fw_version_berjalan": FW_VERSION,
                "fw_version_sasaran": FW_VERSION,
                "slot_aktif": "ota_0",
                "slot_sasaran": "ota_1",
            }
        )
        return muatan


def validasi_muatan_kontrak(topik: str, payload: dict[str, Any]) -> bytes:
    """Memastikan seluruh medan wajib, `synthetic: true`, dan ukuran <= 4096 B terpenuhi."""
    medan_wajib = {
        "schema_version",
        "device_id",
        "msg_id",
        "ts",
        "ts_sync",
        "uptime_ms",
        "fw_version",
        "mode",
        "synthetic",
    }
    hilang = medan_wajib - payload.keys()
    if hilang:
        raise ValueError(f"Medan wajib hilang pada {topik}: {sorted(hilang)}")
    if payload.get("synthetic") is not True:
        raise ValueError(f"Pelanggaran integritas pada {topik}: synthetic wajib true")

    mentah = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(mentah) > MAKS_UKURAN_MUATAN_BYTE:
        raise ValueError(f"Muatan {topik} melebihi {MAKS_UKURAN_MUATAN_BYTE} B ({len(mentah)} B)")
    return mentah


def jalankan_dry_run(pembangun: PembangunMuatanStub, jumlah: int) -> None:
    contoh = [
        (pembangun.topik("state", "online"), 1, True, pembangun.state_online("online", "boot")),
        (pembangun.topik("ota", "status"), 1, False, pembangun.ota_status("IDLE", None)),
    ]
    for i in range(jumlah):
        contoh.append((pembangun.topik("telemetry", "raw"), 0, False, pembangun.telemetry_raw(i)))
        contoh.append(
            (pembangun.topik("telemetry", "inference"), 1, False, pembangun.telemetry_inference_p3(i))
        )
    contoh.append((pembangun.topik("telemetry", "health"), 1, False, pembangun.telemetry_health()))
    contoh.append((pembangun.topik("event", "alarm"), 1, False, pembangun.event_alarm(160.0, 150.0)))
    contoh.append(
        (pembangun.topik("state", "online"), 1, True, pembangun.state_online("offline", "shutdown"))
    )

    for topik, qos, retain, payload in contoh:
        mentah = validasi_muatan_kontrak(topik, payload)
        print(f"[DRY-RUN] topic={topik} qos={qos} retain={retain} bytes={len(mentah)}")
        print(json.dumps(payload, indent=2, ensure_ascii=False))


def jalankan_mqtt_nyata(cfg: dict[str, Any], pembangun: PembangunMuatanStub, jumlah: int, jeda: float) -> None:
    try:
        import paho.mqtt.client as mqtt  # type: ignore
    except ImportError as exc:
        raise SystemExit(
            "Pustaka 'paho-mqtt' belum terpasang. Pasang di venv (`pip install paho-mqtt`) "
            "atau jalankan dengan `--dry-run` untuk inspeksi JSON."
        ) from exc

    klien = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cfg["device_id"])
    if cfg["username"]:
        klien.username_pw_set(cfg["username"], cfg["password"])
    if cfg["use_tls"]:
        klien.tls_set(cert_reqs=ssl.CERT_REQUIRED)

    topik_state = pembangun.topik("state", "online")
    will_bytes = validasi_muatan_kontrak(topik_state, pembangun.state_online("offline", "will"))
    klien.will_set(topik_state, payload=will_bytes, qos=1, retain=True)

    klien.connect(cfg["host"], cfg["port"], keepalive=30)
    klien.loop_start()

    try:
        boot_bytes = validasi_muatan_kontrak(topik_state, pembangun.state_online("online", "boot"))
        klien.publish(topik_state, boot_bytes, qos=1, retain=True).wait_for_publish()

        topik_ota = pembangun.topik("ota", "status")
        ota_bytes = validasi_muatan_kontrak(topik_ota, pembangun.ota_status("IDLE", None))
        klien.publish(topik_ota, ota_bytes, qos=1, retain=False).wait_for_publish()

        for i in range(jumlah):
            t_raw = pembangun.topik("telemetry", "raw")
            b_raw = validasi_muatan_kontrak(t_raw, pembangun.telemetry_raw(i))
            klien.publish(t_raw, b_raw, qos=0, retain=False)

            t_inf = pembangun.topik("telemetry", "inference")
            b_inf = validasi_muatan_kontrak(t_inf, pembangun.telemetry_inference_p3(i))
            klien.publish(t_inf, b_inf, qos=1, retain=False).wait_for_publish()

            if i % 10 == 0:
                t_hlth = pembangun.topik("telemetry", "health")
                b_hlth = validasi_muatan_kontrak(t_hlth, pembangun.telemetry_health())
                klien.publish(t_hlth, b_hlth, qos=1, retain=False).wait_for_publish()

            print(f"[TERBIT #{i+1}/{jumlah}] inference & raw terkirim (synthetic=true)")
            time.sleep(jeda)
    finally:
        shut_bytes = validasi_muatan_kontrak(
            topik_state, pembangun.state_online("offline", "shutdown")
        )
        klien.publish(topik_state, shut_bytes, qos=1, retain=True).wait_for_publish()
        klien.loop_stop()
        klien.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Penerbit tiruan MQTT M2 Kelas 5A (P3/D3)")
    parser.add_argument("--host", help="Host broker MQTT (default: env IOT5_MQTT_HOST / localhost)")
    parser.add_argument("--port", type=int, help="Port broker MQTT (default: 1883)")
    parser.add_argument("--tls", action="store_true", help="Aktifkan TLS")
    parser.add_argument("--no-tls", action="store_true", help="Nonaktifkan TLS")
    parser.add_argument("--tenant", help="Pengenal kelompok (default: g06)")
    parser.add_argument("--device-id", help="Pengenal perangkat (default: g06-b01)")
    parser.add_argument("--mode", choices=["replay", "live"], default="replay")
    parser.add_argument("--jumlah", type=int, default=3, help="Jumlah siklus pesan telemetri")
    parser.add_argument("--jeda", type=float, default=1.0, help="Jeda antarsiklus (detik)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Cetak dan validasi seluruh muatan kontrak tanpa menyambung ke broker",
    )
    args = parser.parse_args()

    cfg = ambil_pengaturan(args)
    pembangun = PembangunMuatanStub(cfg["tenant"], cfg["device_id"], mode=args.mode)

    if args.dry_run:
        jalankan_dry_run(pembangun, args.jumlah)
    else:
        jalankan_mqtt_nyata(cfg, pembangun, args.jumlah, args.jeda)


if __name__ == "__main__":
    main()
