#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
fn local_token() -> Result<String, String> {
 let root = std::env::var_os("XDG_DATA_HOME").filter(|v| !v.is_empty()).map(std::path::PathBuf::from)
     .or_else(|| std::env::var_os("HOME").map(|v| std::path::PathBuf::from(v).join(".local/share"))).ok_or("Data directory unavailable")?;
 let token = std::fs::read_to_string(root.join("nexus/foundation/api-token")).map_err(|_| "Backend token unavailable")?;
 let token = token.trim();
 if token.len() != 64 || !token.bytes().all(|b| b.is_ascii_hexdigit()) { return Err("Invalid token".into()); }
 Ok(token.to_owned())
}
fn intelligence_client() -> Result<reqwest::Client, String> {
 reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(190)).build().map_err(|_| "Client unavailable".into())
}
mod chat;
mod chat_stream;
mod guardian;
mod agents;
mod system;
mod seals;
mod research;
mod memory;
mod voice;
mod camera;
#[cfg(target_os = "linux")]
mod voice_linux;

#[cfg(target_os = "linux")]
fn configure_webkit(app: &mut tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    use tauri::Manager;
    use webkit2gtk::{HardwareAccelerationPolicy, SettingsExt, WebViewExt};

    let software = std::env::var_os("NEXUS_WEBKIT_SOFTWARE").as_deref() == Some(std::ffi::OsStr::new("1"));
    let webview = app.get_webview_window("main").ok_or("NEXUS main WebView unavailable")?;
    webview.with_webview(move |platform| {
        if let Some(settings) = platform.inner().settings() {
            settings.set_enable_media_stream(true);
            if software {
                settings.set_hardware_acceleration_policy(HardwareAccelerationPolicy::Never);
                eprintln!("NEXUS WebKitGTK acceleration: {:?}", settings.hardware_acceleration_policy());
            }
        } else {
            eprintln!("NEXUS WebKitGTK settings unavailable");
        }
    })?;
    Ok(())
}

fn main() {
 let builder = tauri::Builder::default();
 #[cfg(target_os = "linux")]
 let builder = builder.setup(configure_webkit);
 builder.manage(voice::VoiceJob::default()).manage(camera::CameraPermission::default()).on_permission_request(camera::handle_permission).invoke_handler(tauri::generate_handler![system::backend_health, system::backend_update_timeline, system::backend_update_status, system::backend_evolution_review, system::backend_home_timeline, system::backend_backups, seals::backend_verify_seal, seals::backend_sign_seal, seals::backend_seal_identity, seals::backend_seal_receipts, system::desktop_notification, chat::backend_models, chat::backend_chat, chat::backend_chat_cancel, memory::backend_memory, guardian::backend_guardian, guardian::guardian_check_local_input, guardian::guardian_verify_local_input, agents::backend_agents, agents::backend_task_schedule, agents::backend_agent_controls, agents::backend_agent_profile, agents::backend_specialist_consult, agents::backend_specialist_evaluation, agents::backend_learning, system::backend_resources, system::backend_resource_reservation, system::backend_linux_diagnostics, system::backend_integrations, research::backend_research, agents::backend_skills, agents::backend_projects, research::backend_cognition, research::backend_metacognition, memory::backend_advanced_memory, chat::backend_model_router, voice::voice_capabilities, voice::voice_control, voice::voice_transcribe, voice::voice_speak, camera::camera_preview_permission]).run(tauri::generate_context!()).expect("NEXUS desktop failed");
}
