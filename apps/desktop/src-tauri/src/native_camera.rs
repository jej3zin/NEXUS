use std::{
    sync::{Arc,Mutex,atomic::{AtomicBool,Ordering}},
    time::{Duration,Instant},
};
use tauri::{State,Webview,ipc::Response};

const WIDTH:usize=320;
const HEIGHT:usize=240;
const FRAME:usize=WIDTH*HEIGHT*3;
const LEASE:Duration=Duration::from_secs(4);
const MAX_SESSION:Duration=Duration::from_secs(120);

struct Job {
    id:String,
    cancel:AtomicBool,
    done:AtomicBool,
    last_poll:Mutex<Instant>,
    latest:Mutex<Option<Vec<u8>>>,
}
impl Job {
    fn new(id:String)->Self{
        Self{id,cancel:AtomicBool::new(false),done:AtomicBool::new(false),
            last_poll:Mutex::new(Instant::now()),latest:Mutex::new(None)}
    }
    fn stop(&self){
        self.cancel.store(true,Ordering::Release);
        if let Ok(mut frame)=self.latest.lock(){*frame=None;}
    }
    fn live(&self)->bool{
        !self.cancel.load(Ordering::Acquire)&&!self.done.load(Ordering::Acquire)&&
        self.last_poll.lock().is_ok_and(|last|last.elapsed()<LEASE)
    }
}
#[derive(Default)]
pub struct NativeCamera(Mutex<Option<Arc<Job>>>);
fn valid_session(id:&str)->bool{
    id.len()==36&&id.bytes().enumerate().all(|(i,b)|{
        if matches!(i,8|13|18|23){b==b'-'}else{b.is_ascii_hexdigit()}
    })
}
fn find(state:&NativeCamera,id:&str)->Result<Arc<Job>,String>{
    state.0.lock().map_err(|_|"Controle de câmera indisponível.".to_string())?
        .as_ref().filter(|job|job.id==id).cloned()
        .ok_or_else(||"Sessão de câmera encerrada.".into())
}

#[tauri::command]
pub async fn camera_native_start(webview:Webview,state:State<'_,NativeCamera>,session:String)->Result<(),String>{
    if webview.label()!="main"||!valid_session(&session){return Err("Sessão de câmera inválida.".into());}
    #[cfg(not(target_os="linux"))]
    {let _=(state,session);return Err("Prévia GStreamer disponível apenas no Linux.".into());}
    #[cfg(target_os="linux")]
    {
        // Fixed, tested device and pipeline: never accept shell strings or arbitrary paths.
        if !std::path::Path::new("/usr/bin/gst-launch-1.0").is_file()||
           !std::path::Path::new("/dev/video0").exists(){
            return Err("GStreamer ou /dev/video0 indisponível.".into());
        }
        let job=Arc::new(Job::new(session));
        {
            let mut slot=state.0.lock().map_err(|_|"Controle de câmera indisponível.")?;
            if slot.as_ref().is_some_and(|j|!j.done.load(Ordering::Acquire)){
                return Err("A captura anterior ainda está encerrando.".into());
            }
            *slot=Some(job.clone());
        }
        let authorization=match crate::guardian::authorize_local_input("camera.preview").await{
            Ok(value)=>value,
            Err(error)=>{job.stop();job.done.store(true,Ordering::Release);return Err(error);}
        };
        if job.cancel.load(Ordering::Acquire){
            job.done.store(true,Ordering::Release);return Err("Captura cancelada.".into());
        }
        if let Ok(mut last)=job.last_poll.lock(){*last=Instant::now();}
        let worker=job.clone();
        if std::thread::Builder::new().name("nexus-camera-preview".into()).spawn(move||{
            let _=capture(&worker);
            worker.stop();worker.done.store(true,Ordering::Release);
        }).is_err(){
            job.stop();job.done.store(true,Ordering::Release);
            return Err("Não foi possível iniciar a captura.".into());
        }
        tauri::async_runtime::spawn(async move{
            while !job.done.load(Ordering::Acquire){
                tokio::time::sleep(Duration::from_millis(500)).await;
                if !job.live()||!crate::guardian::local_input_still_authorized("camera.preview",&authorization).await{
                    job.stop();break;
                }
            }
        });
        Ok(())
    }
}

