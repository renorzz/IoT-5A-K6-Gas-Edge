//! Titik masuk utama firmware Embedded Rust ESP32-S3-N16R8 (Jalur B: `std` di atas ESP-IDF).
//!
//! Arsitektur modul mengikuti Gambar 7.1:
//! `akuisisi` -> `inferensi` (terpisah dari jaringan) -> `telemetri` -> `jaringan` + `ota` + `diagnostik`.

mod akuisisi;
mod diagnostik;
mod inferensi;
mod jaringan;
mod model;
mod ota;
mod telemetri;
mod vektor_acuan;

use crate::akuisisi::ModeOperasi;
use crate::diagnostik::PenghitungDiagnostik;
use crate::inferensi::KampanyeD3;
use crate::ota::{ManifesOta, OtaAlasan, OtaState, PengelolaOta, PotonganOta};
use crate::telemetri::{
    bangun_topik, susun_muatan_alarm, susun_muatan_health, susun_muatan_inferensi,
    susun_muatan_raw, susun_muatan_state_online, KategoriTopik, KonteksTelemetri,
    PembatasAlarm, PembatasLaju,
};
use esp_idf_svc::eventloop::EspSystemEventLoop;
use esp_idf_svc::hal::peripherals::Peripherals;
use esp_idf_svc::mqtt::client::{EspMqttClient, EspMqttConnection, EventPayload, QoS};
use esp_idf_svc::nvs::EspDefaultNvsPartition;
use esp_idf_svc::ota::EspOta;
use log::{error, info, warn};
use std::sync::{mpsc, Arc};
use std::time::{Duration, Instant};

fn terbitkan_json<T: serde::Serialize>(
    client: &mut EspMqttClient<'_>,
    topik: &str,
    qos: QoS,
    retain: bool,
    muatan: &T,
    diag: &PenghitungDiagnostik,
) -> bool {
    let Ok(bytes) = serde_json::to_vec(muatan) else {
        diag.catat_publish_gagal();
        return false;
    };
    if let Err(e) = client.enqueue(topik, qos, retain, &bytes) {
        warn!("Gagal enqueue MQTT ke {topik}: {e:?}");
        diag.catat_publish_gagal();
        return false;
    }
    true
}

fn jalankan_uji_bench_lokal(ctx: &KonteksTelemetri, slot_aktif: &str) {
    // Tunggu enumerasi USB-Serial/JTAG setelah reset agar tangkapan serial awal tidak terpotong.
    std::thread::sleep(Duration::from_secs(2));
    info!("=== MODE BENCH LOKAL M1/M4 (tanpa kredensial Wi-Fi/MQTT di .env) ===");
    info!(
        "Perangkat: tenant={}, device_id={}, fw={}, slot_aktif={}, model_sha256={}",
        ctx.tenant, ctx.device_id, ctx.fw_version, slot_aktif, model::MODEL_SHA256
    );
    info!(
        "Ukuran bobot terkompilasi: {} byte (batas anggaran: {} byte)",
        inferensi::ukuran_bobot_byte(),
        model::ANGGARAN_BOBOT_BYTE
    );

    let sampel = akuisisi::baca_cuplikan_replay(0);
    let ringkas_acuan = inferensi::jalankan_uji_vektor_acuan(true);
    info!(
        "Uji vektor acuan ({} vektor): selisih_maks={:.6} ppm, selisih_rerata={:.6} ppm, melebihi_ambang={}, lulus={}",
        ringkas_acuan.jumlah_vektor,
        ringkas_acuan.selisih_maks_ppm,
        ringkas_acuan.selisih_rerata_ppm,
        ringkas_acuan.jumlah_melebihi_ambang,
        ringkas_acuan.lulus
    );

    let cpu_mhz = unsafe { esp_idf_svc::sys::esp_rom_get_cpu_ticks_per_us() };
    let stat_waktu = inferensi::ukur_waktu_inferensi(&sampel.vektor_fitur, 50, cpu_mhz, true);
    info!(
        "Benchmark inferensi lokal ({}x, cache_panas={}, cpu={} MHz): median={} us, p95={} us, maks={} us",
        stat_waktu.jumlah_ulang,
        stat_waktu.cache_panas,
        stat_waktu.cpu_mhz,
        stat_waktu.median_us,
        stat_waktu.p95_us,
        stat_waktu.maks_us
    );
    info!("BENCH_M4_SELESAI");

    let mut idx = 0_usize;
    loop {
        let s = akuisisi::baca_cuplikan_replay(idx);
        let kamp = if s.kode_kampanye == 0 {
            KampanyeD3::EthyleneCo
        } else {
            KampanyeD3::EthyleneMethane
        };
        let h = inferensi::jalankan_inferensi(&s.vektor_fitur, kamp);
        info!(
            "[replay #{idx}] sumber={:?}, co={:.3} ppm, ch4={:.3} ppm, c2h4={:.3} ppm, latensi={} us",
            s.sumber_cuplikan, h.nilai_ppm[0], h.nilai_ppm[1], h.nilai_ppm[2], h.latensi_us
        );
        idx = idx.wrapping_add(1);
        std::thread::sleep(Duration::from_secs(5));
    }
}

