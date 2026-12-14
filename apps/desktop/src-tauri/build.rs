fn main() {
    println!("cargo:rerun-if-changed=icons/icon.png");
    println!("cargo:rerun-if-changed=icons/tray/32x32.rgba");
    assert!(std::path::Path::new("icons/icon.png").is_file(), "missing approved NEXUS icon");
    assert_eq!(std::fs::metadata("icons/tray/32x32.rgba").expect("missing tray icon").len(), 4096);
    tauri_build::build();
}
