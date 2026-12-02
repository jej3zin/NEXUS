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
pub(crate) async fn backend_update_timeline() -> Result<serde_json::Value, String> {
 let mut response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/local-update/timeline?limit=200")
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Update journal unavailable")?;
 if !response.status().is_success() { return Err("Update journal unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Update journal interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 262144 { return Err("Update journal too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid update journal".into())
}

#[tauri::command]
pub(crate) async fn desktop_notification(title: String, message: String, category: String) -> Result<(), String> {
 if title.is_empty() || title.len() > 240 || message.len() > 1000 || title.contains('\0') || message.contains('\0') { return Err("Invalid notification".into()); }
 let duration = match category.as_str() {
  "info" => "4000", "success" | "evolution" => "3000", "warning" => "6000", "error" => "8000", "authorization" => "0",
  _ => return Err("Invalid notification category".into()),
 };
 #[cfg(target_os = "linux")]
 {
  tauri::async_runtime::spawn_blocking(move || {
   let mut child = std::process::Command::new("/usr/bin/notify-send")
    .args(["--app-name=NEXUS","--expire-time",duration,"--",title.as_str(),message.as_str()])
    .stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null())
    .spawn().map_err(|_| "Local notification service unavailable")?;
   let start = std::time::Instant::now();
   loop {
    if let Some(status) = child.try_wait().map_err(|_| "Notification delivery failed")? {
     return if status.success() { Ok(()) } else { Err("Notification delivery failed") };
    }
    if start.elapsed() >= std::time::Duration::from_secs(3) { let _ = child.kill(); let _ = child.wait(); return Err("Notification delivery timed out"); }
    std::thread::sleep(std::time::Duration::from_millis(30));
   }
  }).await.map_err(|_| "Notification worker unavailable")?.map_err(String::from)
 }
 #[cfg(not(target_os = "linux"))]
 { let _ = duration; Err("Native notification unavailable".into()) }
}

#[tauri::command]
pub(crate) async fn backend_home_timeline() -> Result<serde_json::Value, String> {
 let mut response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/home/timeline?limit=200")
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Timeline unavailable")?;
 if !response.status().is_success() { return Err("Timeline unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Timeline interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 262144 { return Err("Timeline too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid timeline".into())
}

#[tauri::command]
pub(crate) fn foundation_session(restart: bool) -> Result<bool, String> {
    #[cfg(target_os = "linux")]
    {
        use std::{env, os::unix::net::UnixDatagram, path::PathBuf};
        let Some(directory) = env::var_os("NEXUS_FOUNDATION_SESSION_DIR") else { return Ok(false); };
        let control = UnixDatagram::unbound().map_err(|_| "Supervisor indisponível.")?;
        control.set_write_timeout(Some(std::time::Duration::from_millis(500)))
            .map_err(|_| "Supervisor indisponível.")?;
        if control.connect(PathBuf::from(directory).join("control.sock")).is_err() {
            return Ok(false);
        }
        if restart {
            control.send(b"restart").map_err(|_| "Não foi possível solicitar reinício.")?;
        }
        Ok(true)
    }
    #[cfg(not(target_os = "linux"))]
    { let _ = restart; Ok(false) }
}