enum PesanMasukOta {
    Terhubung,
    Terputus,
    Published,
    Offer(Vec<u8>),
    Chunk(Vec<u8>),
}

fn jalankan_loop_rx_mqtt(
    conn: &mut EspMqttConnection,
    tx: &mpsc::Sender<PesanMasukOta>,
    diag: &PenghitungDiagnostik,
    offer_topic: &str,
    chunk_topic: &str,
) {
    while let Ok(event) = conn.next() {
        match event.payload() {
            EventPayload::Connected(_) => {
                let _ = tx.send(PesanMasukOta::Terhubung);
            }
            EventPayload::Disconnected => {
                diag.catat_reconnect();
                let _ = tx.send(PesanMasukOta::Terputus);
            }
            EventPayload::Published(_) => {
                let _ = tx.send(PesanMasukOta::Published);
            }
            EventPayload::Received { topic: Some(t), data, .. } => {
                if t == offer_topic {
                    let _ = tx.send(PesanMasukOta::Offer(data.to_vec()));
                } else if t == chunk_topic {
                    let _ = tx.send(PesanMasukOta::Chunk(data.to_vec()));
                }
            }
            EventPayload::Error(e) => {
                warn!("Galat klien MQTT: {e:?}");
            }
            _ => {}
        }
    }
}

