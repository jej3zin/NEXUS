use super::{intelligence_client, local_token};
use std::time::Duration;
use tauri::ipc::{InvokeBody, Request};

const MAX_ARTIFACT: usize = 16 * 1024 * 1024;
const BASE: &str = "http://127.0.0.1:8765/api/v1/seals";

async fn seal_response(request: reqwest::RequestBuilder) -> Result<serde_json::Value, String> {
    let mut response = request
        .timeout(Duration::from_secs(15))
        .bearer_auth(local_token()?)
        .send()
        .await
        .map_err(|_| "Serviço local de selos indisponível.")?;

    match response.status().as_u16() {
        200 | 201 => {}
        403 => return Err("Operação de selo bloqueada pelo Guardian.".into()),
        409 => return Err("Identidade indisponível, ocupada ou incompatível com a operação.".into()),
        413 | 415 | 422 => return Err("Dados do selo inválidos ou frase secreta rejeitada.".into()),
        _ => return Err("Serviço local de selos indisponível.".into()),
    }

    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Resposta de selo inválida.")? {
        if bytes.len() + chunk.len() > 32 * 1024 {
            return Err("Resposta de selo inválida.".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "Resposta de selo inválida.".into())
}

#[tauri::command]
pub(crate) async fn backend_verify_seal(request: Request<'_>) -> Result<serde_json::Value, String> {
    let InvokeBody::Raw(payload) = request.body() else {
        return Err("Dados binários do selo esperados.".into());
    };
    if payload.len() <= 98 || payload.len() > 98 + 4096 + MAX_ARTIFACT {
        return Err("O tamanho dos dados do selo é inválido.".into());
    }

    seal_response(
        intelligence_client()?
            .post(format!("{BASE}/verify"))
            .header("Content-Type", "application/octet-stream")
            .body(payload.clone()),
    )
    .await
}

#[tauri::command]
pub(crate) async fn backend_sign_seal(request: Request<'_>) -> Result<serde_json::Value, String> {
    let InvokeBody::Raw(payload) = request.body() else {
        return Err("Dados binários do selo esperados.".into());
    };
    if payload.len() < 18 || payload.len() > 2 + 256 + MAX_ARTIFACT {
        return Err("O tamanho dos dados de assinatura é inválido.".into());
    }
    seal_response(
        intelligence_client()?
            .post(format!("{BASE}/sign"))
            .header("Content-Type", "application/octet-stream")
            .header("X-Nexus-Confirmed", "true")
            .body(payload.clone()),
    )
    .await
}

#[tauri::command]
pub(crate) async fn backend_seal_identity(
    action: String,
    passphrase: Option<String>,
    new_passphrase: Option<String>,
    fingerprint: Option<String>,
) -> Result<serde_json::Value, String> {
    let client = intelligence_client()?;
    let passphrase = passphrase.filter(|value| (16..=256).contains(&value.len()));
    let new_passphrase = new_passphrase.filter(|value| (16..=256).contains(&value.len()));
    let valid_fingerprint = fingerprint.as_ref().is_some_and(|value|
        value.len() == 64 && value.bytes().all(|byte| byte.is_ascii_hexdigit()));
    let request = match action.as_str() {
        "info" => client.get(format!("{BASE}/identity")),
        "create" if passphrase.is_some() => client.post(format!("{BASE}/identity")).json(
            &serde_json::json!({"confirmed":true, "passphrase":passphrase})),
        "rotate" if passphrase.is_some() && new_passphrase.is_some() =>
            client.post(format!("{BASE}/identity/rotate")).json(
                &serde_json::json!({"confirmed":true, "passphrase":passphrase, "new_passphrase":new_passphrase})),
        "revoke" if passphrase.is_some() && valid_fingerprint =>
            client.post(format!("{BASE}/identity/revoke")).json(
                &serde_json::json!({"confirmed":true, "passphrase":passphrase, "fingerprint":fingerprint})),
        _ => return Err("Dados da identidade inválidos.".into()),
    };
    seal_response(request).await
}

#[tauri::command]
pub(crate) async fn backend_seal_receipts(receipt: Option<String>) -> Result<serde_json::Value, String> {
    let client = intelligence_client()?;
    let request = match receipt {
        None => client.get(format!("{BASE}/issued")),
        Some(receipt) if receipt.len() == 86 && receipt.is_ascii()
            && receipt.ends_with(".json") && receipt.as_bytes()[16] == b'-'
            && receipt[17..81].bytes().all(|byte| byte.is_ascii_hexdigit()) =>
                client.get(format!("{BASE}/issued/{receipt}")),
        _ => return Err("Registro de selo inválido.".into()),
    };
    seal_response(request).await
}
