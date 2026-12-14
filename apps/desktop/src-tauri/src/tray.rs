//! Native tray actions use the existing window lifecycle.
use tauri::{
    Manager,
    menu::{Menu, MenuItem},
    tray::TrayIconBuilder,
};

pub fn install(app: &tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    let open = MenuItem::with_id(
        app, "nexus-open", "Abrir NEXUS", true, None::<&str>
    )?;

    let minimize = MenuItem::with_id(
        app, "nexus-minimize", "Minimizar", true, None::<&str>
    )?;

    let close = MenuItem::with_id(
        app, "nexus-close", "Encerrar NEXUS", true, None::<&str>
    )?;

    let menu = Menu::with_items(app, &[&open, &minimize, &close])?;

    let icon = app.default_window_icon()
        .ok_or("NEXUS window icon unavailable")?
        .clone();

    TrayIconBuilder::with_id("nexus-tray")
        .icon({ let _default_icon = icon; tauri::image::Image::new(include_bytes!("../icons/tray/32x32.rgba"), 32, 32) })
        .tooltip("NEXUS")
        .menu(&menu)
        .on_menu_event(|app, event| {
            let Some(window) = app.get_webview_window("main") else {
                return;
            };

            let result = match event.id.as_ref() {
                "nexus-open" => window.show()
                    .and_then(|_| window.unminimize())
                    .and_then(|_| window.set_focus()),
                "nexus-minimize" => window.minimize(),
                // Preserve CloseRequested and the coordinated managed stop.
                "nexus-close" => window.close(),
                _ => return,
            };

            if let Err(error) = result {
                eprintln!("NEXUS tray action failed: {error}");
            }
        })
        .build(app)?;

    Ok(())
}
