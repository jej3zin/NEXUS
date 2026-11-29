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
mod guardian;
mod agents;
mod system;
mod research;
mod memory;
mod voice;
#[cfg(target_os = "linux")]
mod voice_linux;

fn main() {
 tauri::Builder::default().manage(voice::VoiceJob::default()).invoke_handler(tauri::generate_handler![system::backend_health, chat::backend_models, chat::backend_chat, memory::backend_memory, guardian::backend_guardian, agents::backend_agents, agents::backend_agent_controls, agents::backend_learning, system::backend_resources, system::backend_linux_diagnostics, system::backend_integrations, research::backend_research, agents::backend_skills, agents::backend_projects, research::backend_cognition, research::backend_metacognition, memory::backend_advanced_memory, chat::backend_model_router, voice::voice_capabilities, voice::voice_control, voice::voice_transcribe, voice::voice_speak]).run(tauri::generate_context!()).expect("NEXUS desktop failed");
}
