use std::{
    fs::{self, DirBuilder, File},
    io::{Read, Write, Seek, SeekFrom},
    os::unix::fs::DirBuilderExt,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::atomic::{AtomicU64, AtomicU8, Ordering::Relaxed},
    thread,
    time::{Duration, Instant},
};

pub const FINISH: u8 = 1;
pub const CANCEL: u8 = 2;
const SAMPLE_RATE: u32 = 16_000;
const SECONDS: u32 = 15;
const MAX_PCM: usize = (SAMPLE_RATE * 2 * SECONDS) as usize;
static SEQUENCE: AtomicU64 = AtomicU64::new(0);

fn program(name: &str) -> Option<PathBuf> {
    ["/usr/bin", "/usr/local/bin"]
        .iter()
        .map(|base| Path::new(base).join(name))
        .find(|path| path.is_file())
}

fn model() -> Option<PathBuf> {
    std::env::var_os("NEXUS_WHISPER_MODEL")
        .map(PathBuf::from)
        .filter(|path| path.is_absolute() && path.is_file())
}

fn parse_capture_inputs(pcm: &str) -> Vec<(String, String)> {
    pcm.lines()
        .filter_map(|line| {
            let (address, remainder) = line.split_once(':')?;
            let mut fields = remainder.split(':');
            let name = fields.next()?.trim();
            if !fields.any(|field| field.trim_start().starts_with("capture ")) {
                return None;
            }
            let (card, device) = address.trim().split_once('-')?;
            let (card, device) = (card.parse::<u16>().ok()?, device.parse::<u16>().ok()?);
            let label: String = name.chars().take(80).collect();
            Some((
                format!("plughw:{card},{device}"),
                format!("{label} ({card},{device})"),
            ))
        })
        .take(32)
        .collect()
}

pub fn capture_inputs() -> Vec<(String, String)> {
    fs::read_to_string("/proc/asound/pcm")
        .map(|pcm| parse_capture_inputs(&pcm))
        .unwrap_or_default()
}

pub fn dictation_missing() -> Vec<&'static str> {
    let mut missing = Vec::new();
    if program("arecord").is_none() {
        missing.push("arecord (alsa-utils)");
    }
    if program("whisper-cli").is_none() {
        missing.push("whisper-cli (whisper-cpp)");
    }
    if model().is_none() {
        missing.push("NEXUS_WHISPER_MODEL com caminho absoluto para um arquivo existente");
    }
    missing
}

// Only the local operator's explicit configuration can select Piper. No
// model download, shell command, or remote synthesis occurs in this path.
fn piper_model(voice: &str) -> Option<(PathBuf, PathBuf)> {
    let key = match voice {
        "pt-BR+f3" => "NEXUS_PIPER_ANA_MODEL",
        "pt-BR+m3" => "NEXUS_PIPER_ARTHUR_MODEL",
        "pt-BR" => "NEXUS_PIPER_PT_MODEL",
        _ => return None,
    };
    let bin=std::env::var_os("NEXUS_PIPER_BIN").map(PathBuf::from)?;
    let model=std::env::var_os(key).map(PathBuf::from)?;
    if !bin.is_absolute() || !bin.is_file() || !model.is_absolute() ||
       model.extension().and_then(|v|v.to_str())!=Some("onnx") ||
       !model.is_file() || !model.with_extension("onnx.json").is_file() {
        return None;
    }
    Some((bin,model))
}

pub fn neural_voices() -> Vec<&'static str> {
    ["pt-BR","pt-BR+f3","pt-BR+m3"].into_iter().filter(|voice|piper_model(voice).is_some()).collect()
}

pub fn can_speak() -> bool {
    program("aplay").is_some() && (program("espeak-ng").is_some() || !neural_voices().is_empty())
}

struct RecordingDir(PathBuf);

impl RecordingDir {
    fn create() -> Result<Self, &'static str> {
        loop {
            let sequence = SEQUENCE.fetch_add(1, Relaxed);
            let path =
                std::env::temp_dir().join(format!("nexus-voice-{}-{sequence}", std::process::id()));
            match DirBuilder::new().mode(0o700).create(&path) {
                Ok(()) => return Ok(Self(path)),
                Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(_) => return Err("Não foi possível criar o espaço temporário de voz."),
            }
        }
    }
}

impl Drop for RecordingDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn terminate(child: &mut Child) {
    let _ = child.kill();
    let _ = child.wait();
}

