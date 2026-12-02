use super::{intelligence_client, local_token};
use serde_json::Value;
use std::time::Duration;

#[tauri::command]
pub(crate) async fn technology_registry(
    action: String,
    technology: Option<String>,
    before: Option<u64>,
    review: Option<Value>,
) -> Result<Value, String> {
    let client = intelligence_client()?;
    let base = "http://127.0.0.1:8765/api/v1/technology-registry";
    let id = technology.unwrap_or_default();
    if id.len() > 48 || !id.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') {
        return Err("Tecnologia inválida.".into());
    }
    let req = match action.as_str() {
        "catalog" => client.get(base),
        "history" if !id.is_empty() => {
            let get = client.get(format!("{base}/{id}/history"));
            if let Some(cursor) = before { get.query(&[("before", cursor)]) } else { get }
        }
        "review" if !id.is_empty() => {
            let body = review.ok_or("Revisão ausente.")?;
            if body["confirmed"].as_bool() != Some(true) || body.to_string().len() > 4096 {
                return Err("Revisão inválida.".into());
            }
            client.post(format!("{base}/{id}/reviews")).json(&body)
        }
        _ => return Err("Operação inválida.".into()),
    };
    let response = req.bearer_auth(local_token()?).timeout(Duration::from_secs(5))
        .send().await.map_err(|_| "Catálogo indisponível.")?;
    if !response.status().is_success() {
        return Err(format!("Consulta recusada (HTTP {}).", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Resposta de catálogo inválida.".into())
}
