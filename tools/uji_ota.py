#!/usr/bin/env python3
"""Alat bantu uji protokol OTA 10-state Kelas 5A (T-OTA-01 s.d. T-OTA-07).

Mendukung:
1. Pembuatan manifes `ota/offer` dan pemecahan biner `.bin` menjadi potongan `ota/chunk`
   berukuran 2048 byte (base64 + SHA-256 per potongan) sesuai `kontrak/kontrak_ota_v1.0.md`.
2. Eksekusi skenario uji T-OTA-01..07 ke broker MQTT dan perekaman transisi `ota/status`
   ke `hasil/ota_status_T-OTA-0<n>.log`.
3. `--uji-unit` untuk memverifikasi pembentukan manifes, chunking, dan simulasi skenario tanpa broker.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_WS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from penerbit_tiruan import ambil_pengaturan  # noqa: E402

SCHEMA_VERSION = "1.0"
CHUNK_SIZE_BYTE = 2048


def buat_potongan_biner(
    data_bin: bytes,
    campaign_id: str,
    device_id: str,
    chunk_size: int = CHUNK_SIZE_BYTE,
) -> list[dict[str, Any]]:
    """Memecah biner firmware menjadi daftar muatan `ota/chunk` sesuai Listing B.2."""
    total_chunks = max(1, (len(data_bin) + chunk_size - 1) // chunk_size)
    hasil: list[dict[str, Any]] = []
    for seq in range(total_chunks):
        awal = seq * chunk_size
        potong = data_bin[awal : awal + chunk_size]
        hasil.append(
            {
                "schema_version": SCHEMA_VERSION,
                "campaign_id": campaign_id,
                "device_id": device_id,
                "seq": seq,
                "total": total_chunks,
                "data": base64.b64encode(potong).decode("ascii"),
                "chunk_sha256": hashlib.sha256(potong).hexdigest(),
            }
        )
    return hasil


def buat_manifes_offer(
    data_bin: bytes,
    campaign_id: str,
    device_id: str,
    fw_version: str,
    fw_version_code: int,
    min_fw_version_code: int = 1,
    allow_downgrade: bool = False,
    timeout_unduh_s: int = 300,
    timeout_self_test_s: int = 60,
    palsukan_sha256: bool = False,
    paksa_ukuran_berlebih: bool = False,
) -> dict[str, Any]:
    """Menyusun muatan `ota/offer` sesuai Listing B.1."""
    sha_hex = hashlib.sha256(data_bin).hexdigest()
    if palsukan_sha256:
        sha_hex = ("0" if sha_hex[0] != "0" else "f") + sha_hex[1:]
    chunk_count = max(1, (len(data_bin) + CHUNK_SIZE_BYTE - 1) // CHUNK_SIZE_BYTE)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema_version": SCHEMA_VERSION,
        "campaign_id": campaign_id,
        "device_id": device_id,
        "ts": ts,
        "fw_version": fw_version,
        "fw_version_code": fw_version_code,
        "fw_sha256": sha_hex,
        "fw_size_byte": 8_388_608 if paksa_ukuran_berlebih else len(data_bin),
        "chunk_size_byte": CHUNK_SIZE_BYTE,
        "chunk_count": chunk_count,
        "chunk_encoding": "base64",
        "min_fw_version_code": min_fw_version_code,
        "allow_downgrade": allow_downgrade,
        "timeout_unduh_s": timeout_unduh_s,
        "timeout_self_test_s": timeout_self_test_s,
    }


def siapkan_urutan_chunk_skenario(
    chunks: list[dict[str, Any]],
    skenario: str,
) -> list[dict[str, Any]]:
    """Menyesuaikan urutan/kelengkapan potongan untuk skenario T-OTA-01..07."""
    if skenario == "T-OTA-03":
        # Putus di tengah (hanya kirim separuh potongan agar timeout_unduh_s terpicu)
        return chunks[: max(1, len(chunks) // 2)]
    if skenario == "T-OTA-07" and len(chunks) >= 3:
        # Sisipkan duplikat dan acak urutan untuk menguji penulisan idempoten
        acak = list(chunks)
        acak[0], acak[1] = acak[1], acak[0]
        acak.insert(2, chunks[0])
        return acak
    return chunks


def jalankan_skenario_mqtt(args: argparse.Namespace) -> None:
    try:
        import paho.mqtt.client as mqtt  # type: ignore
    except ImportError as exc:
        raise SystemExit("Pustaka `paho-mqtt` belum terpasang. Pasang `pip install paho-mqtt`.") from exc

    cfg = ambil_pengaturan(args)
    data_bin = args.biner.read_bytes()
    skenario = args.skenario
    campaign_id = f"{skenario.lower()}-{int(time.time())}"

    manifes = buat_manifes_offer(
        data_bin=data_bin,
        campaign_id=campaign_id,
        device_id=cfg["device_id"],
        fw_version=args.fw_version,
        fw_version_code=args.fw_version_code,
        timeout_unduh_s=15 if skenario == "T-OTA-03" else 300,
        palsukan_sha256=(skenario == "T-OTA-02"),
    )
    chunks = siapkan_urutan_chunk_skenario(
        buat_potongan_biner(data_bin, campaign_id, cfg["device_id"]), skenario
    )

    log_path = ROOT_WS / "hasil" / f"ota_status_{skenario}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    topik_offer = f"iot5/{cfg['tenant']}/{cfg['device_id']}/ota/offer"
    topik_chunk = f"iot5/{cfg['tenant']}/{cfg['device_id']}/ota/chunk"
    topik_status = f"iot5/{cfg['tenant']}/{cfg['device_id']}/ota/status"
    topik_ack = f"iot5/{cfg['tenant']}/{cfg['device_id']}/ota/ack"

    catatan_log: list[str] = []

    def on_message(_client: Any, _userdata: Any, msg: Any) -> None:
        teks = msg.payload.decode("utf-8", errors="replace")
        baris = f"[{dt.datetime.now(dt.timezone.utc).isoformat()}] {msg.topic} -> {teks}"
        print(baris)
        catatan_log.append(baris)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"ota-runner-{cfg['device_id']}")
    if cfg["username"]:
        client.username_pw_set(cfg["username"], cfg["password"])
    if cfg["use_tls"]:
        import ssl

        client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
    client.on_message = on_message
    client.connect(cfg["host"], cfg["port"], keepalive=30)
    client.loop_start()
    client.subscribe(topik_status, qos=1)
    client.subscribe(topik_ack, qos=1)
    time.sleep(0.5)

    client.publish(topik_offer, json.dumps(manifes, separators=(",", ":")), qos=1).wait_for_publish()
    time.sleep(1.0)

    if skenario != "T-OTA-06":
        for ch in chunks:
            client.publish(topik_chunk, json.dumps(ch, separators=(",", ":")), qos=1).wait_for_publish()
            time.sleep(0.06)  # <= 20 pesan/detik sesuai batas kontrak

    tunggu = time.monotonic() + args.tunggu_detik
    while time.monotonic() < tunggu:
        time.sleep(0.5)

    client.loop_stop()
    client.disconnect()

    log_path.write_text("\n".join(catatan_log) + "\n", encoding="utf-8")
    print(f"Log OTA tersimpan ke: {log_path}")


def jalankan_uji_unit() -> None:
    contoh_bin = bytes((i % 251 for i in range(5000)))
    m_ok = buat_manifes_offer(contoh_bin, "ota-test-01", "g06-b01", "0.2.0", 2)
    assert m_ok["chunk_count"] == 3
    assert m_ok["fw_size_byte"] == 5000

    m_bad = buat_manifes_offer(contoh_bin, "ota-test-02", "g06-b01", "0.2.0", 2, palsukan_sha256=True)
    assert m_bad["fw_sha256"] != m_ok["fw_sha256"]

    chunks = buat_potongan_biner(contoh_bin, "ota-test-01", "g06-b01")
    assert len(chunks) == 3
    assert sum(len(base64.b64decode(c["data"])) for c in chunks) == 5000

    c_t03 = siapkan_urutan_chunk_skenario(chunks, "T-OTA-03")
    assert len(c_t03) == 1
    c_t07 = siapkan_urutan_chunk_skenario(chunks, "T-OTA-07")
    assert len(c_t07) == 4 and c_t07[0]["seq"] == 1 and c_t07[2]["seq"] == 0

    print("UJI UNIT OTA RUNNER LULUS (manifes, chunking 2048 B, T-OTA-02/03/07 terverifikasi).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Penguji kampanye OTA Kelas 5A (T-OTA-01..07)")
    parser.add_argument("--uji-unit", action="store_true", help="Jalankan uji unit lokal tanpa broker")
    parser.add_argument("--skenario", choices=[f"T-OTA-0{i}" for i in range(1, 8)], default="T-OTA-01")
    parser.add_argument("--biner", type=Path, help="Berkas biner firmware .bin sasaran")
    parser.add_argument("--fw-version", default="0.2.0")
    parser.add_argument("--fw-version-code", type=int, default=2)
    parser.add_argument("--tunggu-detik", type=int, default=35)
    parser.add_argument("--host", help="Host broker MQTT")
    parser.add_argument("--port", type=int, help="Port broker MQTT")
    parser.add_argument("--tenant", help="Tenant MQTT")
    parser.add_argument("--device-id", help="Device ID MQTT")
    parser.add_argument("--tls", action="store_true")
    parser.add_argument("--no-tls", action="store_true")
    args = parser.parse_args()

    if args.uji_unit:
        jalankan_uji_unit()
        return

    if not args.biner or not args.biner.is_file():
        raise SystemExit("Berikan berkas biner valid melalui `--biner <path.bin>`.")
    jalankan_skenario_mqtt(args)


if __name__ == "__main__":
    main()