fn wait(
    mut child: Child,
    control: &AtomicU8,
    duration: Duration,
    can_finish: bool,
) -> Result<(), &'static str> {
    let deadline = Instant::now() + duration;
    loop {
        let signal = control.load(Relaxed);
        if signal == CANCEL || (can_finish && signal == FINISH) {
            terminate(&mut child);
            return if signal == CANCEL {
                Err("Operação de voz cancelada.")
            } else {
                Ok(())
            };
        }
        match child.try_wait() {
            Ok(Some(status)) if status.success() => return Ok(()),
            Ok(Some(_)) => return Err("O mecanismo local de voz falhou."),
            Ok(None) if Instant::now() < deadline => thread::sleep(Duration::from_millis(35)),
            _ => {
                terminate(&mut child);
                return Err("O mecanismo local de voz não respondeu a tempo.");
            }
        }
    }
}

fn wav_header(length: u32) -> Vec<u8> {
    let mut header = b"RIFF".to_vec();
    header.extend_from_slice(&(36 + length).to_le_bytes());
    header.extend_from_slice(b"WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00");
    header.extend_from_slice(&SAMPLE_RATE.to_le_bytes());
    header.extend_from_slice(&(SAMPLE_RATE * 2).to_le_bytes());
    header.extend_from_slice(b"\x02\x00\x10\x00data");
    header.extend_from_slice(&length.to_le_bytes());
    header
}

fn rms(pcm: &[u8]) -> f64 {
    let count=pcm.len()/2;
    if count==0 {return 0.0;}
    (pcm.chunks_exact(2).map(|b|{let x=i16::from_le_bytes([b[0],b[1]]) as f64/32768.0;x*x}).sum::<f64>()/count as f64).sqrt()
}
fn tail_level(path:&Path)->Option<f64>{
    let mut file=File::open(path).ok()?;let len=file.metadata().ok()?.len() & !1;
    let count=len.min(3200);file.seek(SeekFrom::Start(len-count)).ok()?;
    let mut pcm=vec![0;count as usize];file.read_exact(&mut pcm).ok()?;Some(rms(&pcm))
}

