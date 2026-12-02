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
pub(crate) async fn backend_integrations(action: String, enabled: bool, query: String, expected_authenticated: Option<bool>) -> Result<serde_json::Value,String> {
 let client=intelligence_client()?;
 let base="http://127.0.0.1:8765/api/v1/integrations";
 let req=match action.as_str(){
 "list"=>client.get(base),
 "toggle"=>client.post(format!("{base}/memory-search/toggle")).json(&serde_json::json!({"enabled":enabled})),
 "github-preview"=>client.get(format!("{base}/github-public/preview")),
 "github"=>client.post(format!("{base}/github-public/read")).json(&serde_json::json!({
    "confirmed":enabled,"expected_authenticated":expected_authenticated
 })),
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
pub(crate) async fn backend_update_timeline(since: Option<String>) -> Result<serde_json::Value, String> {
 let mut request = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/local-update/timeline?limit=200");
 if let Some(since) = since { request = request.query(&[("since", since)]); }
 let mut response = request.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Update journal unavailable")?;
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
pub(crate) async fn backend_home_timeline(since: Option<String>) -> Result<serde_json::Value, String> {
 let mut request = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/home/timeline?limit=200");
 if let Some(since) = since { request = request.query(&[("since", since)]); }
 let mut response = request.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Timeline unavailable")?;
 if !response.status().is_success() { return Err("Timeline unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Timeline interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 262144 { return Err("Timeline too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid timeline".into())
}

#[tauri::command]
pub(crate) async fn backend_backups(create: bool, schedule: Option<String>) -> Result<serde_json::Value, String> {
    let client = intelligence_client()?;
    let url = "http://127.0.0.1:8765/api/v1/backups";
    let request = match schedule.as_deref() {
        Some(mode @ ("manual" | "daily" | "weekly")) if !create => client
            .put(format!("{url}/schedule"))
            .json(&serde_json::json!({"confirmed": true, "mode": mode})),
        Some(_) => return Err("Programação de cópias inválida.".into()),
        None if create => client.post(url).json(&serde_json::json!({"confirmed": true})),
        None => client.get(url),
    };
    let response = request
        .timeout(std::time::Duration::from_secs(40))
        .bearer_auth(local_token()?)
        .send()
        .await
        .map_err(|_| "Serviço de cópia local indisponível.")?;
    match response.status().as_u16() {
        200 | 201 => response.json().await.map_err(|_| "Resposta inválida.".into()),
        403 => Err("Operação bloqueada pelo Guardian.".into()),
        409 => Err("Já há uma cópia em andamento ou o limite de dez cópias foi atingido.".into()),
        _ => Err("Não foi possível acessar as cópias locais.".into()),
    }
}

#[tauri::command]
pub(crate) async fn backend_resource_reservation(reserve_mib: u32) -> Result<serde_json::Value, String> {
    if !(512..=32768).contains(&reserve_mib) {
        return Err("Reserva de memória inválida.".into());
    }
    let response = intelligence_client()?
        .put("http://127.0.0.1:8765/api/v1/resources/reservation")
        .timeout(std::time::Duration::from_secs(5))
        .bearer_auth(local_token()?)
        .json(&serde_json::json!({"confirmed":true, "reserve_mib":reserve_mib}))
        .send()
        .await
        .map_err(|_| "Reserva de memória indisponível.")?;
    if !response.status().is_success() {
        return Err("Reserva não aplicada. Confira o limite do sistema e a política do Guardian.".into());
    }
    response.json().await.map_err(|_| "Resposta inválida.".into())
}

#[tauri::command]
pub(crate) async fn backend_update_status(probe: Option<bool>) -> Result<serde_json::Value, String> {
    let (path, timeout_secs) = if probe == Some(true) {
        ("isolation-probe", 8)
    } else {
        ("status", 5)
    };
    let response = intelligence_client()?
        .get(format!("http://127.0.0.1:8765/api/v1/local-update/{path}"))
        .timeout(std::time::Duration::from_secs(timeout_secs))
        .bearer_auth(local_token()?)
        .send()
        .await
        .map_err(|_| "Update monitor unavailable")?;
    if !response.status().is_success() {
        return Err("Update monitor unavailable".into());
    }
    response.json().await.map_err(|_| "Invalid update monitor response".into())
}

#[tauri::command]
pub(crate) async fn backend_evolution_review() -> Result<serde_json::Value, String> {
    let mut response = intelligence_client()?
        .get("http://127.0.0.1:8765/api/v1/evolution/review")
        .timeout(std::time::Duration::from_secs(5))
        .bearer_auth(local_token()?)
        .send()
        .await
        .map_err(|_| "Revisão local indisponível.")?;
    if !response.status().is_success() {
        return Err("Revisão local indisponível ou bloqueada pelo Guardian.".into());
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Evidência incompleta.")? {
        if bytes.len().saturating_add(chunk.len()) > 128 * 1024 {
            return Err("Evidência excede o limite local.".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "Evidência inválida.".into())
}
