use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_operational_facts(question: String) -> Result<serde_json::Value, String> {
 let question = question.trim();
 if question.is_empty() || question.chars().count() > 400 {
    return Err("Invalid question (HTTP 422)".into());
 }
 let response = intelligence_client()?.post("http://127.0.0.1:8765/api/v1/operational/facts")
    .timeout(std::time::Duration::from_secs(8))
    .bearer_auth(local_token()?)
    .json(&serde_json::json!({"question": question}))
    .send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() {
    return Err(format!("Operational facts unavailable (HTTP {})", response.status().as_u16()));
 }
 response.json().await.map_err(|_| "Invalid response".into())
}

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
 saved_knowledge_embedding: Option<serde_json::Value>,
 routing: Option<serde_json::Value>,
 style: Option<String>,
 attachment: Option<serde_json::Value>,
 attachments: Option<Vec<serde_json::Value>>,
 uploaded_attachments: Option<bool>,
 request_id: Option<String>,
 on_chunk: tauri::ipc::Channel<serde_json::Value>,
) -> Result<(), String> {
 let uploaded = uploaded_attachments.unwrap_or(false);
 let attachments = attachments.unwrap_or_default();
 if uploaded && (request_id.is_none() || attachment.is_some() || !attachments.is_empty() || saved_knowledge_embedding.is_some()) { return Err("Invalid uploaded attachment request".into()); }
 if attachments.len() > 4 || (attachment.is_some() && !attachments.is_empty()) { return Err("Invalid attachments".into()); }
 validate_chat_attachment_budget(attachment.iter().chain(attachments.iter()))?;
 let saved_embedding = match saved_knowledge_embedding {
  None => None,
  Some(value) => {
   if attachment.is_some() || !attachments.is_empty() || value.as_object().is_none_or(|o| o.len()!=2) || value.get("confirmed").and_then(|v|v.as_bool())!=Some(true) { return Err("Invalid knowledge embedding selection".into()); }
   let revision = value.get("revision").and_then(|v|v.as_u64()).filter(|n|(1..=2147483647).contains(n)).ok_or("Invalid knowledge embedding revision")?;
   Some(serde_json::json!({"revision":revision,"confirmed":true}))
  }
 };
 if request_id.as_ref().is_some_and(|id| !valid_request_id(id)) { return Err("Invalid request identifier".into()); }
 if model.is_empty() || model.len() > 800 || message.is_empty() || message.len() > 64000 { return Err("Invalid input".into()); }
 let response = intelligence_client()?.post("http://127.0.0.1:8765/api/v1/chat").timeout(std::time::Duration::from_secs(320)).bearer_auth(local_token()?).json(&serde_json::json!({"model": model, "message": message, "history": history.unwrap_or_default(), "memory_query": memory_query, "saved_knowledge_embedding": saved_embedding, "attachment": attachment, "attachments": attachments, "uploaded_attachments": uploaded, "request_id": request_id, "routing": routing, "style": style.as_deref().unwrap_or("standard")})).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err(format!("Generation unavailable (HTTP {})", response.status().as_u16())); }
 super::chat_stream::forward(response, |item| {
    on_chunk.send(item).map_err(|_| "Client disconnected".to_owned())
 }).await
}

fn valid_request_id(id: &str) -> bool {
 id.len() == 36 && id.bytes().enumerate().all(|(i,b)| if [8,13,18,23].contains(&i) { b == b'-' } else { b.is_ascii_hexdigit() })
}

#[tauri::command]
pub(crate) async fn backend_chat_cancel(request_id: String) -> Result<serde_json::Value,String> {
 if !valid_request_id(&request_id) { return Err("Invalid request identifier".into()); }
 let response = intelligence_client()?.post(format!("http://127.0.0.1:8765/api/v1/chat/{request_id}/cancel")).bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Cancellation unavailable")?;
 if !response.status().is_success() { return Err(format!("Cancellation unavailable (HTTP {})",response.status().as_u16())); }
 response.json().await.map_err(|_| "Invalid cancellation response".into())
}

#[tauri::command]
pub(crate) async fn backend_model_router(action: String, mut payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/model-router";
 let provider = match payload.get("provider") { None => "ollama", Some(value) => value.as_str().ok_or("Invalid local provider")? }.to_owned();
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


fn validate_chat_attachment_budget<'a>(items: impl Iterator<Item=&'a serde_json::Value> + Clone) -> Result<(), String> {
 const LEGACY: usize = 2 * 1024 * 1024;
 const IMAGES: usize = 8 * 1024 * 1024;
 let only_images = items.clone().all(|v| matches!(v.get("kind").and_then(|k|k.as_str()), Some("png"|"jpeg")));
 let limit = if only_images { IMAGES } else { LEGACY };
 let mut total = 0usize;
 for item in items {
  let data = item.get("data").and_then(|v|v.as_str()).ok_or("Invalid attachment")?;
  if data.is_empty() || data.len()%4!=0 || data.len()>4*((limit+2)/3) { return Err("Invalid attachment envelope or size".into()); }
  let padding = if data.ends_with("==") { 2 } else if data.ends_with('=') { 1 } else { 0 };
  total=total.saturating_add(data.len()/4*3-padding);
  if total>limit { return Err("Combined attachments too large".into()); }
 }
 Ok(())
}

