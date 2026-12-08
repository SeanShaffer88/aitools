#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    tauri_win11_x64_lib::run();
}
