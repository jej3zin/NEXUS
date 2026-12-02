use super::{intelligence_client, local_token};
use serde_json::{json, Value};
use std::time::Duration;

#[tauri::command]
pub(crate) async fn simulate_grid(
    moves: Vec<String>,
    obstacles: Vec<[u8; 2]>,
    fault_kind: Option<String>,
    fault_step: Option<u8>,
) -> Result<Value, String> {
    if moves.is_empty() || moves.len() > 64 || obstacles.len() > 32
        || !moves.iter().all(|m| matches!(m.as_str(), "north" | "south" | "east" | "west" | "wait"))
    {
        return Err("Plano de simulação inválido.".into());
    }
    let fault = match (fault_kind.as_deref(), fault_step) {
        (None, None) => Value::Null,
        (Some(kind @ ("interlock_open" | "telemetry_lost" | "emergency_stop")), Some(step))
            if step > 0 && usize::from(step) <= moves.len() => json!({"kind": kind, "before_step": step}),
        _ => return Err("Falha simulada inválida.".into()),
    };
    let response = intelligence_client()?
        .post("http://127.0.0.1:8765/api/v1/robotics/grid-simulation")
        .bearer_auth(local_token()?)
        .timeout(Duration::from_secs(5))
        .json(&json!({"moves": moves, "obstacles": obstacles, "fault": fault}))
        .send().await.map_err(|_| "Simulador indisponível.")?;
    if !response.status().is_success() {
        return Err(format!("Simulação recusada (HTTP {}).", response.status().as_u16()));
    }
    response.json().await.map_err(|_| "Resposta de simulação inválida.".into())
}
