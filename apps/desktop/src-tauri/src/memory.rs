use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_memory(action: String, query: String, model: String) -> Result<serde_json::Value, String> {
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
pub(crate) async fn backend_advanced_memory(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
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
  "graph-overview" => {
   let query = payload.get("query").and_then(|value| value.as_str()).ok_or("Invalid query")?;
   let offset = payload.get("offset").and_then(|value| value.as_u64()).ok_or("Invalid offset")?;
   client.get(format!("{base}/graph")).query(&[("q", query.to_owned()), ("offset", offset.to_string())])
  },
  "graph-detail" if valid => client.get(format!("{base}/graph/{item}/detail")),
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
 let timeout = if action=="rebuild" || action=="hybrid" { 190 } else { 100 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(timeout)).send().await.map_err(|_| "Memory unavailable")?;
 if !response.status().is_success() { return Err("Memory action denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Memory response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 8388608 { return Err("Memory response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid memory response".into())
}