pub fn dictate(
    language: &str,
    input: Option<&str>,
    control: &AtomicU8,
    emit: impl Fn(serde_json::Value),
) -> Result<String, &'static str> {
    let language = match language {
        "pt-BR" => "pt",
        "en-US" => "en",
        "es-ES" => "es",
        _ => return Err("Idioma de ditado inválido."),
    };
    let input = input.unwrap_or("default");
    if input != "default" && !capture_inputs().iter().any(|(id, _)| id == input) {
        return Err("O microfone selecionado não está mais disponível.");
    }
    let recorder = program("arecord").ok_or("Instale alsa-utils para usar o microfone.")?;
    let whisper =
        program("whisper-cli").ok_or("Instale whisper-cli para transcrever localmente.")?;
    let model =
        model().ok_or("Configure NEXUS_WHISPER_MODEL com o caminho absoluto do modelo local.")?;
    let working = RecordingDir::create()?;
    let audio = working.0.join("audio.pcm");
    let wave = working.0.join("audio.wav");
    let output = working.0.join("transcript");
    let child = Command::new(recorder)
        .args([
            "-q",
            "-D",
            input,
            "-t",
            "raw",
            "-f",
            "S16_LE",
            "-r",
            "16000",
            "-c",
            "1",
            "-d",
            &SECONDS.to_string(),
        ])
        .arg(&audio)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| "Não foi possível abrir o microfone local.")?;
    let mut child=child;
    let started=Instant::now();
    let mut partial: Option<Child>=None;
    let mut attempted=false;
    let partial_wave=working.0.join("partial.wav");
    let partial_output=working.0.join("partial");
    let capture_result=loop {
        let signal=control.load(Relaxed);
        if signal==CANCEL || signal==FINISH {
            terminate(&mut child);
            break if signal==CANCEL {Err("Operação de voz cancelada.")} else {Ok(())};
        }
        match child.try_wait(){
            Ok(Some(status))=>break if status.success(){Ok(())}else{Err("Captura local falhou.")},
            Ok(None) if started.elapsed()<Duration::from_secs(17)=>{},
            _=>{terminate(&mut child);break Err("Captura local excedeu o tempo.");}
        }
        if let Some(level)=tail_level(&audio){emit(serde_json::json!({"level":level,"phase":"capture"}));}
        if !attempted && started.elapsed()>=Duration::from_secs(5){
            attempted=true;
            if let Ok(bytes)=fs::read(&audio){
                let len=bytes.len().min(MAX_PCM)&!1;
                if len>=SAMPLE_RATE as usize*4 {
                    if File::create(&partial_wave).and_then(|mut f|{f.write_all(&wav_header(len as u32))?;f.write_all(&bytes[..len])}).is_ok(){
                        partial=Command::new(&whisper).arg("-m").arg(&model).arg("-f").arg(&partial_wave)
                            .args(["-l",language,"-t","1","--no-gpu","-otxt","-of"]).arg(&partial_output)
                            .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().ok();
                    }
                }
            }
        }
        if let Some(worker)=partial.as_mut(){
            if let Ok(Some(status))=worker.try_wait(){
                if status.success(){let mut bytes=Vec::new();if File::open(partial_output.with_extension("txt")).and_then(|f|f.take(16001).read_to_end(&mut bytes)).is_ok()&&bytes.len()<=16000{emit(serde_json::json!({"partial":String::from_utf8_lossy(&bytes).trim().chars().take(4000).collect::<String>()}));}}
                partial=None;
            }
        }
        thread::sleep(Duration::from_millis(100));
    };
    if let Some(mut worker)=partial{terminate(&mut worker);}
    emit(serde_json::json!({"level":0.0,"phase":"transcribe"}));
    capture_result?;
    if control.load(Relaxed) == CANCEL {
        return Err("Operação de voz cancelada.");
    }

    let mut pcm = Vec::new();
    File::open(&audio)
        .and_then(|file| file.take(MAX_PCM as u64 + 1).read_to_end(&mut pcm))
        .map_err(|_| "Nenhum áudio capturado.")?;
    if pcm.len() > MAX_PCM {
        return Err("Limite de áudio excedido.");
    }
    pcm.truncate(pcm.len() & !1);
    if pcm.len() < SAMPLE_RATE as usize / 5 {
        return Err("Captura curta demais. Fale e tente novamente.");
    }
    File::create(&wave)
        .and_then(|mut file| {
            file.write_all(&wav_header(pcm.len() as u32))?;
            file.write_all(&pcm)
        })
        .map_err(|_| "Não foi possível preparar o áudio local.")?;

    let child = Command::new(whisper)
        .arg("-m")
        .arg(model)
        .arg("-f")
        .arg(wave)
        .args(["-l", language, "-t", "2", "--no-gpu", "-otxt", "-of"])
        .arg(&output)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| "Não foi possível iniciar o reconhecimento local.")?;
    wait(child, control, Duration::from_secs(120), false)?;
    let mut bytes = Vec::new();
    File::open(output.with_extension("txt"))
        .and_then(|file| file.take(16_001).read_to_end(&mut bytes))
        .map_err(|_| "Nenhuma fala reconhecida.")?;
    if bytes.len() > 16_000 {
        return Err("Limite de transcrição excedido.");
    }
    let transcript: String = String::from_utf8_lossy(&bytes)
        .trim()
        .chars()
        .take(4000)
        .collect();
    if transcript.is_empty() {
        Err("Nenhuma fala reconhecida.")
    } else {
        Ok(transcript)
    }
}

