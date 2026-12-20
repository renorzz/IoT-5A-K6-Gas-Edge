//! Modul jaringan: Wi-Fi, SNTP (`ts_sync`), dan klien MQTT/TLS (Gambar 7.1 & Lampiran A).
//!
//! Kredensial TIDAK PERNAH ditulis di dalam kode (Bagian 17.1).
//! Nilai dibaca saat kompilasi dari `firmware/.env` (diabaikan oleh `.gitignore`)
//! atau variabel lingkungan sistem (`IOT5_*`).

use crate::telemetri::{bangun_topik, susun_muatan_state_online, KategoriTopik, KonteksTelemetri};
use crate::akuisisi::ModeOperasi;
use esp_idf_svc::eventloop::EspSystemEventLoop;
use esp_idf_svc::hal::modem::Modem;
use esp_idf_svc::mqtt::client::{
    EspMqttClient, EspMqttConnection, LwtConfiguration, MqttClientConfiguration, QoS,
};
use esp_idf_svc::nvs::EspDefaultNvsPartition;
use esp_idf_svc::sntp::EspSntp;
use esp_idf_svc::sys::{esp_crt_bundle_attach, EspError};
use esp_idf_svc::wifi::{AuthMethod, BlockingWifi, ClientConfiguration, Configuration, EspWifi};
use log::info;
use std::time::Duration;

pub const WIFI_SSID: &str = match option_env!("IOT5_WIFI_SSID") {
    Some(v) => v,
    None => "",
};
pub const WIFI_PASSWORD: &str = match option_env!("IOT5_WIFI_PASSWORD") {
    Some(v) => v,
    None => "",
};
pub const MQTT_BROKER_URL: &str = match option_env!("IOT5_MQTT_BROKER_URL") {
    Some(v) => v,
    None => "",
};
pub const MQTT_USERNAME: &str = match option_env!("IOT5_MQTT_USERNAME") {
    Some(v) => v,
    None => "",
};
pub const MQTT_PASSWORD: &str = match option_env!("IOT5_MQTT_PASSWORD") {
    Some(v) => v,
    None => "",
};
pub const TENANT_DEFAULT: &str = match option_env!("IOT5_TENANT") {
    Some(v) if !v.is_empty() => v,
    _ => "g06",
};
pub const DEVICE_ID_DEFAULT: &str = match option_env!("IOT5_DEVICE_ID") {
    Some(v) if !v.is_empty() => v,
    _ => "g06-b01",
};
pub const MODE_DEFAULT: &str = match option_env!("IOT5_MODE") {
    Some(v) if !v.is_empty() => v,
    _ => "replay",
};

/// Mengembalikan `true` jika konfigurasi Wi-Fi dan broker MQTT tersedia (bukan mode bench offline M1).
pub fn jaringan_dikonfigurasi() -> bool {
    !WIFI_SSID.is_empty() && !MQTT_BROKER_URL.is_empty()
}

/// Menghubungkan ESP32-S3 ke Wi-Fi dan menunggu alamat IP.
pub fn hubungkan_wifi(
    modem: Modem<'static>,
    sys_loop: &EspSystemEventLoop,
    nvs: &EspDefaultNvsPartition,
) -> Result<EspWifi<'static>, EspError> {
    let mut esp_wifi = EspWifi::new(modem, sys_loop.clone(), Some(nvs.clone()))?;
    let mut wifi = BlockingWifi::wrap(&mut esp_wifi, sys_loop.clone())?;

    let auth = if WIFI_PASSWORD.is_empty() {
        AuthMethod::None
    } else {
        AuthMethod::WPA2Personal
    };

    wifi.set_configuration(&Configuration::Client(ClientConfiguration {
        ssid: WIFI_SSID.try_into().unwrap_or_default(),
        password: WIFI_PASSWORD.try_into().unwrap_or_default(),
        auth_method: auth,
        ..Default::default()
    }))?;

    wifi.start()?;
    info!("Wi-Fi dimulai, menghubungkan ke SSID '{WIFI_SSID}'...");
    wifi.connect()?;
    wifi.wait_netif_up()?;
    info!("Wi-Fi terhubung dan antarmuka jaringan siap.");

    Ok(esp_wifi)
}

/// Menginisialisasi klien SNTP agar `stempel_waktu_utc_iso8601` memperoleh `ts_sync = true`.
pub fn mulai_sntp() -> Result<EspSntp<'static>, EspError> {
    let sntp = EspSntp::new_default()?;
    info!("Layanan SNTP aktif untuk sinkronisasi waktu UTC.");
    Ok(sntp)
}

/// Membuka klien MQTT (mendukung TLS `mqtts://`) dan mendaftarkan pesan wasiat (LWT) `state/online`.
pub fn buat_klien_mqtt(
    ctx: &KonteksTelemetri,
    mode: ModeOperasi,
    slot_aktif: &str,
) -> Result<(EspMqttClient<'static>, EspMqttConnection), EspError> {
    let topik_state = bangun_topik(&ctx.tenant, &ctx.device_id, KategoriTopik::State, "online");
    let muatan_will = serde_json::to_vec(&susun_muatan_state_online(
        ctx,
        mode,
        "offline",
        "will",
        slot_aktif,
    ))
    .unwrap_or_default();

    let pakai_tls = MQTT_BROKER_URL.starts_with("mqtts://") || MQTT_BROKER_URL.starts_with("wss://");
    let username = if MQTT_USERNAME.is_empty() { None } else { Some(MQTT_USERNAME) };
    let password = if MQTT_PASSWORD.is_empty() { None } else { Some(MQTT_PASSWORD) };

    let config = MqttClientConfiguration {
        client_id: Some(&ctx.device_id),
        keep_alive_interval: Some(Duration::from_secs(30)),
        reconnect_timeout: Some(Duration::from_secs(5)),
        network_timeout: Duration::from_secs(10),
        buffer_size: 8192,
        out_buffer_size: 2048,
        username,
        password,
        crt_bundle_attach: if pakai_tls {
            Some(esp_crt_bundle_attach)
        } else {
            None
        },
        lwt: Some(LwtConfiguration {
            topic: &topik_state,
            payload: &muatan_will,
            qos: QoS::AtLeastOnce,
            retain: true,
        }),
        ..Default::default()
    };

    EspMqttClient::new(MQTT_BROKER_URL, &config)
}

/// Membaca kekuatan sinyal Wi-Fi (RSSI dBm) saat ini untuk `telemetry/health`.
pub fn baca_rssi_dbm() -> i32 {
    let mut ap_info = esp_idf_svc::sys::wifi_ap_record_t::default();
    let err = unsafe { esp_idf_svc::sys::esp_wifi_sta_get_ap_info(&mut ap_info) };
    if err == esp_idf_svc::sys::ESP_OK {
        ap_info.rssi as i32
    } else {
        0
    }
}
