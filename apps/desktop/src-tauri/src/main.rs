#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
#[tauri::command]
async fn backend_health() -> Result<serde_json::Value, String> {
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
fn local_token() -> Result<String, String> {
 let root = std::env::var_os("XDG_DATA_HOME").filter(|v| !v.is_empty()).map(std::path::PathBuf::from)
     .or_else(|| std::env::var_os("HOME").map(|v| std::path::PathBuf::from(v).join(".local/share"))).ok_or("Data directory unavailable")?;
 let token = std::fs::read_to_string(root.join("nexus/foundation/api-token")).map_err(|_| "Backend token unavailable")?;
 let token = token.trim();
 if token.len() != 64 || !token.bytes().all(|b| b.is_ascii_hexdigit()) { return Err("Invalid token".into()); }
 Ok(token.to_owned())
}
fn intelligence_client() -> Result<reqwest::Client, String> {
 reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(190)).build().map_err(|_| "Client unavailable".into())
}
#[tauri::command]
async fn backend_models() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/models").bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Models unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
#[tauri::command]
async fn backend_chat(
 model: String,
 message: String,
 history: Option<Vec<serde_json::Value>>,
 memory_query: Option<String>,
 on_chunk: tauri::ipc::Channel<serde_json::Value>,
) -> Result<(), String> {
 if model.is_empty() || model.len() > 800 || message.is_empty() || message.len() > 64000 { return Err("Invalid input".into()); }
 let mut response = intelligence_client()?.post("http://127.0.0.1:8765/api/v1/chat").bearer_auth(local_token()?).json(&serde_json::json!({"model": model, "message": message, "history": history.unwrap_or_default(), "memory_query": memory_query})).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Generation unavailable".into()); }
 let mut buffer = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Stream interrupted")? {
   buffer.extend_from_slice(&chunk);
   if buffer.len() > 1048576 { return Err("Response too large".into()); }
   while let Some(end) = buffer.iter().position(|b| *b == b'\n') {
     let line: Vec<u8> = buffer.drain(..=end).collect();
     let item: serde_json::Value = serde_json::from_slice(&line).map_err(|_| "Invalid stream")?;
     let done = item.get("done").and_then(|v| v.as_bool()) == Some(true);
     on_chunk.send(item).map_err(|_| "Client disconnected")?;
     if done { return Ok(()); }
   }
 }
 Err("Incomplete stream".into())
}
#[tauri::command]
async fn backend_memory(action: String, query: String, model: String) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/memories";
 let req = match action.as_str() {
  "list" => client.get(format!("{base}/export")),
  "search" => client.get(format!("{base}/search")).query(&[("q",query.as_str()),("terms","true")]),
  "semantic" => client.get(format!("{base}/semantic")).query(&[("q",query.as_str()),("model",model.as_str())]),
  "add" => client.post(base).json(&serde_json::json!({"content":query})),
  "vault" => client.post(format!("{base}/vault/export")),
  "delete" if query.len()==36 && query.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') => client.delete(format!("{base}/{query}")),
  _ => return Err("Invalid memory action".into())
 };
 let response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Memory operation failed".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
#[tauri::command]
async fn backend_guardian(action: String) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/guardian";
 let req = match action.as_str() {
  "status" | "audit" => client.get(format!("{base}/{action}")),
  "stop" | "resume" => client.post(format!("{base}/{action}")),
  _ => return Err("Invalid guardian action".into())
 };
 let response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Guardian unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
