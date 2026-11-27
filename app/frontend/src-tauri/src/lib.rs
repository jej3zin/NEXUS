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
        .run(tauri::generate_context!())
        .expect("error while running the NEXUS desktop application");
}