fn main() -> anyhow::Result<()> {
    esp_idf_svc::sys::link_patches();
    esp_idf_svc::log::EspLogger::initialize_default();

    let peripherals = Peripherals::take()?;
    let sys_loop = EspSystemEventLoop::take()?;
    let nvs = EspDefaultNvsPartition::take()?;

    let mut ota_hal = EspOta::new()?;
    let pending_verify = PengelolaOta::cek_apakah_pending_verify(&ota_hal);
    let slot_aktif = ota_hal
        .get_running_slot()
        .map(|s| s.label.to_string())
        .unwrap_or_else(|_| "ota_0".to_string());
    let slot_sasaran = ota_hal
        .get_update_slot()
        .map(|s| s.label.to_string())
        .unwrap_or_else(|_| "ota_1".to_string());

    let ctx = KonteksTelemetri::new(jaringan::TENANT_DEFAULT, jaringan::DEVICE_ID_DEFAULT);
    let diag = Arc::new(PenghitungDiagnostik::new());
    let mode_awal = if jaringan::MODE_DEFAULT.eq_ignore_ascii_case("live") {
        ModeOperasi::Live
    } else {
        ModeOperasi::Replay
    };

    // Simulasi T-OTA-05 (-failtest): kegagalan boot sebelum konfirmasi OTA memicu rollback bootloader.
    if pending_verify && cfg!(feature = "failtest") {
        error!("Simulasi T-OTA-05 (-failtest): memicu panic pra-konfirmasi agar bootloader rollback.");
        panic!("Simulasi T-OTA-05 boot gagal (-failtest)");
    }

    // Langkah 1 & 2 uji mandiri OTA sebelum menyalakan jaringan bila boot dari slot baru.
    if pending_verify {
        info!("Slot aktif ({slot_aktif}) berstatus Unverified -> memulai SELF_TEST OTA.");
        if cfg!(feature = "fail_selftest") || !ota::jalankan_self_test_lokal() {
            error!("SELF_TEST lokal gagal! Memicu rollback ke slot sebelumnya.");
            return Err(ota_hal.mark_running_slot_invalid_and_reboot().into());
        }
    }

    if !jaringan::jaringan_dikonfigurasi() {
        if pending_verify {
            warn!("Jaringan belum dikonfigurasi pada slot Unverified; menandai slot valid hanya untuk mode bench.");
            ota_hal.mark_running_slot_valid()?;
        }
        jalankan_uji_bench_lokal(&ctx, &slot_aktif);
        return Ok(());
    }

    let _wifi = jaringan::hubungkan_wifi(peripherals.modem, &sys_loop, &nvs)?;
    let _sntp = jaringan::mulai_sntp()?;
    let (mut mqtt_client, mut mqtt_conn) = jaringan::buat_klien_mqtt(&ctx, mode_awal, &slot_aktif)?;

    let topik_state = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::State, "online");
    let topik_inf = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Telemetry, "inference");
    let topik_raw = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Telemetry, "raw");
    let topik_health = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Telemetry, "health");
    let topik_alarm = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Event, "alarm");
    let topik_ota_offer = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Ota, "offer");
    let topik_ota_chunk = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Ota, "chunk");
    let topik_ota_status = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Ota, "status");
    let topik_ota_ack = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::Ota, "ack");

    let mut pengelola_ota = PengelolaOta::new(slot_aktif.clone(), slot_sasaran);

    let (tx_ota, rx_ota) = mpsc::channel::<PesanMasukOta>();
    let diag_rx = Arc::clone(&diag);
    let offer_match = topik_ota_offer.clone();
    let chunk_match = topik_ota_chunk.clone();

    std::thread::scope(|scope| -> anyhow::Result<()> {
        std::thread::Builder::new()
            .stack_size(6144)
            .spawn_scoped(scope, move || {
                jalankan_loop_rx_mqtt(
                    &mut mqtt_conn,
                    &tx_ota,
                    &diag_rx,
                    &offer_match,
                    &chunk_match,
                );
            })?;

        // Tunggu EventPayload::Connected dari broker (maks 60 detik untuk timeout_self_test_s).
        const TIMEOUT_SELF_TEST_S: u64 = 60;
        let mulai_self_test = Instant::now();
        let mut mqtt_terhubung = false;
        let mut tertunda_offer: Vec<Vec<u8>> = Vec::new();
        let mut tertunda_chunk: Vec<Vec<u8>> = Vec::new();

        let batas_awal = if pending_verify {
            Duration::from_secs(TIMEOUT_SELF_TEST_S)
        } else {
            Duration::from_secs(5)
        };
        while !mqtt_terhubung && mulai_self_test.elapsed() < batas_awal {
            match rx_ota.recv_timeout(Duration::from_millis(250)) {
                Ok(PesanMasukOta::Terhubung) => mqtt_terhubung = true,
                Ok(PesanMasukOta::Offer(raw)) => tertunda_offer.push(raw),
                Ok(PesanMasukOta::Chunk(raw)) => tertunda_chunk.push(raw),
                _ => {}
            }
        }

        let _ = mqtt_client.subscribe(&topik_ota_offer, QoS::AtLeastOnce);
        let _ = mqtt_client.subscribe(&topik_ota_chunk, QoS::AtLeastOnce);

        // Terbitkan status online retained (Bagian 9.4 & Listing A.3).
        let online_msg = susun_muatan_state_online(&ctx, mode_awal, "online", "boot", &slot_aktif);
        let mut terbit_awal_ok = mqtt_terhubung
            && terbitkan_json(&mut mqtt_client, &topik_state, QoS::AtLeastOnce, true, &online_msg, &diag);

        if terbit_awal_ok && pending_verify {
            let mut puback_ok = false;
            while !puback_ok && mulai_self_test.elapsed() < Duration::from_secs(TIMEOUT_SELF_TEST_S) {
                match rx_ota.recv_timeout(Duration::from_millis(250)) {
                    Ok(PesanMasukOta::Published) => puback_ok = true,
                    Ok(PesanMasukOta::Offer(raw)) => tertunda_offer.push(raw),
                    Ok(PesanMasukOta::Chunk(raw)) => tertunda_chunk.push(raw),
                    _ => {}
                }
            }
            terbit_awal_ok = puback_ok;
        }

        // Langkah 3 uji mandiri OTA pasca-boot (Lampiran B.4): konfirmasi bila terbit + PUBACK berhasil.
        if pending_verify {
            if terbit_awal_ok {
                pengelola_ota.state = OtaState::SELF_TEST;
                let st_self = pengelola_ota.susun_status(&ctx, None);
                let _ = terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st_self, &diag);

                ota_hal.mark_running_slot_valid()?;
                pengelola_ota.state_sebelumnya = OtaState::SELF_TEST;
                pengelola_ota.state = OtaState::CONFIRMED;
                let st_conf = pengelola_ota.susun_status(&ctx, None);
                let _ = terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st_conf, &diag);

                pengelola_ota.state_sebelumnya = OtaState::CONFIRMED;
                pengelola_ota.state = OtaState::IDLE;
                let st_idle = pengelola_ota.susun_status(&ctx, Some(OtaAlasan::KampanyeSelesai));
                let _ = terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st_idle, &diag);
            } else {
                let alasan_rb = if mulai_self_test.elapsed() >= Duration::from_secs(TIMEOUT_SELF_TEST_S) {
                    OtaAlasan::SelfTestTimeout
                } else {
                    OtaAlasan::SelfTestGagal
                };
                pengelola_ota.state_sebelumnya = OtaState::SELF_TEST;
                pengelola_ota.state = OtaState::ROLLED_BACK;
                let st_rb = pengelola_ota.susun_status(&ctx, Some(alasan_rb));
                let _ = terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st_rb, &diag);
                std::thread::sleep(Duration::from_millis(500));
                return Err(ota_hal.mark_running_slot_invalid_and_reboot().into());
            }
        } else {
            let st_boot = pengelola_ota.susun_status(&ctx, None);
            let _ = terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st_boot, &diag);
        }

        let mut limit_raw = PembatasLaju::per_detik(10);
        let mut limit_inf = PembatasLaju::per_detik(1);
        let mut limit_health = PembatasLaju::per_interval(Duration::from_secs(60));
        let mut limit_alarm = PembatasAlarm::default();
        let kanal_str: Vec<String> = akuisisi::KANAL_SENSOR.iter().map(|s| (*s).to_string()).collect();
        let mut indeks_replay = 0_usize;

        for raw in tertunda_offer {
            if let Ok(manifes) = serde_json::from_slice::<ManifesOta>(&raw) {
                for st in pengelola_ota.tangani_offer(&ctx, manifes) {
                    terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st, &diag);
                }
            }
        }
        for raw in tertunda_chunk {
            if let Ok(potongan) = serde_json::from_slice::<PotonganOta>(&raw) {
                let (ack_opt, status_list, _) = pengelola_ota.tangani_chunk(&ctx, potongan);
                if let Some(ack) = ack_opt {
                    terbitkan_json(&mut mqtt_client, &topik_ota_ack, QoS::AtLeastOnce, false, &ack, &diag);
                }
                for st in status_list {
                    terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st, &diag);
                }
            }
        }

        loop {
            while let Ok(pesan) = rx_ota.try_recv() {
                match pesan {
                    PesanMasukOta::Terhubung => {
                        let _ = mqtt_client.subscribe(&topik_ota_offer, QoS::AtLeastOnce);
                        let _ = mqtt_client.subscribe(&topik_ota_chunk, QoS::AtLeastOnce);
                        let m = susun_muatan_state_online(&ctx, mode_awal, "online", "boot", &slot_aktif);
                        terbitkan_json(&mut mqtt_client, &topik_state, QoS::AtLeastOnce, true, &m, &diag);
                    }
                    PesanMasukOta::Terputus => {
                        warn!("Sambungan MQTT terputus; klien menunggu reconnect otomatis.");
                    }
                    PesanMasukOta::Published => {}
                    PesanMasukOta::Offer(raw) => match serde_json::from_slice::<ManifesOta>(&raw) {
                        Ok(manifes) => {
                            for st in pengelola_ota.tangani_offer(&ctx, manifes) {
                                if st.state == OtaState::FAILED && limit_alarm.boleh_terbit("ota_gagal") {
                                    let alasan_str = st.alasan.as_deref().unwrap_or("gagal");
                                    let al = susun_muatan_alarm(
                                        &ctx,
                                        mode_awal,
                                        "ota_gagal",
                                        "peringatan",
                                        0.0,
                                        0.0,
                                        &format!("OTA gagal pada tahap OFFERED: {alasan_str}"),
                                    );
                                    terbitkan_json(&mut mqtt_client, &topik_alarm, QoS::AtLeastOnce, false, &al, &diag);
                                }
                                terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st, &diag);
                            }
                        }
                        Err(e) => warn!("Manifes OTA tidak dapat diurai: {e:?}"),
                    },
                    PesanMasukOta::Chunk(raw) => match serde_json::from_slice::<PotonganOta>(&raw) {
                        Ok(potongan) => {
                            let (ack_opt, status_list, siap_reboot) =
                                pengelola_ota.tangani_chunk(&ctx, potongan);
                            if let Some(ack) = ack_opt {
                                terbitkan_json(&mut mqtt_client, &topik_ota_ack, QoS::AtLeastOnce, false, &ack, &diag);
                            }
                            for st in status_list {
                                if st.state == OtaState::FAILED && limit_alarm.boleh_terbit("ota_gagal") {
                                    let alasan_str = st.alasan.as_deref().unwrap_or("gagal");
                                    let al = susun_muatan_alarm(
                                        &ctx,
                                        mode_awal,
                                        "ota_gagal",
                                        "peringatan",
                                        0.0,
                                        0.0,
                                        &format!("OTA gagal saat proses chunk/verifikasi: {alasan_str}"),
                                    );
                                    terbitkan_json(&mut mqtt_client, &topik_alarm, QoS::AtLeastOnce, false, &al, &diag);
                                }
                                terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st, &diag);
                            }
                            if siap_reboot {
                                info!("OTA siap boot! Restart perangkat dalam 500 ms...");
                                std::thread::sleep(Duration::from_millis(500));
                                esp_idf_svc::hal::reset::restart();
                            }
                        }
                        Err(e) => warn!("Potongan OTA tidak dapat diurai: {e:?}"),
                    },
                }
            }

            for st in pengelola_ota.periksa_timeout_unduh(&ctx) {
                if st.state == OtaState::FAILED && limit_alarm.boleh_terbit("ota_gagal") {
                    let al = susun_muatan_alarm(
                        &ctx,
                        mode_awal,
                        "ota_gagal",
                        "peringatan",
                        0.0,
                        0.0,
                        "OTA timeout unduh potongan.",
                    );
                    terbitkan_json(&mut mqtt_client, &topik_alarm, QoS::AtLeastOnce, false, &al, &diag);
                }
                terbitkan_json(&mut mqtt_client, &topik_ota_status, QoS::AtLeastOnce, false, &st, &diag);
            }

            let sampel = match mode_awal {
                ModeOperasi::Replay => {
                    let s = akuisisi::baca_cuplikan_replay(indeks_replay);
                    indeks_replay = indeks_replay.wrapping_add(1);
                    s
                }
                ModeOperasi::Live => akuisisi::baca_sensor_live_kerangka(),
            };

            if !sampel.valid_rentang && limit_alarm.boleh_terbit("sensor_di_luar_rentang") {
                let al = susun_muatan_alarm(
                    &ctx,
                    sampel.mode,
                    "sensor_di_luar_rentang",
                    "peringatan",
                    0.0,
                    32767.0,
                    "Pembacaan ADC di luar rentang wajar.",
                );
                terbitkan_json(&mut mqtt_client, &topik_alarm, QoS::AtLeastOnce, false, &al, &diag);
            }

            if limit_raw.boleh_terbit() {
                let raw_msg = susun_muatan_raw(
                    &ctx,
                    sampel.mode,
                    &kanal_str,
                    &sampel.nilai_adc,
                    &sampel.resistansi_kohm,
                );
                terbitkan_json(&mut mqtt_client, &topik_raw, QoS::AtMostOnce, false, &raw_msg, &diag);
            }

            if limit_inf.boleh_terbit() {
                let kamp = if sampel.kode_kampanye == 0 {
                    KampanyeD3::EthyleneCo
                } else {
                    KampanyeD3::EthyleneMethane
                };
                let hasil = inferensi::jalankan_inferensi(&sampel.vektor_fitur, kamp);
                if (hasil.nilai_ppm[0] > 300.0 || hasil.nilai_ppm[1] > 300.0 || hasil.nilai_ppm[2] > 30.0)
                    && limit_alarm.boleh_terbit("konsentrasi_tinggi")
                {
                    let (pemicu, ambang) = if hasil.nilai_ppm[2] > 30.0 {
                        (hasil.nilai_ppm[2], 30.0)
                    } else if hasil.nilai_ppm[0] > 300.0 {
                        (hasil.nilai_ppm[0], 300.0)
                    } else {
                        (hasil.nilai_ppm[1], 300.0)
                    };
                    let al = susun_muatan_alarm(
                        &ctx,
                        sampel.mode,
                        "konsentrasi_tinggi",
                        "peringatan",
                        pemicu,
                        ambang,
                        "Prediksi konsentrasi gas melampaui ambang peringatan.",
                    );
                    terbitkan_json(&mut mqtt_client, &topik_alarm, QoS::AtLeastOnce, false, &al, &diag);
                }
                let inf_msg = susun_muatan_inferensi(&ctx, sampel.mode, &hasil, sampel.sumber_cuplikan);
                terbitkan_json(&mut mqtt_client, &topik_inf, QoS::AtLeastOnce, false, &inf_msg, &diag);
            }

            if limit_health.boleh_terbit() {
                let rssi = jaringan::baca_rssi_dbm();
                let snap = diag.snapshot(rssi, &slot_aktif);
                let h_msg = susun_muatan_health(&ctx, mode_awal, &snap);
                terbitkan_json(&mut mqtt_client, &topik_health, QoS::AtLeastOnce, false, &h_msg, &diag);
            }

            std::thread::sleep(Duration::from_millis(100));
        }

        #[allow(unreachable_code)]
        Ok(())
    })?;

    Ok(())
}
