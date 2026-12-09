use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_research(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/research/evidence";
 let valid_id = item.len() == 36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let req = match action.as_str() {
  "list" => client.get(base),
  "capture" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post(base).json(&payload),
  "get" if valid_id => client.get(format!("{base}/{item}")),
  "analysis" if valid_id => client.get(format!("{base}/{item}/analysis")),
  "sources" => client.get("http://127.0.0.1:8765/api/v1/research/sources"),
  "compare" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post("http://127.0.0.1:8765/api/v1/research/compare").json(&payload),
  "discover" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post("http://127.0.0.1:8765/api/v1/research/discover").json(&payload),
  "releases" => client.get("http://127.0.0.1:8765/api/v1/research/releases"),
  "release" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post("http://127.0.0.1:8765/api/v1/research/releases").json(&payload),
  "documents" => client.get("http://127.0.0.1:8765/api/v1/research/documents"),
  "document" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post("http://127.0.0.1:8765/api/v1/research/documents").json(&payload),
  "plan" => client.post("http://127.0.0.1:8765/api/v1/research/plans").json(&payload),
  "run-plan" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post("http://127.0.0.1:8765/api/v1/research/plans/run").json(&payload),
  "delete" if valid_id => client.delete(format!("{base}/{item}")),
  "propose" if valid_id => client.post(format!("{base}/{item}/propose")).json(&payload),
  _ => return Err("Invalid research action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(125)).send().await.map_err(|_| "Research unavailable")?;
 if !response.status().is_success() { return Err("Research denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Research response interrupted")? {
   if bytes.len().saturating_add(chunk.len()) > 262144 { return Err("Research response too large".into()); }
   bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid research response".into())
}

#[tauri::command]
pub(crate) async fn backend_cognition(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let base = "http://127.0.0.1:8765/api/v1/cognition";
 let client = intelligence_client()?;
 let valid_id = item.len() == 36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let valid_cohort = !item.is_empty() && item.len() <= 40 && item.as_bytes()[0].is_ascii_lowercase() && item.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-');
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
  "evidence" | "simulate" | "estimate" | "abstract" | "backtest" | "ideation" => client.post(format!("{base}/{action}")).json(&payload),
  "propose" if confirmed => client.post(format!("{base}/propose")).json(&payload),
  "records" => client.get(format!("{base}/records")),
  "cases" | "forecasts" if confirmed => client.post(format!("{base}/{action}")).json(&payload),
  "case" if valid_id => client.get(format!("{base}/cases/{item}")),
  "delete" if valid_id && confirmed => client.post(format!("{base}/cases/{item}/delete")).json(&payload),
  "resolve" if valid_id && confirmed => client.post(format!("{base}/forecasts/{item}/resolve")).json(&payload),
  "scores" if valid_cohort => client.get(format!("{base}/scores/{item}")),
  _ => return Err("Invalid cognition action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(65)).send().await.map_err(|_| "Cognition unavailable")?;
 if !response.status().is_success() { return Err("Cognition denied or invalid input".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Cognition response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 2097152 { return Err("Cognition response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid cognition response".into())
}

#[tauri::command]
pub(crate) async fn backend_metacognition(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/metacognition/sessions";
 let valid_id = item.len() == 36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let root = "http://127.0.0.1:8765/api/v1/metacognition";
 let req = match action.as_str() {
  "compare" => client.post(format!("{root}/compare")).json(&payload),
  "critique" if payload.get("confirmed").and_then(|v|v.as_bool()) == Some(true) => client.post(format!("{root}/critique")).json(&payload),
  "agent" | "project" if valid_id => client.get(format!("{root}/targets/{action}/{item}")),
  "correction-status" if valid_id => client.get(format!("{root}/corrections/{item}")),
  "start" => client.post(base).json(&payload),
  "get" if valid_id => client.get(format!("{base}/{item}")),
  "revise" if valid_id => client.post(format!("{base}/{item}/revise")).json(&payload),
  "discard" if valid_id => client.delete(format!("{base}/{item}")),
  "correction" if valid_id && payload.get("confirmed").and_then(|v|v.as_bool()) == Some(true) => client.post(format!("{base}/{item}/correction")).json(&payload),
  _ => return Err("Invalid metacognition action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(50)).send().await.map_err(|_| "Review unavailable")?;
 if !response.status().is_success() { return Err("Review denied, expired or invalid".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Review response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 131072 { return Err("Review response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid review response".into())
}
