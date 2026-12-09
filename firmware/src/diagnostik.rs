//! Modul diagnostik, kesehatan perangkat, dan penghitung galat (Gambar 7.1 & Lampiran A.3.3).

use esp_idf_svc::sys::{
    esp_get_free_heap_size, esp_reset_reason, esp_reset_reason_t_ESP_RST_BROWNOUT,
    esp_reset_reason_t_ESP_RST_INT_WDT, esp_reset_reason_t_ESP_RST_PANIC,
    esp_reset_reason_t_ESP_RST_POWERON, esp_reset_reason_t_ESP_RST_SW,
    esp_reset_reason_t_ESP_RST_TASK_WDT, esp_reset_reason_t_ESP_RST_WDT,
};
use std::sync::atomic::{AtomicU32, Ordering};

/// Penghitung status operasional untuk muatan `telemetry/health`.
#[derive(Debug, Default)]
pub struct PenghitungDiagnostik {
    pub reconnect_count: AtomicU32,
    pub publish_gagal_count: AtomicU32,
}

impl PenghitungDiagnostik {
    pub const fn new() -> Self {
        Self {
            reconnect_count: AtomicU32::new(0),
            publish_gagal_count: AtomicU32::new(0),
        }
    }

    pub fn catat_reconnect(&self) {
        self.reconnect_count.fetch_add(1, Ordering::Relaxed);
    }

    pub fn catat_publish_gagal(&self) {
        self.publish_gagal_count.fetch_add(1, Ordering::Relaxed);
    }

    pub fn snapshot(&self, rssi_dbm: i32, slot_aktif: &str) -> SnapshotKesehatan {
        SnapshotKesehatan {
            heap_bebas_byte: unsafe { esp_get_free_heap_size() },
            rssi_dbm,
            reconnect_count: self.reconnect_count.load(Ordering::Relaxed),
            publish_gagal_count: self.publish_gagal_count.load(Ordering::Relaxed),
            reset_reason: baca_reset_reason(),
            slot_aktif: slot_aktif.to_string(),
        }
    }
}

/// Cuplikan metrik kesehatan untuk dikirim ke `telemetry/health`.
#[derive(Debug, Clone)]
pub struct SnapshotKesehatan {
    pub heap_bebas_byte: u32,
    pub rssi_dbm: i32,
    pub reconnect_count: u32,
    pub publish_gagal_count: u32,
    pub reset_reason: &'static str,
    pub slot_aktif: String,
}

/// Memetakan kode alasan reset ESP-IDF ke string yang mudah diaudit (termasuk watchdog rollback).
pub fn baca_reset_reason() -> &'static str {
    let r = unsafe { esp_reset_reason() };
    #[allow(non_upper_case_globals)]
    match r {
        esp_reset_reason_t_ESP_RST_POWERON => "power_on",
        esp_reset_reason_t_ESP_RST_SW => "software_reset",
        esp_reset_reason_t_ESP_RST_PANIC => "panic",
        esp_reset_reason_t_ESP_RST_INT_WDT => "interrupt_wdt",
        esp_reset_reason_t_ESP_RST_TASK_WDT => "task_wdt",
        esp_reset_reason_t_ESP_RST_WDT => "rtc_wdt",
        esp_reset_reason_t_ESP_RST_BROWNOUT => "brownout",
        _ => "other",
    }
}
