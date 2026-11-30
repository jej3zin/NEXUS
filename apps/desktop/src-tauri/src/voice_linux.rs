use std::{
    fs::{self, DirBuilder, File},
    io::{Read, Write},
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

pub fn can_speak() -> bool {
    program("espeak-ng").is_some()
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

pub fn dictate(
    language: &str,
    input: Option<&str>,
    control: &AtomicU8,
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
    wait(child, control, Duration::from_secs(17), true)?;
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
) -> Result<(), &'static str> {
    let program = program("espeak-ng").ok_or("Instale eSpeak NG para reproduzir voz local.")?;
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
    let mut child = Command::new(program)
        .args([
            "-v",
            voice,
            "-s",
            speed,
            "-a",
            &volume.to_string(),
            "--stdin",
        ])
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
    wait(child, control, Duration::from_secs(90), false)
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
