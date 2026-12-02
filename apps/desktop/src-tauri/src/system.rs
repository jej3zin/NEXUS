use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_health() -> Result<serde_json::Value, String> {
 let client = reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(3)).build().map_err(|_| "Client unavailable")?;
 let root = std::env::var_os("XDG_DATA_HOME").filter(|v| !v.is_empty()).map(std::path::PathBuf::from)
     .or_else(|| std::env::var_os("HOME").map(|v| std::path::PathBuf::from(v).join(".local/share"))).ok_or("Data directory unavailable")?;
 let token = std::fs::read_to_string(root.join("nexus/foundation/api-token")).map_err(|_| "Backend token unavailable")?;
 let token = token.trim();
 if token.len() != 64 || !token.bytes().all(|b| b.is_ascii_hexdigit()) { return Err("Invalid token".into()); }
 let response = client.get("http://127.0.0.1:8765/health").bearer_auth(token).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Backend unhealthy".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_resources() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/resources/status").timeout(std::time::Duration::from_secs(5)).bearer_auth(local_token()?).send().await.map_err(|_| "Resources unavailable")?;
 if !response.status().is_success() { return Err("Resources unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_integrations(action: String, enabled: bool, query: String) -> Result<serde_json::Value,String> {
 let client=intelligence_client()?;
 let base="http://127.0.0.1:8765/api/v1/integrations";
 let req=match action.as_str(){
 "list"=>client.get(base),
 "toggle"=>client.post(format!("{base}/memory-search/toggle")).json(&serde_json::json!({"enabled":enabled})),
 "github"=>client.post(format!("{base}/github-public/read")).json(&serde_json::json!({"confirmed":enabled})),
 "invoke"=>client.post(format!("{base}/memory-search/invoke")).json(&serde_json::json!({"query":query})),
 _=>return Err("Invalid integration action".into())
 };
 let response=req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(15)).send().await.map_err(|_|"Integration unavailable")?;
 if !response.status().is_success(){return Err("Integration denied".into());}
 response.json().await.map_err(|_|"Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_linux_diagnostics() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?
  .get("http://127.0.0.1:8765/api/v1/resources/linux-diagnostics")
  .timeout(std::time::Duration::from_secs(5))
  .bearer_auth(local_token()?)
  .send().await.map_err(|_| "Linux diagnostics unavailable")?;
 if !response.status().is_success() { return Err("Linux diagnostics unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_database_check() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/resources/database-check")
  .timeout(std::time::Duration::from_secs(4)).bearer_auth(local_token()?).send().await.map_err(|_| "Database check unavailable")?;
 if !response.status().is_success() { return Err("Database check unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_database_backup(confirmed: bool) -> Result<serde_json::Value, String> {
 if !confirmed { return Err("Backup requires confirmation".into()); }
 let response = intelligence_client()?.post("http://127.0.0.1:8765/api/v1/resources/database-backup")
  .timeout(std::time::Duration::from_secs(35)).bearer_auth(local_token()?)
  .json(&serde_json::json!({"confirmed": true})).send().await.map_err(|_| "Backup unavailable")?;
 if !response.status().is_success() {
  return Err(format!("Backup unavailable (HTTP {})", response.status().as_u16()));
 }
 response.json().await.map_err(|_| "Invalid backup response".into())
}

#[tauri::command]
pub(crate) async fn backend_database_backups(filename: Option<String>) -> Result<serde_json::Value, String> {
 let base = "http://127.0.0.1:8765/api/v1/resources/database-backups";
 let url = match filename {
  None => base.to_owned(),
  Some(name) if name.len() == 59 && name.bytes().all(|byte| byte.is_ascii_alphanumeric() || b"-.".contains(&byte)) =>
   format!("{base}/{name}/check"),
  Some(_) => return Err("Invalid backup filename".into()),
 };
 let response = intelligence_client()?.get(url)
  .timeout(std::time::Duration::from_secs(4)).bearer_auth(local_token()?)
  .send().await.map_err(|_| "Backup inspection unavailable")?;
 if !response.status().is_success() { return Err("Backup inspection unavailable".into()); }
 response.json().await.map_err(|_| "Invalid backup inspection response".into())
}

#[tauri::command]
pub(crate) async fn backend_database_recovery(filename: String, confirmed: bool) -> Result<serde_json::Value, String> {
 if !confirmed || filename.len() != 59 ||
  !filename.bytes().all(|byte| byte.is_ascii_alphanumeric() || b"-.".contains(&byte)) {
  return Err("Invalid recovery request".into());
 }
 let url = format!("http://127.0.0.1:8765/api/v1/resources/database-backups/{filename}/recover");
 let response = intelligence_client()?.post(url)
  .timeout(std::time::Duration::from_secs(35)).bearer_auth(local_token()?)
  .json(&serde_json::json!({"confirmed": true})).send().await.map_err(|_| "Recovery unavailable")?;
 if !response.status().is_success() {
  return Err(format!("Recovery unavailable (HTTP {})", response.status().as_u16()));
 }
 response.json().await.map_err(|_| "Invalid recovery response".into())
}

#[tauri::command]
pub(crate) fn client_platform() -> serde_json::Value {
 serde_json::json!({
  "version": 1,
  "platform": std::env::consts::OS,
  "architecture": std::env::consts::ARCH,
  "linuxVoiceAdapter": cfg!(target_os = "linux"),
 })
}
