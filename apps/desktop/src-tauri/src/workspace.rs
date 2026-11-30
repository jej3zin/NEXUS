use super::{intelligence_client, local_token};
use std::time::Duration;

#[tauri::command]
pub(crate) async fn backend_workspace_export(
    id: String,
    title: String,
    markdown: String,
    confirmed: bool,
) -> Result<serde_json::Value, String> {
    if !confirmed || id.len() != 36 || title.len() > 400 || markdown.len() > 32_000 {
        return Err("Invalid workspace export request".into());
    }
    let response = intelligence_client()?
        .post("http://127.0.0.1:8765/api/v1/workspace/vault/export")
        .bearer_auth(local_token()?)
        .timeout(Duration::from_secs(5))
        .json(&serde_json::json!({"id": id, "title": title, "markdown": markdown, "confirmed": confirmed}))
        .send()
        .await
        .map_err(|_| "Workspace vault unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Workspace export failed (HTTP {})", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Invalid workspace export response".into())
}
