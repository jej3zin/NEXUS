use super::{intelligence_client, local_token};
use std::time::Duration;

#[tauri::command]
pub(crate) async fn backend_workspace_export(
    id: String,
    title: String,
    markdown: String,
    confirmed: bool,
) -> Result<serde_json::Value, String> {
    workspace_vault("export", id, title, markdown, confirmed).await
}

#[tauri::command]
pub(crate) async fn backend_workspace_preview(
    id: String,
    title: String,
    markdown: String,
    confirmed: bool,
) -> Result<serde_json::Value, String> {
    workspace_vault("preview", id, title, markdown, confirmed).await
}

async fn workspace_vault(
    action: &str,
    id: String,
    title: String,
    markdown: String,
    confirmed: bool,
) -> Result<serde_json::Value, String> {
    if !confirmed || id.len() != 36 || title.len() > 400 || markdown.len() > 32_000 {
        return Err("Invalid workspace vault request".into());
    }
    let response = intelligence_client()?
        .post(format!("http://127.0.0.1:8765/api/v1/workspace/vault/{action}"))
        .bearer_auth(local_token()?)
        .timeout(Duration::from_secs(5))
        .json(&serde_json::json!({"id": id, "title": title, "markdown": markdown, "confirmed": confirmed}))
        .send()
        .await
        .map_err(|_| "Workspace vault unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Workspace vault request failed (HTTP {})", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Invalid workspace vault response".into())
}


#[tauri::command]
pub(crate) async fn backend_workspace_collection(
    name: String,
    action: String,
    payload: Option<serde_json::Value>,
) -> Result<serde_json::Value, String> {
    if !matches!(name.as_str(), "notes" | "decisions" | "tables" | "agenda") {
        return Err("Invalid workspace collection".into());
    }
    let url = format!("http://127.0.0.1:8765/api/v1/workspace/collections/{name}");
    let client = intelligence_client()?;
    let request = match (action.as_str(), payload) {
        ("read", None) => client.get(url),
        ("write", Some(body)) => {
            let raw = serde_json::to_vec(&body).map_err(|_| "Invalid collection payload")?;
            if raw.len() > 24 * 1024 * 1024 {
                return Err("Workspace collection too large".into());
            }
            client.put(url).header("Content-Type", "application/json").body(raw)
        }
        _ => return Err("Invalid workspace collection operation".into()),
    };
    let response = request.bearer_auth(local_token()?)
        .timeout(Duration::from_secs(20))
        .send().await.map_err(|_| "Workspace storage unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Workspace collection request failed (HTTP {})", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Invalid workspace collection response".into())
}


#[tauri::command]
pub(crate) async fn backend_workspace_vault_history(
    action: String,
    payload: serde_json::Value,
) -> Result<serde_json::Value, String> {
    if !matches!(action.as_str(), "history" | "checkpoint" | "restore" | "scan" | "apply") {
        return Err("Invalid workspace vault operation".into());
    }
    let raw = serde_json::to_vec(&payload).map_err(|_| "Invalid vault request")?;
    if raw.len() > 64 * 1024 {
        return Err("Workspace vault request too large".into());
    }
    let response = intelligence_client()?
        .post(format!("http://127.0.0.1:8765/api/v1/workspace/vault/{action}"))
        .bearer_auth(local_token()?)
        .timeout(Duration::from_secs(20))
        .header("Content-Type", "application/json")
        .body(raw)
        .send().await.map_err(|_| "Workspace vault unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Workspace vault request failed (HTTP {})", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Invalid workspace vault response".into())
}

#[tauri::command]
pub(crate) async fn backend_agenda_reminders(
    action: String, payload: serde_json::Value,
) -> Result<serde_json::Value, String> {
    if !matches!(action.as_str(), "start" | "claim" | "pause" | "history" | "status") || payload.to_string().len() > 256 {
        return Err("Pedido de lembretes inválido.".into());
    }
    let response = intelligence_client()?
        .post(format!("http://127.0.0.1:8765/api/v1/agenda/reminders/{action}"))
        .bearer_auth(local_token()?).timeout(Duration::from_secs(5)).json(&payload)
        .send().await.map_err(|_| "Agenda indisponível.")?;
    if !response.status().is_success() {
        return Err(format!("Consulta da Agenda recusada (HTTP {}).", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Resposta inválida.".into())
}


#[tauri::command]
pub(crate) async fn backend_agenda_import(kind: String, after: String) -> Result<serde_json::Value, String> {
    if !matches!(kind.as_str(), "scheduled_jobs" | "notifications") || after.chars().count() > 200 || after.contains('\0') {
        return Err("Consulta de arquivo inválida.".into());
    }
    let mut response = intelligence_client()?
        .get(format!("http://127.0.0.1:8765/api/v1/agenda/imported/{kind}"))
        .query(&[("after", after)])
        .bearer_auth(local_token()?).timeout(Duration::from_secs(8))
        .send().await.map_err(|_| "Arquivo da Agenda indisponível.")?;
    if !response.status().is_success() {
        return Err(format!("Consulta do arquivo recusada (HTTP {}).", response.status().as_u16()));
    }
    // 50 records of 16 KiB each, with bounded JSON envelope overhead.
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Consulta interrompida.")? {
        if bytes.len().saturating_add(chunk.len()) > 1_048_576 {
            return Err("Resposta do arquivo excede o limite.".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "Resposta inválida.".into())
}

#[tauri::command]
pub(crate) async fn backend_strategic_alignment(
    action: String, project: Option<String>, before: Option<u32>, payload: Option<serde_json::Value>,
) -> Result<serde_json::Value, String> {
    let base = "http://127.0.0.1:8765/api/v1/strategy";
    let client = intelligence_client()?;
    let request = match (action.as_str(), payload) {
        ("context", None) => {
            let id = project.ok_or("Projeto ausente.")?;
            if id.len() != 36 || !id.bytes().all(|c| c.is_ascii_hexdigit() || c == b'-') {
                return Err("Identificador de projeto inválido.".into());
            }
            let request = client.get(format!("{base}/{id}"));
            if let Some(offset) = before { request.query(&[("before", offset)]) } else { request }
        }
        ("preview" | "reviews", Some(body)) if body.to_string().len() <= 24 * 1024 => {
            client.post(format!("{base}/{action}")).json(&body)
        }
        _ => return Err("Operação de revisão inválida.".into()),
    };
    let response = request.bearer_auth(local_token()?).timeout(Duration::from_secs(10))
        .send().await.map_err(|_| "Bússola indisponível.")?;
    if !response.status().is_success() {
        return Err(format!("Revisão recusada (HTTP {}).", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Resposta da Bússola inválida.".into())
}

#[tauri::command]
pub(crate) async fn backend_daily_journal(
    action: String, payload: serde_json::Value,
) -> Result<serde_json::Value, String> {
    if !matches!(action.as_str(), "preview" | "save" | "forget") || payload.to_string().len() > 2048 {
        return Err("Pedido de diário inválido.".into());
    }
    let response = intelligence_client()?
        .post(format!("http://127.0.0.1:8765/api/v1/agenda/journal/{action}"))
        .bearer_auth(local_token()?).timeout(Duration::from_secs(10)).json(&payload)
        .send().await.map_err(|_| "Diário indisponível.")?;
    if !response.status().is_success() {
        return Err(format!("Consulta do diário recusada (HTTP {}).", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Resposta de diário inválida.".into())
}
