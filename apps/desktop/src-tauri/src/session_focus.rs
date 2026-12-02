// The managed launcher provides a directory private to the desktop user.
// A connection can only request window activation, and carries no payload.
use std::{env, os::unix::net::UnixListener, path::PathBuf, thread, time::Duration};
use tauri::WebviewWindow;

pub(crate) fn listen(window: WebviewWindow) -> std::io::Result<()> {
    let Some(directory) = env::var_os("NEXUS_FOUNDATION_SESSION_DIR") else {
        return Ok(());
    };
    let listener = UnixListener::bind(PathBuf::from(directory).join("focus.sock"))?;
    thread::Builder::new().name("nexus-focus".into()).spawn(move || {
        for connection in listener.incoming() {
            if connection.is_err() { break; }
            let target = window.clone();
            if window.run_on_main_thread(move || {
                let _ = target.show();
                let _ = target.unminimize();
                let _ = target.set_focus();
            }).is_err() { break; }
            thread::sleep(Duration::from_millis(150));
        }
    })?;
    Ok(())
}

pub(crate) fn request(action: &str) -> Result<serde_json::Value, String> {
    use std::os::unix::net::UnixDatagram;
    use std::sync::atomic::{AtomicU64, Ordering};
    static SEQUENCE: AtomicU64 = AtomicU64::new(0);
    let Some(dir) = env::var_os("NEXUS_FOUNDATION_SESSION_DIR") else {
        return Ok(serde_json::json!({"managed": false}));
    };
    let dir = PathBuf::from(dir);
    let name = format!("reply-{}-{}", std::process::id(), SEQUENCE.fetch_add(1, Ordering::Relaxed));
    let path = dir.join(name);
    let socket = UnixDatagram::bind(&path).map_err(|_| "Canal de sessão indisponível.")?;
    let exchange = || -> Result<serde_json::Value, String> {
        socket.set_read_timeout(Some(Duration::from_secs(4))).map_err(|_| "Supervisor indisponível.")?;
        socket.set_write_timeout(Some(Duration::from_secs(1))).map_err(|_| "Supervisor indisponível.")?;
        socket.connect(dir.join("control.sock")).map_err(|_| "Supervisor indisponível.")?;
        socket.send(action.as_bytes()).map_err(|_| "Falha ao solicitar ação.")?;
        let mut data = [0u8; 512];
        let length = socket.recv(&mut data).map_err(|_| "O supervisor não confirmou a operação.")?;
        let value: serde_json::Value = serde_json::from_slice(&data[..length]).map_err(|_| "Resposta inválida.")?;
        if value["ok"].as_bool() != Some(true) { return Err("Alteração da sessão recusada.".into()); }
        Ok(value)
    };
    let result = exchange();
    let _ = std::fs::remove_file(path);
    result
}