pub fn speak(
    voice: &str,
    rate: u32,
    volume: u32,
    text: &str,
    control: &AtomicU8,
    emit: impl Fn(serde_json::Value),
) -> Result<(), &'static str> {
    let neural = piper_model(voice);
    let player=program("aplay").ok_or("Instale alsa-utils para reproduzir voz local.")?;
    let working=RecordingDir::create()?;
    let wave=working.0.join("speech.wav");
    let voice = match voice {
        "pt-BR" => "pt-br",
        "en-US" => "en-us",
        "es" => "es",
        "pt-BR+f3" => "pt-br+f3",
        "pt-BR+m3" => "pt-br+m3",
        _ => return Err("Voz local inválida."),
    };
    let speed = match rate {
        80 => "140",
        100 => "175",
        120 => "210",
        _ => return Err("Velocidade inválida."),
    };
    if volume > 100 {
        return Err("Volume inválido.");
    }
    if text.trim().is_empty() || text.chars().count() > 500 {
        return Err("A reprodução aceita entre 1 e 500 caracteres.");
    }
    if control.load(Relaxed)==CANCEL{return Err("Operação de voz cancelada.");}
    let mut command = if let Some((bin,model)) = neural.as_ref() {
        let mut cmd=Command::new(bin);
        cmd.arg("-m").arg(model).arg("-f").arg(&wave)
            .arg("--length-scale").arg(format!("{:.3}",100.0/rate as f64))
            .arg("--volume").arg(format!("{:.2}",volume as f64/100.0));
        cmd
    } else {
        let synth=program("espeak-ng").ok_or("Configure Piper ou instale eSpeak NG para esta voz.")?;
        let mut cmd=Command::new(synth);
        cmd.args(["-v",voice,"-s",speed,"-a",&volume.to_string(),"--stdin","-w"]).arg(&wave);
        cmd
    };
    let mut child = command
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| "Não foi possível iniciar a voz local.")?;
    if child
        .stdin
        .take()
        .and_then(|mut input| input.write_all(text.as_bytes()).ok())
        .is_none()
    {
        terminate(&mut child);
        return Err("Não foi possível enviar texto ao sintetizador local.");
    }
    wait(child, control, Duration::from_secs(if neural.is_some(){60}else{20}), false)?;
    let mut bytes=Vec::new();
    File::open(&wave).and_then(|f|f.take(8_000_001).read_to_end(&mut bytes)).map_err(|_|"Áudio sintetizado indisponível.")?;
    if bytes.len()>8_000_000 || bytes.len()<44 || &bytes[..4]!=b"RIFF" || &bytes[8..12]!=b"WAVE" {return Err("Áudio sintetizado inválido.");}
    let mut offset=12usize;let mut sample_rate=0usize;let mut pcm=None;
    while offset+8<=bytes.len(){
        let len=u32::from_le_bytes(bytes[offset+4..offset+8].try_into().unwrap()) as usize;
        let start=offset+8;let end=start.saturating_add(len);if end>bytes.len(){return Err("Áudio sintetizado inválido.");}
        if &bytes[offset..offset+4]==b"fmt " && len>=16 {
            let fmt=&bytes[start..end];if &fmt[..4]!=b"\x01\x00\x01\x00"||&fmt[14..16]!=b"\x10\x00"{return Err("Formato de voz não suportado.");}
            sample_rate=u32::from_le_bytes(fmt[4..8].try_into().unwrap()) as usize;
        } else if &bytes[offset..offset+4]==b"data" {pcm=Some(&bytes[start..end]);}
        offset=end+(len&1);
    }
    let pcm=pcm.ok_or("Áudio sintetizado sem amostras.")?;
    if !(8000..=48000).contains(&sample_rate){return Err("Frequência de áudio inválida.");}
    if control.load(Relaxed)==CANCEL{return Err("Operação de voz cancelada.");}
    let mut child=Command::new(player).arg("-q").arg(&wave).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().map_err(|_|"Reprodução local indisponível.")?;
    let start=Instant::now();
    let result=loop{
        if control.load(Relaxed)==CANCEL{terminate(&mut child);break Err("Operação de voz cancelada.");}
        match child.try_wait(){
            Ok(Some(status))=>break if status.success(){Ok(())}else{Err("Reprodução local falhou.")},
            Ok(None) if start.elapsed()<Duration::from_secs(90)=>{},
            _=>{terminate(&mut child);break Err("Reprodução local excedeu o tempo.");}
        }
        let from=((start.elapsed().as_secs_f64()*sample_rate as f64) as usize).saturating_mul(2).min(pcm.len());
        let end=from.saturating_add(sample_rate/10*2).min(pcm.len());
        emit(serde_json::json!({"level":rms(&pcm[from..end]),"phase":"playback"}));
        thread::sleep(Duration::from_millis(100));
    };
    emit(serde_json::json!({"level":0.0,"phase":"done"}));
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cancels_child_and_drops_private_audio_directory() {
        use std::os::unix::fs::PermissionsExt;

        let directory = RecordingDir::create().unwrap();
        let path = directory.0.clone();
        assert_eq!(
            fs::metadata(&path).unwrap().permissions().mode() & 0o777,
            0o700
        );
        fs::write(path.join("audio.pcm"), b"test").unwrap();
        let child = Command::new("/bin/sleep").arg("60").spawn().unwrap();
        assert_eq!(
            wait(child, &AtomicU8::new(CANCEL), Duration::from_secs(2), false),
            Err("Operação de voz cancelada.")
        );
        drop(directory);
        assert!(!path.exists());
    }

    #[test]
    fn lists_only_capture_devices_with_numeric_addresses() {
        let inputs = parse_capture_inputs(
            "00-00: Speakers : playback 1
01-02: USB Mic : playback 1 : capture 1
invalid: Other : capture 1
",
        );
        assert_eq!(inputs, vec![("plughw:1,2".into(), "USB Mic (1,2)".into())]);
    }

    #[test]
    fn records_mono_pcm_at_whispers_sample_rate() {
        let header = wav_header(MAX_PCM as u32);
        assert_eq!(header.len(), 44);
        assert_eq!(&header[8..12], b"WAVE");
        assert_eq!(&header[24..28], &16_000u32.to_le_bytes());
        assert_eq!(&header[40..44], &(MAX_PCM as u32).to_le_bytes());
    }
}
