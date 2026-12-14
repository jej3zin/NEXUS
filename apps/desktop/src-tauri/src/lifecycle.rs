//! Coordinate an explicit main-window close only in the provisioned desktop unit.
//! No command supplied by the WebView, no Guardian resume, no changes to trusted units.
use std::{sync::atomic::{AtomicBool,Ordering},process::{Command,Stdio},time::{Duration,Instant}};
use tauri::{Emitter,Window,WindowEvent};

static CLOSING:AtomicBool=AtomicBool::new(false);
const STOP_ARGS:[&str;5]=["--user","--no-block","stop","nexus-managed-desktop.service","nexus-managed-backend.service"];

fn managed_context(release:&str,cgroup:&str)->bool{
    release.len()==40&&release.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))
        &&cgroup.lines().any(|line|line.strip_prefix("0::/").is_some_and(|path|
            path.split('/').last()==Some("nexus-managed-desktop.service")))
}

pub fn in_managed_unit() -> bool {
    let release = std::env::var("NEXUS_MANAGED_RELEASE").unwrap_or_default();
    let cgroup = std::fs::read_to_string("/proc/self/cgroup").unwrap_or_default();
    managed_context(&release, &cgroup)
}

fn queue_stop()->std::io::Result<()>{
    let mut child=Command::new("/usr/bin/systemctl").args(STOP_ARGS)
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn()?;
    let deadline=Instant::now()+Duration::from_secs(3);
    loop{
        match child.try_wait(){
            Ok(Some(status)) if status.success()=>return Ok(()),
            Ok(Some(_))=>return Err(std::io::Error::other("systemd stop request failed")),
            Ok(None) if Instant::now()<deadline=>std::thread::sleep(Duration::from_millis(50)),
            result=>{
                let _=child.kill();let _=child.wait();
                return Err(result.err().unwrap_or_else(||std::io::Error::new(std::io::ErrorKind::TimedOut,"systemd stop request unconfirmed")));
            }
        }
    }
}

fn report_failure(window:&Window){
    CLOSING.store(false,Ordering::Release);
    eprintln!("NEXUS managed close unconfirmed; use trusted managed_services.py stop");
    let _=window.emit("nexus-managed-close-error","Encerramento coordenado não confirmado. Use o controlador local para parar os dois serviços.");
}

pub fn handle(window:&Window,event:&WindowEvent){
    if window.label()!="main"{return;}
    let WindowEvent::CloseRequested{api,..}=event else{return;};
    let release=std::env::var("NEXUS_MANAGED_RELEASE").unwrap_or_default();
    let cgroup=std::fs::read_to_string("/proc/self/cgroup").unwrap_or_default();
    if !managed_context(&release,&cgroup){return;}
    api.prevent_close();
    if CLOSING.swap(true,Ordering::AcqRel){return;}
    let reporter=window.clone();
    if std::thread::Builder::new().name("nexus-managed-close".into()).spawn(move||{
        if queue_stop().is_ok(){
            // systemd owns process/cgroup cleanup. If the job fails to stop this
            // process, report the unconfirmed state rather than claiming success.
            std::thread::sleep(Duration::from_secs(35));
        }
        report_failure(&reporter);
    }).is_err(){report_failure(window);}
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn only_exact_managed_desktop_context_can_request_fixed_stop(){
        let sha="a".repeat(40);
        assert!(managed_context(&sha,"0::/user.slice/user-1000.slice/user@1000.service/app.slice/nexus-managed-desktop.service\n"));
        for group in ["0::/nexus-managed-backend.service","0::/validation.service","0::/nexus-managed-desktop.service/child","1:cpu:/nexus-managed-desktop.service",""]{
            assert!(!managed_context(&sha,group));
        }
        assert!(!managed_context("unknown","0::/nexus-managed-desktop.service"));
        assert_eq!(STOP_ARGS,["--user","--no-block","stop","nexus-managed-desktop.service","nexus-managed-backend.service"]);
    }
}
