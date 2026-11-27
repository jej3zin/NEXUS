use tauri::{Manager, menu::{Menu, MenuItem}, tray::TrayIconBuilder};
use std::fs;
use std::path::PathBuf;

#[tauri::command]
fn get_api_token() -> Result<String, String> {
    let home = std::env::var_os("HOME")
        .ok_or_else(|| "Não foi possível localizar a pasta pessoal.".to_string())?;
    let token_path = PathBuf::from(home)
        .join(".local")
        .join("share")
        .join("nexus")
        .join("api-token");
    let token = fs::read_to_string(&token_path)
        .map_err(|_| "Token local não encontrado. Inicie o serviço do NEXUS e tente novamente.".to_string())?;
    let token = token.trim().to_string();

    if token.len() < 40 || !token.is_ascii() {
        return Err("O token local do NEXUS está inválido.".to_string());
    }

    Ok(token)
}

#[tauri::command]
fn toggle_fullscreen(window: tauri::Window) -> Result<bool, String> {
    let next = !window.is_fullscreen().map_err(|error| error.to_string())?;
    window.set_fullscreen(next).map_err(|error| error.to_string())?;
    Ok(next)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![get_api_token, toggle_fullscreen])
        .setup(|app| {
            let open = MenuItem::with_id(app, "open", "Abrir NEXUS", true, None::<&str>)?;
            let hide = MenuItem::with_id(app, "hide", "Minimizar", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Sair", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &hide, &quit])?;
            let mut tray = TrayIconBuilder::with_id("nexus-tray")
                .tooltip("NEXUS")
                .menu(&menu)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.unminimize();
                            let _ = window.set_focus();
                        }
                    }
                    "hide" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.hide();
                        }
                    }
                    "quit" => app.exit(0),
                    _ => {}
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() == "main" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    if window.hide().is_ok() {
                        api.prevent_close();
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running the NEXUS desktop application");
}
