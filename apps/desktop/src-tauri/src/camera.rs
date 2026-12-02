use std::{
    sync::Mutex,
    time::{Duration, Instant},
};
use tauri::{
    webview::{PermissionKind, PermissionResponse},
    Manager, State, Webview,
};

#[derive(Default)]
pub struct CameraPermission(Mutex<Option<Instant>>);

#[tauri::command]
pub async fn camera_preview_permission(
    webview: Webview,
    permission: State<'_, CameraPermission>,
    allow: bool,
) -> Result<(), String> {
    if webview.label() != "main" {
        return Err("Janela de câmera não autorizada.".into());
    }
    if allow { crate::guardian::check_local_input("camera.preview").await?; }
    let mut pending = permission.0.lock().map_err(|_| "Câmera indisponível.")?;
    *pending = allow.then(|| Instant::now() + Duration::from_secs(15));
    Ok(())
}

pub fn handle_permission(webview: Webview, kind: PermissionKind) -> PermissionResponse {
    if !matches!(kind, PermissionKind::Camera) {
        return PermissionResponse::Default;
    }
    if webview.label() == "main" {
        let permission = webview.state::<CameraPermission>();
        let granted = permission
            .0
            .lock()
            .ok()
            .and_then(|mut pending| pending.take())
            .is_some_and(|deadline| Instant::now() < deadline);
        if granted {
            return PermissionResponse::Allow;
        }
    }
    PermissionResponse::Deny
}