#[tauri::command]
pub fn camera_native_frame(webview:Webview,state:State<'_,NativeCamera>,session:String)->Result<Response,String>{
    if webview.label()!="main"{return Err("Janela de câmera inválida.".into());}
    let job=find(&state,&session)?;
    if !job.live(){job.stop();return Err("Captura encerrada ou autorização expirada.".into());}
    *job.last_poll.lock().map_err(|_|"Controle de câmera indisponível.")?=Instant::now();
    let mut latest=job.latest.lock().map_err(|_|"Prévia indisponível.")?;
    if job.cancel.load(Ordering::Acquire){return Err("Captura cancelada.".into());}
    Ok(Response::new(latest.take().unwrap_or_default()))
}

#[tauri::command]
pub fn camera_native_stop(webview:Webview,state:State<'_,NativeCamera>,session:String)->Result<(),String>{
    if webview.label()!="main"{return Err("Janela de câmera inválida.".into());}
    if let Ok(job)=find(&state,&session){job.stop();}
    Ok(())
}

#[cfg(target_os="linux")]
fn capture(job:&Job)->Result<(),()>{
    use std::{io::{Read,ErrorKind},os::fd::AsRawFd,process::{Child,Command,Stdio}};
    // The child is always reaped on normal return, errors or unwinding.
    struct Process(Child);
    impl Drop for Process{
        fn drop(&mut self){let _=self.0.kill();let _=self.0.wait();}
    }
    if !job.live(){return Err(());}
    let mut process=Process(Command::new("/usr/bin/gst-launch-1.0")
        .args(["-q","v4l2src","device=/dev/video0","!",
            "image/jpeg,width=640,height=480,framerate=30/1","!",
            "jpegdec","!","videorate","drop-only=true","!",
            "video/x-raw,framerate=5/1","!","videoscale","!","videoconvert","!",
            "video/x-raw,format=RGB,width=320,height=240","!","fdsink","fd=1","sync=false"])
        .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().map_err(|_|())?);
    let mut stdout=process.0.stdout.take().ok_or(())?;
    let fd=stdout.as_raw_fd();
    // Nonblocking pipe ensures revocation/expiry can stop a stalled source.
    let flags=unsafe{libc::fcntl(fd,libc::F_GETFL)};
    if flags<0||unsafe{libc::fcntl(fd,libc::F_SETFL,flags|libc::O_NONBLOCK)}<0{return Err(());}
    let start=Instant::now();
    let mut frame=vec![0u8;FRAME];
    let mut filled=0;
    while job.live()&&start.elapsed()<MAX_SESSION{
        match stdout.read(&mut frame[filled..]){
            Ok(0)=>return Err(()),
            Ok(n)=>{
                filled+=n;
                if filled==FRAME{
                    let mut latest=job.latest.lock().map_err(|_|())?;
                    if job.cancel.load(Ordering::Acquire){return Ok(());}
                    // A single latest frame, not a growing queue; no disk writes.
                    *latest=Some(frame.clone());filled=0;
                }
            }
            Err(e) if e.kind()==ErrorKind::WouldBlock||e.kind()==ErrorKind::Interrupted=>{
                std::thread::sleep(Duration::from_millis(15));
            }
            Err(_)=>return Err(()),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn session_is_bounded_and_stop_discards_pending_frame(){
        assert!(valid_session("12345678-1234-1234-1234-123456789abc"));
        assert!(!valid_session("../../dev/video0"));
        assert_eq!(FRAME,230400);
        let job=Job::new("test".into());
        assert!(job.live());
        *job.latest.lock().unwrap()=Some(vec![0;FRAME]);
        job.stop();
        assert!(!job.live());
        assert!(job.latest.lock().unwrap().is_none());
        let expired=Job::new("expired".into());
        *expired.last_poll.lock().unwrap()=Instant::now()-LEASE;
        assert!(!expired.live());
    }
}
