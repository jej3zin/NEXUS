use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_models() -> Result<serde_json::Value, String> {
 let response = intelligence_client()?.get("http://127.0.0.1:8765/api/v1/models").bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Models unavailable".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_chat(
 model: String,
 message: String,
 history: Option<Vec<serde_json::Value>>,
 memory_query: Option<String>,
 routing: Option<serde_json::Value>,
 style: Option<String>,
 on_chunk: tauri::ipc::Channel<serde_json::Value>,
) -> Result<(), String> {
 if model.is_empty() || model.len() > 800 || message.is_empty() || message.len() > 64000 { return Err("Invalid input".into()); }
 let mut response = intelligence_client()?.post("http://127.0.0.1:8765/api/v1/chat").bearer_auth(local_token()?).json(&serde_json::json!({"model": model, "message": message, "history": history.unwrap_or_default(), "memory_query": memory_query, "routing": routing, "style": style.as_deref().unwrap_or("standard")})).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err(format!("Generation unavailable (HTTP {})", response.status().as_u16())); }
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
pub(crate) async fn backend_model_router(action: String, mut payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/model-router";
 let provider = payload.get("provider").and_then(|v|v.as_str()).unwrap_or("ollama").to_owned();
 if !matches!(provider.as_str(), "ollama" | "llamacpp" | "localai") { return Err("Invalid local provider".into()); }
 if let Some(object) = payload.as_object_mut() { object.remove("provider"); }
 let confirmed = payload.get("confirmed").and_then(|v|v.as_bool()) == Some(true);
 let req = match action.as_str() {
  "catalog" => client.get(format!("{base}/catalog")),
  "save" if confirmed => client.post(format!("{base}/profiles")).json(&payload),
  "remove" if confirmed => client.post(format!("{base}/profiles/remove")).json(&payload),
  "preview" => client.post(format!("{base}/preview")).json(&payload),
  "generate" if confirmed => client.post(format!("{base}/generate")).json(&payload),
  "embed" if confirmed => client.post(format!("{base}/embed")).json(&payload),
  _ => return Err("Invalid model routing action".into())
 };
 let timeout = if matches!(action.as_str(), "generate" | "embed") { 190 } else { 20 };
 let mut response = req.query(&[("provider", provider.as_str())]).bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(timeout)).send().await.map_err(|_| "Model router unavailable")?;
 if !response.status().is_success() { return Err("Model router denied or invalid".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Model catalog response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 1048576 { return Err("Model catalog response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid model catalog response".into())
}
