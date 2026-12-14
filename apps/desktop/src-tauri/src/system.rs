use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_health() -> Result<serde_json::Value, String> {
 let client = reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(3)).build().map_err(|_| "Client unavailable")?;
 let token = local_token()?;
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
 "technologies" if !enabled && query.is_empty()=>client.get(format!("{base}/technologies")),
 "technology_history" if !enabled && query.len()<=512=>{
  let body:serde_json::Value=serde_json::from_str(&query)
   .map_err(|_|"Invalid history request")?;
  let id=body["technology"].as_str()
   .ok_or("Missing technology")?;
  if id.is_empty() || id.len()>48 ||
   !id.bytes().all(|b| b.is_ascii_lowercase() ||
    b.is_ascii_digit() || b==b'-'){
   return Err("Invalid technology".into());
  }
  let req=client.get(format!("{base}/technologies/{id}/history"));
  match body.get("before"){
   None | Some(serde_json::Value::Null)=>req,
   Some(value)=>{
    let cursor=value.as_u64()
     .filter(|v| *v>0 && *v<=i64::MAX as u64)
     .ok_or("Invalid history cursor")?;
    req.query(&[("before",cursor)])
   }
  }
 },
 "technology_review" if enabled && query.len()<=4096=>{
  let body:serde_json::Value=serde_json::from_str(&query)
   .map_err(|_|"Invalid review request")?;
  if body["confirmed"].as_bool()!=Some(true){
   return Err("Review confirmation required".into());
  }
  client.post(format!("{base}/technologies/review")).json(&body)
 },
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
pub(crate) async fn backend_maintenance_report(session: Option<String>) -> Result<serde_json::Value, String> {
 let mut request = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/resources/maintenance-report");
 if let Some(value) = session {
  if value.len() > 64 { return Err("Invalid session".into()); }
  request = request.query(&[("session", value)]);
 }
 let response = request.timeout(std::time::Duration::from_secs(15))
  .bearer_auth(local_token()?).send().await.map_err(|_| "Maintenance report unavailable")?;
 if !response.status().is_success() { return Err(format!("Maintenance report failed (HTTP {})", response.status().as_u16())); }
 response.json().await.map_err(|_| "Invalid maintenance report".into())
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
pub(crate) async fn backend_database_backups(filename: Option<String>, retention: Option<serde_json::Value>) -> Result<serde_json::Value, String> {
 let base = "http://127.0.0.1:8765/api/v1/resources/database-backups";
 if let Some(body) = retention {
  let base = "http://127.0.0.1:8765/api/v1/resources/backup-retention";
  let action = if body.get("filename").is_some() {
   if body["confirmed"].as_bool() != Some(true) { return Err("Confirmation required".into()); }
   "remove"
  } else { "preview" };
  if filename.is_some() || body.to_string().len() > 512 { return Err("Invalid retention request".into()); }
  let response = intelligence_client()?.post(format!("{base}/{action}")).json(&body)
   .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Retention unavailable")?;
  if !response.status().is_success() { return Err(format!("Retention failed (HTTP {})", response.status().as_u16())); }
  return response.json().await.map_err(|_| "Invalid retention response".into());
 }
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
pub(crate) async fn backend_update_status() -> Result<serde_json::Value, String> {
 let mut response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/local-update/status")
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Update status unavailable")?;
 if !response.status().is_success() { return Err("Update status unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Update status interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 16384 { return Err("Update status too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid update status".into())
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
pub(crate) async fn backend_compute(action: String, peer: Option<String>, id: Option<String>,
    confirmed: Option<bool>) -> Result<serde_json::Value, String> {
    let client = intelligence_client()?;
    let base = "http://127.0.0.1:8765/api/v1/compute";
    let req = match action.as_str() {
        "peers" => client.get(format!("{base}/peers")),
        "run" if confirmed == Some(true) => client.post(format!("{base}/jobs"))
            .json(&serde_json::json!({"peer":peer, "id":id, "confirmed":true})),
        "cancel" => {
            let key = id.ok_or("Missing job identifier")?;
            if key.len() != 36 || !key.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-') {
                return Err("Invalid job identifier".into());
            }
            client.post(format!("{base}/jobs/{key}/cancel"))
        },
        _ => return Err("Invalid compute action".into()),
    };
    let response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(16))
        .send().await.map_err(|_| "Compute service unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Compute request failed (HTTP {})", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Invalid compute response".into())
}



#[tauri::command]
pub(crate) async fn backend_operational_alerts() -> Result<serde_json::Value, String> {
 let mut response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/resources/operational-alerts")
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5))
  .send().await.map_err(|_| "Operational alerts unavailable")?;
 if !response.status().is_success() { return Err("Operational alerts unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Operational alerts interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 16384 { return Err("Operational alerts too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid operational alerts".into())
}


#[tauri::command]
pub(crate) fn client_platform() -> serde_json::Value {
 serde_json::json!({
  "version": 1,
  "platform": std::env::consts::OS,
  "architecture": std::env::consts::ARCH,
  "linuxVoiceAdapter": cfg!(target_os = "linux")
 })
}
