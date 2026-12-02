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
