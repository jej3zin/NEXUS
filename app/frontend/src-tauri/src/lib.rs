use std::fs;
use std::path::PathBuf;

#[tauri::command]
fn get_api_token() -> Result<String, String> {
    let data_dir = match std::env::var_os("XDG_DATA_HOME") {
        Some(value) => PathBuf::from(value),
        None => {
            let home = std::env::var_os("HOME")
                .ok_or_else(|| "Não foi possível localizar a pasta pessoal.".to_string())?;
            PathBuf::from(home).join(".local").join("share")
        }
    };

    let token_path = data_dir.join("nexus").join("api-token");
    let token = fs::read_to_string(&token_path)
        .map_err(|_| "Token local não encontrado. Inicie o serviço do NEXUS e tente novamente.".to_string())?;
    let token = token.trim().to_string();

    if token.len() < 40 || !token.is_ascii() {
        return Err("O token local do NEXUS está inválido.".to_string());
    }

    Ok(token)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![get_api_token])
        .run(tauri::generate_context!())
        .expect("error while running the NEXUS desktop application");
}
