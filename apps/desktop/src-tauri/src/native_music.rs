//! Bounded local MP3 pilot. No filesystem paths or executable arguments from the UI.
use std::{sync::{Arc,Mutex,atomic::{AtomicBool,AtomicU8,Ordering}},time::{Duration,Instant}};
use tauri::{State,Webview,ipc::{Request,InvokeBody}};
const MAX_BYTES:usize=16*1024*1024;
const LEASE:Duration=Duration::from_secs(15);
const MAX_PLAY:Duration=Duration::from_secs(3600);
const STARTING:u8=0;
const PLAYING:u8=1;
const ENDED:u8=2;
const FAILED:u8=3;
const STOPPED:u8=4;
struct Job {
    session:String,
    status:AtomicU8,
    cancel:AtomicBool,
    heartbeat:Mutex<Instant>,
}
impl Job{
    fn new(session:String)->Self{
        Self{session,status:AtomicU8::new(STARTING),cancel:AtomicBool::new(false),heartbeat:Mutex::new(Instant::now())}
    }
    fn live(&self)->bool{
        !self.cancel.load(Ordering::Acquire)&&self.heartbeat.lock().is_ok_and(|t|t.elapsed()<LEASE)
    }
    fn terminal(&self)->bool{self.status.load(Ordering::Acquire)>=ENDED}
}
#[derive(Default)]
pub struct NativeMusic(Mutex<Option<Arc<Job>>>);
fn valid_session(id:&str)->bool{
    id.len()==36&&id.bytes().enumerate().all(|(i,b)|if matches!(i,8|13|18|23){b==b'-'}else{b.is_ascii_hexdigit()})
}
fn valid_input(data:&[u8],volume:u32)->bool{
    (4..=MAX_BYTES).contains(&data.len())&&volume<=100&&
        (data.starts_with(b"ID3")||(data[0]==0xff&&data[1]&0xe0==0xe0))
}
fn find(state:&NativeMusic,session:&str)->Result<Arc<Job>,String>{
    state.0.lock().map_err(|_|"Controle de música indisponível.".to_string())?
        .as_ref().filter(|job|job.session==session).cloned().ok_or_else(||"Sessão de música encerrada.".into())
}
async fn guardian_running()->bool{
    crate::guardian::backend_guardian("status".into(),None,None,None).await
        .is_ok_and(|value|value.get("stopped").and_then(serde_json::Value::as_bool)==Some(false))
}
#[tauri::command]
pub fn music_native_start(webview:Webview,state:State<'_,NativeMusic>,request:Request<'_>)->Result<(),String>{
    if webview.label()!="main"{return Err("Janela inválida.".into());}
    #[cfg(not(target_os="linux"))]
    {let _=(state,request);return Err("Reprodução nativa disponível apenas no Linux.".into());}
    #[cfg(target_os="linux")]
    {
        let session=request.headers().get("x-nexus-session").and_then(|h|h.to_str().ok()).filter(|s|valid_session(s)).ok_or("Sessão inválida.")?;
        let volume=request.headers().get("x-nexus-volume").and_then(|h|h.to_str().ok()).and_then(|s|s.parse::<u32>().ok()).ok_or("Volume inválido.")?;
        let InvokeBody::Raw(data)=request.body() else{return Err("Corpo binário obrigatório.".into());};
        if !valid_input(data,volume){return Err("O modo nativo aceita somente MP3 de até 16 MiB.".into());}
        if !std::path::Path::new("/usr/bin/gst-launch-1.0").is_file(){return Err("GStreamer indisponível.".into());}
        let job=Arc::new(Job::new(session.to_owned()));
        {
            let mut slot=state.0.lock().map_err(|_|"Controle de música indisponível.")?;
            if slot.as_ref().is_some_and(|j|!j.terminal()){return Err("A reprodução anterior ainda está encerrando.".into());}
            *slot=Some(job.clone());
        }
        let data=data.to_vec();
        tauri::async_runtime::spawn(async move{
            if !job.live()||!guardian_running().await||!job.live(){
                job.status.store(STOPPED,Ordering::Release);return;
            }
            let worker=job.clone();
            if std::thread::Builder::new().name("nexus-music-native".into()).spawn(move||{
                let result=play(&worker,data,volume);
                worker.status.store(result,Ordering::Release);
            }).is_err(){
                job.status.store(FAILED,Ordering::Release);return;
            }
            while !job.terminal(){
                tokio::time::sleep(Duration::from_millis(500)).await;
                if !job.live()||!guardian_running().await{
                    job.cancel.store(true,Ordering::Release);break;
                }
            }
        });
        Ok(())
    }
}
#[tauri::command]
pub fn music_native_status(webview:Webview,state:State<'_,NativeMusic>,session:String)->Result<&'static str,String>{
    if webview.label()!="main"{return Err("Janela inválida.".into());}
    let job=find(&state,&session)?;
    if !job.terminal(){
        if !job.live(){job.cancel.store(true,Ordering::Release);}
        else{*job.heartbeat.lock().map_err(|_|"Controle de música indisponível.")?=Instant::now();}
    }
    Ok(match job.status.load(Ordering::Acquire){STARTING=>"starting",PLAYING=>"playing",ENDED=>"ended",STOPPED=>"stopped",_=>"failed"})
}
#[tauri::command]
pub async fn music_native_stop(webview:Webview,state:State<'_,NativeMusic>,session:String)->Result<(),String>{
    if webview.label()!="main"{return Err("Janela inválida.".into());}
    if let Ok(job)=find(&state,&session){
        job.cancel.store(true,Ordering::Release);
        for _ in 0..30{
            if job.terminal(){return Ok(());}
            tokio::time::sleep(Duration::from_millis(100)).await;
        }
        return Err("Aguardando encerramento do motor nativo.".into());
    }
    Ok(())
}
#[cfg(target_os="linux")]
fn play(job:&Job,data:Vec<u8>,volume:u32)->u8{
    use std::{fs::File,io::{Write,Seek,SeekFrom},os::fd::FromRawFd,process::{Child,Command,Stdio},os::unix::process::CommandExt};
    struct Process(Child);
    impl Drop for Process{fn drop(&mut self){let _=self.0.kill();let _=self.0.wait();}}
    if !job.live(){return STOPPED;}
    // Anonymous memory-backed file: no track copy on persistent storage.
    let fd=unsafe{libc::memfd_create(c"nexus-local-mp3".as_ptr(),libc::MFD_CLOEXEC|libc::MFD_ALLOW_SEALING)};
    if fd<0{return FAILED;}
    let mut input=unsafe{File::from_raw_fd(fd)};
    if input.write_all(&data).is_err()||input.seek(SeekFrom::Start(0)).is_err(){return FAILED;}
    drop(data);
    if unsafe{libc::fcntl(fd,libc::F_ADD_SEALS,libc::F_SEAL_WRITE|libc::F_SEAL_GROW|libc::F_SEAL_SHRINK|libc::F_SEAL_SEAL)}<0{return FAILED;}
    if !job.live(){return STOPPED;}
    let level=format!("volume={:.2}",volume as f64/100.0);
    // Fixed parser/decoder and audio sink, no URI, playlist, shell, video or network source.
    let mut command=Command::new("/usr/bin/gst-launch-1.0");
    command.args(["-q","fdsrc","fd=0","!","mpegaudioparse","!","avdec_mp3","!","audioconvert","!","audioresample","!","volume",&level,"!","autoaudiosink"])
        .stdin(Stdio::from(input)).stdout(Stdio::null()).stderr(Stdio::null());
    let parent=std::process::id() as libc::pid_t;
    unsafe{command.pre_exec(move||{
        if libc::prctl(libc::PR_SET_PDEATHSIG,libc::SIGKILL)!=0||libc::getppid()!=parent{
            return Err(std::io::Error::other("Parent exited"));
        }
        Ok(())
    });}
    let Ok(child)=command.spawn() else{return FAILED;};
    let mut child=Process(child);
    job.status.store(PLAYING,Ordering::Release);
    let started=Instant::now();
    loop{
        if !job.live()||started.elapsed()>=MAX_PLAY{return STOPPED;}
        match child.0.try_wait(){
            Ok(Some(status))=>return if status.success(){ENDED}else{FAILED},
            Ok(None)=>std::thread::sleep(Duration::from_millis(100)),
            Err(_)=>return FAILED,
        }
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn bounds_input_and_expires_lease(){
        assert!(valid_input(b"ID3x",65));
        assert!(valid_input(&[0xff,0xfb,0,0],100));
        assert!(!valid_input(b"file:///tmp/a.mp3",65));
        assert!(!valid_input(b"ID3x",101));
        assert!(!valid_input(&[0xff],50));
        assert!(!valid_input(&vec![0;MAX_BYTES+1],50));
        assert!(!valid_session("../track"));
        assert!(valid_session("12345678-1234-1234-1234-123456789abc"));
        let job=Job::new("test".into());
        assert!(job.live());assert!(!job.terminal());
        *job.heartbeat.lock().unwrap()=Instant::now()-LEASE;
        assert!(!job.live());
        job.status.store(STOPPED,Ordering::Release);
        assert!(job.terminal());
    }
}
