use serde_json::{json, Value};
use std::time::Duration;
use tokio::time::{timeout_at, Instant};

const FLUSH_INTERVAL: Duration = Duration::from_millis(75);
const MAX_PENDING_TEXT: usize = 8 * 1024;
const MAX_LINE_BYTES: usize = 1024 * 1024;

fn flush(
    text: &mut String,
    send: &mut impl FnMut(Value) -> Result<(), String>,
) -> Result<(), String> {
    if !text.is_empty() {
        send(json!({"content": std::mem::take(text), "done": false}))?;
    }
    Ok(())
}

pub async fn forward(
    mut response: reqwest::Response,
    mut send: impl FnMut(Value) -> Result<(), String>,
) -> Result<(), String> {
    let mut buffer = Vec::new();
    let mut text = String::new();
    let mut deadline = Instant::now();
    loop {
        let next = if text.is_empty() {
            response.chunk().await
        } else {
            match timeout_at(deadline, response.chunk()).await {
                Ok(result) => result,
                Err(_) => {
                    flush(&mut text, &mut send)?;
                    continue;
                }
            }
        };
        let bytes = match next {
            Ok(Some(bytes)) => bytes,
            Ok(None) => {
                flush(&mut text, &mut send)?;
                return Err("Incomplete stream".into());
            }
            Err(_) => {
                flush(&mut text, &mut send)?;
                return Err("Stream interrupted".into());
            }
        };
        buffer.extend_from_slice(&bytes);
        if buffer.len() > MAX_LINE_BYTES {
            flush(&mut text, &mut send)?;
            return Err("Response too large".into());
        }
        while let Some(end) = buffer.iter().position(|&byte| byte == b'\n') {
            let line: Vec<_> = buffer.drain(..=end).collect();
            let item: Value = match serde_json::from_slice(&line) {
                Ok(item) => item,
                Err(_) => {
                    flush(&mut text, &mut send)?;
                    return Err("Invalid stream".into());
                }
            };
            let done = item.get("done").and_then(Value::as_bool) == Some(true);
            let only_text = item.as_object().is_some_and(|object| {
                object.len() == 2 && object.get("done") == Some(&Value::Bool(false))
            });
            if let Some(content) = item
                .get("content")
                .and_then(Value::as_str)
                .filter(|_| only_text)
            {
                if text.is_empty() {
                    deadline = Instant::now() + FLUSH_INTERVAL;
                }
                text.push_str(content);
                if text.len() >= MAX_PENDING_TEXT || Instant::now() >= deadline {
                    flush(&mut text, &mut send)?;
                }
            } else {
                flush(&mut text, &mut send)?;
                send(item)?;
                if done {
                    return Ok(());
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::forward;
    use std::{
        io::{Read, Write},
        net::TcpListener,
        thread,
        time::{Duration, Instant},
    };

    #[test]
    fn batches_fragments_and_flushes_before_pause_and_metadata() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let send = thread::spawn(move || {
            let (mut conn, _) = listener.accept().unwrap();
            conn.read(&mut [0; 4096]).unwrap();
            conn.write_all(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n")
                .unwrap();
            let mut write = |data: &str| {
                write!(conn, "{:x}\r\n{}\r\n", data.len(), data).unwrap();
                conn.flush().unwrap();
            };
            for _ in 0..100 {
                write("{\"content\":\"x\",\"done\":false}\n");
            }
            thread::sleep(Duration::from_millis(450));
            write("{\"memory_excerpts\":[],\"done\":false}\n");
            write("{\"content\":\"end\",\"done\":true}\n");
            conn.write_all(b"0\r\n\r\n").unwrap();
        });
        let runtime = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap();
        runtime.block_on(async {
            let response = reqwest::Client::builder()
                .no_proxy()
                .build()
                .unwrap()
                .get(format!("http://{addr}"))
                .send()
                .await
                .unwrap();
            let before = Instant::now();
            let mut output = Vec::new();
            forward(response, |value| {
                output.push((before.elapsed(), value));
                Ok(())
            })
            .await
            .unwrap();
            assert!(output.len() < 15, "{output:?}");
            assert!(output[0].0 < Duration::from_millis(450));
            let text: String = output
                .iter()
                .filter_map(|(_, value)| value.get("content").and_then(serde_json::Value::as_str))
                .collect();
            assert_eq!(text, "x".repeat(100) + "end");
            assert!(output[output.len() - 2].1.get("memory_excerpts").is_some());
            assert_eq!(output.last().unwrap().1["done"], true);
        });
        send.join().unwrap();
    }

    #[test]
    fn guardian_stop_preserves_partial_text_and_terminal_reason() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = listener.local_addr().unwrap();
        let server = thread::spawn(move || {
            let (mut conn, _) = listener.accept().unwrap();
            conn.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut request = Vec::new();
            let mut byte = [0; 1];
            while !request.ends_with(b"\r\n\r\n") {
                conn.read_exact(&mut byte).unwrap();
                request.push(byte[0]);
                assert!(request.len() <= 8192);
            }
            let body = concat!(
                "{\"content\":\"partial\",\"done\":false}\n",
                "{\"error\":\"Generation stopped\",\"reason\":\"guardian_stop\",\"done\":true}\n"
            );
            write!(
                conn,
                "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                body.len(),
                body
            ).unwrap();
        });
        let runtime = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap();
        runtime.block_on(async {
            let response = reqwest::Client::builder()
                .no_proxy()
                .timeout(Duration::from_secs(5))
                .build()
                .unwrap()
                .get(format!("http://{addr}"))
                .send()
                .await
                .unwrap();
            let mut output = Vec::new();
            forward(response, |value| {
                output.push(value);
                Ok(())
            }).await.expect("Guardian stop is a valid terminal frame");
            assert_eq!(output.len(), 2);
            assert_eq!(output[0], serde_json::json!({"content": "partial", "done": false}));
            assert_eq!(output[1], serde_json::json!({
                "error": "Generation stopped",
                "reason": "guardian_stop",
                "done": true
            }));
        });
        server.join().unwrap();
    }
}
