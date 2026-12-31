#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod credential;
use credential::local_token;
fn intelligence_client() -> Result<reqwest::Client, String> {
 reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none()).timeout(std::time::Duration::from_secs(190)).build().map_err(|_| "Client unavailable".into())
}
mod chat;
mod chat_stream;
mod guardian;
mod agents;
mod developer;
mod system;
mod robotics;
mod research;
mod memory;
mod knowledge_import;
mod workspace;
mod voice;
mod camera;
mod native_camera;
mod native_music;
#[cfg(target_os = "linux")]
mod lifecycle;
#[cfg(target_os = "linux")]
mod tray;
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
 let builder = builder.setup(|app| {
     configure_webkit(app)?;

     if lifecycle::in_managed_unit()
         || std::env::var("NEXUS_ENABLE_TRAY").as_deref() == Ok("1")
     {
         if let Err(error) = tray::install(app) {
             eprintln!("NEXUS tray unavailable: {error}");
         }
     }

     Ok(())
 }).on_window_event(lifecycle::handle);
 builder.manage(voice::VoiceJob::default()).manage(camera::CameraPermission::default()).manage(native_camera::NativeCamera::default()).manage(native_music::NativeMusic::default()).on_permission_request(camera::handle_permission).invoke_handler(tauri::generate_handler![system::backend_health, system::backend_update_timeline, system::backend_update_status, system::backend_home_timeline, system::desktop_notification, chat::backend_models, chat::backend_operational_facts, chat::backend_chat, chat::backend_chat_cancel, chat::backend_chat_upload, memory::backend_memory, knowledge_import::backend_knowledge_import, knowledge_import::backend_knowledge_upload, guardian::backend_guardian, guardian::guardian_check_local_input, guardian::guardian_verify_local_input, agents::backend_agents, developer::backend_developer, agents::backend_agent_controls, agents::backend_agent_profile, agents::backend_specialist_consult, agents::backend_specialist_evaluation, agents::backend_learning, system::backend_resources, system::backend_compute, system::backend_database_check, system::backend_maintenance_report, system::backend_operational_alerts, system::backend_database_backup, system::backend_database_backups, system::backend_database_recovery, system::backend_linux_diagnostics, system::backend_integrations, robotics::simulate_grid, system::client_platform, research::backend_research, agents::backend_skills, agents::backend_projects, research::backend_cognition, research::backend_metacognition, memory::backend_advanced_memory, chat::backend_model_router, voice::voice_capabilities, voice::voice_control, voice::voice_transcribe, voice::voice_speak, camera::camera_preview_permission, native_camera::camera_native_start, native_camera::camera_native_frame, native_camera::camera_native_stop, native_music::music_native_start, native_music::music_native_status, native_music::music_native_stop, workspace::backend_workspace_export, workspace::backend_workspace_preview, workspace::backend_agenda_reminders, workspace::backend_agenda_import, workspace::backend_workspace_collection, workspace::backend_strategic_alignment, workspace::backend_daily_journal, workspace::backend_workspace_vault_history]).run(tauri::generate_context!()).expect("NEXUS desktop failed");
}
