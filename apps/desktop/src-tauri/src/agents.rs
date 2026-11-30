use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_agents(action: String, agent: String, goal: String, task: String) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/agents/tasks";
 let req = match action.as_str() {
  "list" => client.get(base),
  "submit" => client.post(base).json(&serde_json::json!({"agent":agent,"goal":goal})),
  "plan" if task.len()==36 && task.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') => client.post(format!("{base}/{task}/plan")).timeout(std::time::Duration::from_secs(125)).json(&serde_json::json!({"model":goal})),
  "run" | "cancel" if task.len()==36 && task.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') => client.post(format!("{base}/{task}/{action}")),
  _ => return Err("Invalid agent action".into())
 };
 let response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Agent operation failed".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_learning(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/learning/proposals";
 let req = match action.as_str() {
  "list" => client.get(base),
  "propose" => client.post(base).json(&payload),
  "review" if item.len()==36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') => client.post(format!("{base}/{item}/review")).json(&payload),
  _ => return Err("Invalid learning action".into())
 };
 let response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Learning operation failed".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_skills(action: String, slug: String, version: u32, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/skills";
 let valid = !slug.is_empty() && slug.len() <= 40 && slug.as_bytes()[0].is_ascii_lowercase() && slug.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') && (1..=100).contains(&version);
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
   "list" => client.get(base),
   "audit" => client.get(format!("{base}/audit")),
   "propose" => client.post(base).json(&payload),
   "suggest" => client.post(format!("{base}/suggest")).json(&payload),
   "compare" if valid => client.post(format!("{base}/{slug}/{version}/compare")).json(&payload),
   "evaluate" if valid => client.post(format!("{base}/{slug}/{version}/evaluate")),
   "review" | "activate" | "deactivate" if valid && confirmed => client.post(format!("{base}/{slug}/{version}/{action}")).json(&payload),
   "run" if valid => client.post(format!("{base}/{slug}/{version}/run")).json(&payload),
   _ => return Err("Invalid skill action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(50)).send().await.map_err(|_| "Skills unavailable")?;
 if !response.status().is_success() { return Err("Skill operation denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Skill response interrupted")? {
   if bytes.len().saturating_add(chunk.len()) > 1048576 { return Err("Skill response too large".into()); }
   bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid skill response".into())
}

#[tauri::command]
pub(crate) async fn backend_projects(action: String, project: String, key: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/projects";
 let valid_project = project.len() == 36 && project.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let valid_key = !key.is_empty() && key.len() <= 40 && key.as_bytes()[0].is_ascii_lowercase() && key.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-');
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
   "list" => client.get(base),
   "create" => client.post(base).json(&payload),
   "preview" if confirmed => client.post(format!("{base}/preview")).json(&payload),
   "autonomy-preview" => client.post(format!("{base}/autonomy-preview")).json(&payload),
   "autonomy-review" => client.get(format!("{base}/autonomy-review")),
   "autonomy-save" if confirmed => client.post(format!("{base}/autonomy-review")).json(&payload),
   "batch" if valid_project && confirmed => client.post(format!("{base}/{project}/batch")).json(&payload),
   "get" if valid_project => client.get(format!("{base}/{project}")),
   "audit" if valid_project => client.get(format!("{base}/{project}/audit")),
   "approve" | "pause" | "resume" | "cancel" if valid_project && confirmed => client.post(format!("{base}/{project}/control/{action}")).json(&payload),
   "run" | "accept" | "retry" if valid_project && valid_key && confirmed => client.post(format!("{base}/{project}/tasks/{key}/{action}")).json(&payload),
   _ => return Err("Invalid project action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(100)).send().await.map_err(|_| "Projects unavailable")?;
 if !response.status().is_success() { return Err("Project operation denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Project response interrupted")? {
   if bytes.len().saturating_add(chunk.len()) > 1048576 { return Err("Project response too large".into()); }
   bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid project response".into())
}

#[tauri::command]
pub(crate) async fn backend_agent_controls(kind: String, name: String, enabled: Option<bool>) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let url = "http://127.0.0.1:8765/api/v1/agents/availability";
 let req = match enabled {
  None => client.get(url),
  Some(value) if (kind == "area" || kind == "agent") && name.len() <= 64 => client.put(url).json(&serde_json::json!({"kind":kind,"name":name,"enabled":value})),
  _ => return Err("Invalid availability preference".into())
 };
 let response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Availability operation failed".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_developer(action: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/developer";
 let key = payload.get("key").and_then(|v| v.as_str()).unwrap_or("");
 let valid_key = key.len()==36 && key.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-');
 let req = match action.as_str() {
  "list" => client.get(format!("{base}/records")),
  "create" => client.post(format!("{base}/records")).json(&payload),
  "export" => client.get(format!("{base}/export")),
  "runs" => client.get(format!("{base}/runs")),
  "run-detail" if valid_key => client.get(format!("{base}/runs/{key}")),
  "history" if valid_key => client.get(format!("{base}/records/{key}/history")),
  "change" if valid_key => client.post(format!("{base}/records/{key}/change")).json(&payload),
  "execute" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post(format!("{base}/execute")).json(&payload),
  "native-review" => client.post(format!("{base}/native-review")).json(&payload),
  "conflict-inspect" => client.post(format!("{base}/conflict-inspect")).json(&payload),
  "conflict-resolve" => client.post(format!("{base}/conflict-resolve")).json(&payload),
  _ => return Err("Invalid developer action".into())
 };
 let timeout = if matches!(action.as_str(), "native-review" | "conflict-inspect" | "conflict-resolve" | "execute") { 190 } else { 70 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(timeout)).send().await.map_err(|_| "Developer unavailable")?;
 if !response.status().is_success() { return Err("Developer operation denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 8388608 { return Err("Response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid response".into())
}
