// build.rs — Meneruskan konfigurasi ESP-IDF dan menyuntikkan variabel lokal (.env)
// saat kompilasi tanpa menyimpan kredensial di repositori (Bagian 17.1).

use std::fs;
use std::path::Path;

fn main() {
    embuild::espidf::sysenv::output();

    // Berkas .env lokal bersifat opsional dan masuk .gitignore.
    let env_path = Path::new(".env");
    println!("cargo:rerun-if-changed=.env");

    if let Ok(contents) = fs::read_to_string(env_path) {
        for raw_line in contents.lines() {
            let line = raw_line.trim();
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            if let Some((key, val)) = line.split_once('=') {
                let k = key.trim();
                let v = val.trim().trim_matches('"').trim_matches('\'');
                if k.starts_with("IOT5_") {
                    println!("cargo:rustc-env={k}={v}");
                }
            }
        }
    }
}