#[tauri::command]
async fn backend_agents(action: String, agent: String, goal: String, task: String) -> Result<serde_json::Value, String> {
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
async fn backend_learning(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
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
async fn backend_resources() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/resources/status").timeout(std::time::Duration::from_secs(5)).bearer_auth(local_token()?).send().await.map_err(|_| "Resources unavailable")?;
 if !response.status().is_success() { return Err("Resources unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
#[tauri::command]
async fn backend_linux_diagnostics() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?
  .get("http://127.0.0.1:8765/api/v1/resources/linux-diagnostics")
  .timeout(std::time::Duration::from_secs(5))
  .bearer_auth(local_token()?)
  .send().await.map_err(|_| "Linux diagnostics unavailable")?;
 if !response.status().is_success() { return Err("Linux diagnostics unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}
#[tauri::command]
async fn backend_integrations(action: String, enabled: bool, query: String) -> Result<serde_json::Value,String> {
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
async fn backend_research(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/research/evidence";
 let valid_id = item.len() == 36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let req = match action.as_str() {
  "list" => client.get(base),
  "capture" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post(base).json(&payload),
  "get" if valid_id => client.get(format!("{base}/{item}")),
  "analysis" if valid_id => client.get(format!("{base}/{item}/analysis")),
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
async fn backend_skills(action: String, slug: String, version: u32, payload: serde_json::Value) -> Result<serde_json::Value, String> {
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
async fn backend_projects(action: String, project: String, key: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/projects";
 let valid_project = project.len() == 36 && project.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let valid_key = !key.is_empty() && key.len() <= 40 && key.as_bytes()[0].is_ascii_lowercase() && key.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-');
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
   "list" => client.get(base),
   "create" => client.post(base).json(&payload),
   "preview" if confirmed => client.post(format!("{base}/preview")).json(&payload),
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
async fn backend_cognition(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let base = "http://127.0.0.1:8765/api/v1/cognition";
 let client = intelligence_client()?;
 let valid_id = item.len() == 36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let valid_cohort = !item.is_empty() && item.len() <= 40 && item.as_bytes()[0].is_ascii_lowercase() && item.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-');
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
  "evidence" | "simulate" | "estimate" | "abstract" => client.post(format!("{base}/{action}")).json(&payload),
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
async fn backend_metacognition(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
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
#[tauri::command]
async fn backend_advanced_memory(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/advanced-memory";
 let valid = item.len() == 36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let confirmed = payload.get("confirmed").and_then(|v|v.as_bool()) == Some(true);
 let req = match action.as_str() {
  "search" => {
   let query = payload.get("query").and_then(|v|v.as_str()).ok_or("Invalid query")?;
   let archived = if payload.get("include_archived").and_then(|v|v.as_bool()) == Some(true) {"true"} else {"false"};
   client.get(format!("{base}/search")).query(&[("q",query),("include_archived",archived),("limit","20")])
  },
  "get" if valid => client.get(format!("{base}/records/{item}")),
  "graph" if valid => client.get(format!("{base}/graph/{item}")),
  "review" | "duplicates" => client.get(format!("{base}/{action}")),
  "classify" if valid && confirmed => client.post(format!("{base}/records/{item}/classify")).json(&payload),
  "link" if confirmed => client.post(format!("{base}/links")).json(&payload),
  "history" | "exports" if valid => client.get(format!("{base}/records/{item}/{action}")),
  "revise" | "delete" | "entity" | "used" if valid && confirmed => client.post(format!("{base}/records/{item}/{action}")).json(&payload),
  "consolidate" | "unlink" | "hybrid" if confirmed => client.post(format!("{base}/{action}")).json(&payload),
  "rebuild" | "clear" if confirmed => client.post(format!("{base}/index/{action}")).json(&payload),
  "export" | "preview" | "import" | "acknowledge" if valid && confirmed => client.post(format!("{base}/records/{item}/vault/{action}")).json(&payload),
  _ => return Err("Invalid advanced memory action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(100)).send().await.map_err(|_| "Memory unavailable")?;
 if !response.status().is_success() { return Err("Memory action denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Memory response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 8388608 { return Err("Memory response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid memory response".into())
}
#[tauri::command]
async fn backend_model_router(action: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/model-router";
 let confirmed = payload.get("confirmed").and_then(|v|v.as_bool()) == Some(true);
 let req = match action.as_str() {
  "catalog" => client.get(format!("{base}/catalog")),
  "save" if confirmed => client.post(format!("{base}/profiles")).json(&payload),
  "remove" if confirmed => client.post(format!("{base}/profiles/remove")).json(&payload),
  "preview" => client.post(format!("{base}/preview")).json(&payload),
  _ => return Err("Invalid model routing action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(20)).send().await.map_err(|_| "Model router unavailable")?;
 if !response.status().is_success() { return Err("Model router denied or invalid".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Model catalog response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 1048576 { return Err("Model catalog response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid model catalog response".into())
}
fn main() {
 tauri::Builder::default().invoke_handler(tauri::generate_handler![backend_health, backend_models, backend_chat, backend_memory, backend_guardian, backend_agents, backend_learning, backend_resources, backend_linux_diagnostics, backend_integrations, backend_research, backend_skills, backend_projects, backend_cognition, backend_metacognition, backend_advanced_memory, backend_model_router]).run(tauri::generate_context!()).expect("NEXUS desktop failed");
}
