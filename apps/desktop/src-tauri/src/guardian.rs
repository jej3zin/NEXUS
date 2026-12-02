use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_guardian(action: String, decision: Option<String>, audit_action: Option<String>, before_id: Option<u64>) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/guardian";
 let req = match action.as_str() {
  "status" | "policy" => client.get(format!("{base}/{action}")),
  "audit" => {
   let mut request = client.get(format!("{base}/audit"));
   if let Some(value) = decision { request = request.query(&[("decision", value)]); }
   if let Some(value) = audit_action { request = request.query(&[("action", value)]); }
   if let Some(value) = before_id { request = request.query(&[("before_id", value)]); }
   request
  },
  "stop" | "resume" => client.post(format!("{base}/{action}")),
  _ => return Err("Invalid guardian action".into())
 };
 let response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5))
  .send().await.map_err(|_| "Backend unavailable")?;
 if action == "stop" && response.status() == reqwest::StatusCode::SERVICE_UNAVAILABLE {
  let body: serde_json::Value = response.json().await.map_err(|_| "Guardian unavailable")?;
  if body["detail"]["code"].as_str() == Some("stop_persistence_unconfirmed")
   && body["detail"]["stopped"].as_bool() == Some(true) {
   return Ok(serde_json::json!({"stopped": true, "persistenceUnconfirmed": true}));
  }
  return Err("Guardian unavailable".into());
 }
 if !response.status().is_success() { return Err("Guardian unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

pub(crate) async fn authorize_local_input(action: &str) -> Result<serde_json::Value, String> {
 if !matches!(action, "voice.capture" | "voice.speak" | "screen.capture" | "folder.select" | "camera.preview" | "sensor.environment.read") { return Err("Invalid input action".into()); }
 let response = intelligence_client()?.post("http://127.0.0.1:8765/api/v1/guardian/local-input")
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(4)).json(&serde_json::json!({"action":action}))
  .send().await.map_err(|_| "Guardian unavailable")?;
 if !response.status().is_success() { return Err("Guardian denied local input".into()); }
 let value: serde_json::Value = response.json().await.map_err(|_| "Invalid Guardian response")?;
 if value.get("allowed").and_then(serde_json::Value::as_bool) != Some(true) { return Err("Guardian denied local input".into()); }
 if value.get("epoch").and_then(serde_json::Value::as_u64).is_none() || value.get("instance").and_then(serde_json::Value::as_str).is_none() {return Err("Invalid Guardian generation".into());}
 Ok(value)
}

pub(crate) async fn local_input_still_authorized(action:&str, prior:&serde_json::Value)->bool {
 let result:Result<serde_json::Value,String>=async {
  let response=intelligence_client()?.get("http://127.0.0.1:8765/api/v1/guardian/local-input/state").query(&[("action",action)])
   .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(2)).send().await.map_err(|_|"Guardian unavailable")?;
  if !response.status().is_success(){return Err("Guardian unavailable".into());}
  response.json().await.map_err(|_|"Invalid Guardian response".into())
 }.await;
 result.is_ok_and(|current|current.get("allowed").and_then(serde_json::Value::as_bool)==Some(true)&&current.get("epoch")==prior.get("epoch")&&current.get("instance")==prior.get("instance"))
}

pub(crate) async fn check_local_input(action:&str)->Result<(),String>{authorize_local_input(action).await.map(|_|())}

#[tauri::command]
pub(crate) async fn guardian_check_local_input(action: String) -> Result<serde_json::Value, String> {
 authorize_local_input(&action).await
}

#[tauri::command]
pub(crate) async fn guardian_verify_local_input(action: String, prior: serde_json::Value) -> Result<bool, String> {
 if !matches!(action.as_str(), "voice.capture" | "voice.speak" | "screen.capture" | "folder.select" | "camera.preview" | "sensor.environment.read") {
  return Err("Invalid input action".into());
 }
 if prior.get("epoch").and_then(serde_json::Value::as_u64).is_none() ||
    !prior.get("instance").and_then(serde_json::Value::as_str).is_some_and(|s|s.len()==32&&s.bytes().all(|b|b.is_ascii_hexdigit())) {
  return Err("Invalid Guardian observation".into());
 }
 Ok(local_input_still_authorized(&action,&prior).await)
}
