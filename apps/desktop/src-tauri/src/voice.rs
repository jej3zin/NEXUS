use tauri::Emitter;
use std::sync::{
    atomic::{AtomicU8, Ordering::Relaxed},
    Arc, Mutex,
};

#[derive(Default)]
pub struct VoiceJob(Mutex<Option<Arc<AtomicU8>>>);

#[tauri::command]
pub fn voice_capabilities() -> serde_json::Value {
    #[cfg(target_os = "linux")]
    {
        let missing = crate::voice_linux::dictation_missing();
        serde_json::json!({
            "dictation": missing.is_empty(),
            "dictationMissing": missing,
            "microphones": crate::voice_linux::capture_inputs().into_iter()
                .map(|(id, label)| serde_json::json!({ "id": id, "label": label }))
                .collect::<Vec<_>>(),
            "synthesis": crate::voice_linux::can_speak(),
            "neuralVoices": crate::voice_linux::neural_voices()
        })
    }
    #[cfg(not(target_os = "linux"))]
    serde_json::json!({ "dictation": false, "synthesis": false })
}

#[tauri::command]
pub fn voice_control(state: tauri::State<'_, VoiceJob>, finish: bool) {
    if let Ok(job) = state.0.lock() {
        if let Some(control) = job.as_ref() {
            let _ = control.fetch_max(if finish { 1 } else { 2 }, Relaxed);
        }
    }
}

async fn run<T: Send + 'static>(
    state: &VoiceJob,
    action: &'static str,
    authorization: serde_json::Value,
    work: impl FnOnce(&AtomicU8) -> Result<T, &'static str> + Send + 'static,
) -> Result<T, String> {
    let control = Arc::new(AtomicU8::new(0));
    {
        let mut slot = state
            .0
            .lock()
            .map_err(|_| "Controle de voz indisponível.")?;
        if slot.is_some() {
            return Err("Já há uma operação de voz em andamento.".into());
        }
        *slot = Some(control.clone());
    }
    let monitor_control=control.clone();
    let monitor=tauri::async_runtime::spawn(async move {
        loop {
            tokio::time::sleep(std::time::Duration::from_millis(500)).await;
            if !crate::guardian::local_input_still_authorized(action,&authorization).await {
                monitor_control.store(2, Relaxed); break;
            }
        }
    });
    let result = tauri::async_runtime::spawn_blocking(move || work(&control)).await;
    monitor.abort();
    if let Ok(mut slot) = state.0.lock() {
        *slot = None;
    }
    result
        .map_err(|_| "A operação de voz falhou.")?
        .map_err(String::from)
}

#[tauri::command]
pub async fn voice_transcribe(
    app: tauri::AppHandle,
    state: tauri::State<'_, VoiceJob>,
    language: String,
    input: Option<String>,
) -> Result<String, String> {
    let authorization=crate::guardian::authorize_local_input("voice.capture").await?;
    run(&state, "voice.capture", authorization, move |control| {
        #[cfg(target_os = "linux")]
        return crate::voice_linux::dictate(&language, input.as_deref(), control, |event| { let _=app.emit("nexus-voice-input",event); });
        #[cfg(not(target_os = "linux"))]
        {
            let _ = (language, input, control);
            Err("Ditado nativo indisponível neste sistema.")
        }
    })
    .await
}

#[tauri::command]
pub async fn voice_speak(
    app: tauri::AppHandle,
    state: tauri::State<'_, VoiceJob>,
    voice: String,
    rate: u32,
    volume: u32,
    text: String,
) -> Result<(), String> {
    let authorization=crate::guardian::authorize_local_input("voice.speak").await?;
    run(&state, "voice.speak", authorization, move |control| {
        #[cfg(target_os = "linux")]
        return crate::voice_linux::speak(&voice, rate, volume, &text, control, |event| { let _=app.emit("nexus-voice-output",event); });
        #[cfg(not(target_os = "linux"))]
        {
            let _ = (voice, rate, volume, text, control);
            Err("Síntese nativa indisponível neste sistema.")
        }
    })
    .await
}