#[cfg(test)]
mod attachment_budget_tests {
 use super::*;
 #[test]
 fn image_only_budget_and_legacy_mixed() {
  let image = serde_json::json!({"kind":"png","data":"AAAA".repeat(1024*1024)});
  assert!(validate_chat_attachment_budget([&image].into_iter()).is_ok());
  let text = serde_json::json!({"kind":"txt","data":"eA=="});
  assert!(validate_chat_attachment_budget([&image,&text].into_iter()).is_err());
 }
}


#[tauri::command]
pub(crate) async fn backend_chat_upload(
 action: String, request_id: Option<String>, files: Option<Vec<serde_json::Value>>,
 index: Option<usize>, offset: Option<usize>, data: Option<Vec<u8>>,
) -> Result<serde_json::Value,String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/chat/uploads";
 let request = if action == "capabilities" && request_id.is_none() && files.is_none() && data.is_none() {
  client.get(format!("{base}/capabilities"))
 } else {
  let id = request_id.as_deref().filter(|s|valid_request_id(s)&&*s==s.to_ascii_lowercase().as_str()).ok_or("Invalid upload identifier")?;
  let url = format!("{base}/{id}");
  match action.as_str() {
   "begin" if data.is_none() => {
    let files = files.ok_or("Missing attachment declarations")?;
    validate_upload_specs(&files)?;
    client.post(url).json(&serde_json::json!({"files":files}))
   },
   "chunk" if files.is_none() => {
    let index = index.filter(|n| *n<4).ok_or("Invalid attachment index")?;
    let offset = offset.filter(|n| *n<8*1024*1024).ok_or("Invalid attachment offset")?;
    let data = data.filter(|d| !d.is_empty()&&d.len()<=256*1024&&d.len()<=8*1024*1024-offset).ok_or("Invalid attachment block")?;
    client.put(format!("{url}/files/{index}/chunk")).query(&[("offset",offset.to_string())])
      .header("Content-Type","application/octet-stream").body(data)
   },
   "discard" if files.is_none()&&data.is_none() => client.delete(url),
   "status" if files.is_none()&&data.is_none() => client.get(url),
   _ => return Err("Invalid attachment operation".into()),
  }
 };
 let mut response = request.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(20)).send().await.map_err(|_|"Attachment upload unavailable")?;
 if !response.status().is_success() { return Err(format!("Attachment upload unavailable (HTTP {})",response.status().as_u16())); }
 let mut bytes=Vec::new();
 while let Some(chunk)=response.chunk().await.map_err(|_|"Attachment upload response interrupted")? {
  if bytes.len().saturating_add(chunk.len())>16384 { return Err("Attachment upload response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_|"Invalid upload response".into())
}

fn validate_upload_specs(files:&[serde_json::Value])->Result<(),String>{
 if files.is_empty()||files.len()>4{return Err("Invalid attachment count".into());}
 let mut total=0u64;let mut only_images=true;let mut media=0;
 for f in files{
  if f.as_object().is_none_or(|o|o.len()!=3){return Err("Invalid attachment declaration".into());}
  let kind=f.get("kind").and_then(|v|v.as_str()).ok_or("Invalid attachment kind")?;
  if !matches!(kind,"png"|"jpeg"|"txt"|"pdf"|"docx"|"wav"|"mp3"|"ogg"|"flac"|"mp4"|"webm"){return Err("Invalid attachment kind".into());}
  only_images &= matches!(kind,"png"|"jpeg");
  if matches!(kind,"wav"|"mp3"|"ogg"|"flac"|"mp4"|"webm"){media+=1;}
  let size=f.get("size").and_then(|v|v.as_u64()).filter(|n|(1..=8*1024*1024).contains(n)).ok_or("Invalid attachment size")?;
  let digest=f.get("digest").and_then(|v|v.as_str()).ok_or("Invalid attachment digest")?;
  if digest.len()!=64||!digest.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)){return Err("Invalid attachment digest".into());}
  total+=size;
 }
 let limit=if only_images{8*1024*1024}else{2*1024*1024};
 if total>limit||media>1{return Err("Attachment budget exceeded".into());}
 Ok(())
}

#[cfg(test)]
mod upload_spec_tests{
 use super::*;
 #[test]
 fn limits_and_formats(){
  let image=serde_json::json!({"kind":"png","size":3*1024*1024,"digest":"a".repeat(64)});
  let text=serde_json::json!({"kind":"txt","size":1,"digest":"b".repeat(64)});
  assert!(validate_upload_specs(&[image.clone()]).is_ok());
  assert!(validate_upload_specs(&[image,text.clone()]).is_err());
  assert!(validate_upload_specs(&[text]).is_ok());
  assert!(validate_upload_specs(&[]).is_err());
 }
}
