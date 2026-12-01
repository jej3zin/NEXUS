use super::{intelligence_client, local_token};
use std::time::Duration;
use tauri::ipc::{InvokeBody, Request};

const MAX_REQUEST: usize = 98 + 4096 + 16 * 1024 * 1024;

#[tauri::command]
pub(crate) async fn backend_verify_seal(request: Request<'_>) -> Result<serde_json::Value, String> {
    let InvokeBody::Raw(payload) = request.body() else {
        return Err("Dados binários do selo esperados.".into());
    };
    if payload.len() <= 98 || payload.len() > MAX_REQUEST {
        return Err("O tamanho dos dados do selo é inválido.".into());
    }

    let mut response = intelligence_client()?
        .post("http://127.0.0.1:8765/api/v1/seals/verify")
        .timeout(Duration::from_secs(15))
        .bearer_auth(local_token()?)
        .header("Content-Type", "application/octet-stream")
        .body(payload.clone())
        .send()
        .await
        .map_err(|_| "Verificador local indisponível.")?;

    match response.status().as_u16() {
        200 => {}
        403 => return Err("Verificação bloqueada pelo Guardian.".into()),
        413 | 415 | 422 => return Err("Manifesto ou arquivos do selo inválidos.".into()),
        _ => return Err("Verificador local indisponível.".into()),
    }

    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Resposta de selo inválida.")? {
        if bytes.len() + chunk.len() > 4096 {
            return Err("Resposta de selo inválida.".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "Resposta de selo inválida.".into())
}
