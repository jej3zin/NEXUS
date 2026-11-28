#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
#[tauri::command]
async fn backend_health() -> Result<serde_json::Value, String> {
 let client = reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(3)).build().map_err(|_| "Client unavailable")?;
 let response = client.get("http://127.0.0.1:8765/health").send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Backend unhealthy".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
fn main() {
 tauri::Builder::default().invoke_handler(tauri::generate_handler![backend_health]).run(tauri::generate_context!()).expect("NEXUS desktop failed");
}
