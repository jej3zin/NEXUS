use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_guardian(action: String, decision: Option<String>, audit_action: Option<String>, before_id: Option<u64>) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/guardian";
 let req = match action.as_str() {
  "status" => client.get(format!("{base}/status")),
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
 let response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Guardian unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
