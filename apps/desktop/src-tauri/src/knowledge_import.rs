//! Fixed loopback routes for the bounded knowledge import protocol.
use super::{intelligence_client, local_token};
use serde_json::Value;

const BASE: &str = "http://127.0.0.1:8765/api/v1/learning/knowledge/imports";
const LIMIT: usize = 8 * 1024 * 1024;
const PAGED_LIMIT: usize = 64 * 1024 * 1024;

fn valid_kind(kind: &str) -> bool {
    matches!(kind, "txt" | "json" | "jsonl" | "csv" | "xml" | "sqlite")
}

fn valid_digest(digest: &str) -> bool {
    digest.len() == 64 && digest.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn valid_source(source: &str) -> bool {
    source.strip_prefix("knowledge-import:v1:")
        .and_then(|s| s.split_once(':'))
        .is_some_and(|(kind, tail)| {
            if let Some((digest, page)) = tail.split_once(":p") {
                matches!(kind, "txt" | "jsonl") && valid_digest(digest)
                    && page.len() == 2 && page.bytes().all(|b| b.is_ascii_digit())
            } else { valid_kind(kind) && valid_digest(tail) }
        })
}

#[tauri::command]
pub(crate) async fn backend_knowledge_import(
    action: String,
    kind: Option<String>,
    data: Option<Vec<u8>>,
    digest: Option<String>,
    source: Option<String>,
    note: Option<String>,
    confirmed: Option<bool>,
) -> Result<Value, String> {
    let client = intelligence_client()?;
    let kind = kind.as_deref().unwrap_or("");
    let digest = digest.as_deref().unwrap_or("");
    let source = source.as_deref().unwrap_or("");
    let note = note.as_deref().unwrap_or("");
    let request = match action.as_str() {
        "preview" | "stage" => {
            if !valid_kind(kind) {
                return Err("Invalid knowledge format".into());
            }
            let data = data.filter(|d| !d.is_empty() && d.len() <= LIMIT)
                .ok_or("Invalid knowledge file size")?;
            let req = if action == "stage" {
                if confirmed != Some(true) || !valid_digest(digest) {
                    return Err("Explicit matching preview required".into());
                }
                client.post(format!("{BASE}/stage")).query(&[("kind", kind), ("digest", digest), ("confirmed", "true")])
            } else {
                client.post(format!("{BASE}/preview")).query(&[("kind", kind)])
            };
            req.header("Content-Type", "application/octet-stream").body(data)
        }
        "review" if data.is_none() && valid_source(source) =>
            client.get(format!("{BASE}/review")).query(&[("source", source)]),
        "approve" if data.is_none() && valid_source(source) && valid_digest(digest)
            && confirmed == Some(true) && !note.trim().is_empty() && note.chars().count() <= 2000 =>
            client.post(format!("{BASE}/review")).json(&serde_json::json!({
                "source": source, "digest": digest, "note": note, "confirmed": true
            })),
        _ => return Err("Invalid knowledge import action".into()),
    };
    let mut response = request.bearer_auth(local_token()?)
        .timeout(std::time::Duration::from_secs(60)).send().await
        .map_err(|_| "Knowledge backend unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Knowledge operation unavailable (HTTP {})", response.status().as_u16()));
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Knowledge response interrupted")? {
        if bytes.len().saturating_add(chunk.len()) > LIMIT {
            return Err("Knowledge response too large".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "Invalid knowledge response".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fixed_formats_and_sources() {
        let digest = "a".repeat(64);
        for kind in ["txt", "json", "jsonl", "csv", "xml", "sqlite"] {
            assert!(valid_source(&format!("knowledge-import:v1:{kind}:{digest}")));
        }
        assert!(!valid_source(&format!("knowledge-import:v1:../../:{digest}")));
        assert!(!valid_source(&format!("knowledge-import:v1:json:{digest}?confirmed=true")));
        assert!(!valid_digest(&"A".repeat(64)));
        assert!(!valid_kind("png"));
        assert!(valid_source(&format!("knowledge-import:v1:jsonl:{digest}:p99")));
        assert!(!valid_source(&format!("knowledge-import:v1:sqlite:{digest}:p00")));
        assert!(!valid_source(&format!("knowledge-import:v1:txt:{digest}:p100")));
    }
}


const CHUNK_LIMIT: usize = 256 * 1024;

fn valid_upload_id(id: &str) -> bool {
    id.len() == 32 && id.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

#[tauri::command]
pub(crate) async fn backend_knowledge_upload(
    action: String,
    upload_id: Option<String>,
    paged: Option<bool>,
    page: Option<usize>,
    kind: Option<String>,
    size: Option<usize>,
    offset: Option<usize>,
    data: Option<Vec<u8>>,
    digest: Option<String>,
    confirmed: Option<bool>,
) -> Result<Value, String> {
    let client = intelligence_client()?;
    let id = upload_id.as_deref().unwrap_or("");
    let kind = kind.as_deref().unwrap_or("");
    let digest = digest.as_deref().unwrap_or("");
    let request = if action == "begin" && data.is_none() && valid_kind(kind) && valid_digest(digest) {
        let mode = paged.unwrap_or(false);
        if mode && !matches!(kind, "txt" | "jsonl") { return Err("Invalid paged format".into()); }
        let limit = if mode { PAGED_LIMIT } else { LIMIT };
        let size = size.filter(|n| (1..=limit).contains(n)).ok_or("Invalid upload size")?;
        client.post(format!("{BASE}/uploads")).query(&[
            ("kind", kind.to_owned()), ("size", size.to_string()), ("file_digest", digest.to_owned()), ("paged", mode.to_string())
        ])
    } else {
        if !valid_upload_id(id) { return Err("Invalid upload identifier".into()); }
        let url = format!("{BASE}/uploads/{id}");
        match action.as_str() {
            "status" if data.is_none() => client.get(url),
            "discard" if data.is_none() => client.delete(url),
            "chunk" => {
                let offset = offset.filter(|n| *n < PAGED_LIMIT).ok_or("Invalid chunk offset")?;
                let data = data.filter(|d| !d.is_empty() && d.len() <= CHUNK_LIMIT
                    && d.len() <= PAGED_LIMIT - offset).ok_or("Invalid chunk size")?;
                client.put(format!("{url}/chunk")).query(&[("offset", offset.to_string())])
                    .header("Content-Type", "application/octet-stream").body(data)
            },
            "page-preview" if data.is_none() => {
                let page = page.filter(|n| *n < 100).ok_or("Invalid page")?;
                client.post(format!("{url}/pages/{page}/preview"))
            },
            "page-stage" if data.is_none() && confirmed == Some(true) && valid_digest(digest) => {
                let page = page.filter(|n| *n < 100).ok_or("Invalid page")?;
                client.post(format!("{url}/pages/{page}/stage")).query(&[("digest", digest), ("confirmed", "true")])
            },
            "preview" if data.is_none() => client.post(format!("{url}/preview")),
            "stage" if data.is_none() && confirmed == Some(true) && valid_digest(digest) =>
                client.post(format!("{url}/stage")).query(&[("digest", digest), ("confirmed", "true")]),
            _ => return Err("Invalid upload action".into()),
        }
    };
    let mut response = request.bearer_auth(local_token()?)
        .timeout(std::time::Duration::from_secs(60)).send().await
        .map_err(|_| "Knowledge upload unavailable")?;
    if !response.status().is_success() {
        return Err(format!("Knowledge upload unavailable (HTTP {})", response.status().as_u16()));
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Upload response interrupted")? {
        if bytes.len().saturating_add(chunk.len()) > LIMIT {
            return Err("Upload response too large".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    serde_json::from_slice(&bytes).map_err(|_| "Invalid upload response".into())
}

#[cfg(test)]
mod upload_tests {
    use super::*;

    #[test]
    fn fixed_upload_identifiers() {
        assert!(valid_upload_id(&"a".repeat(32)));
        assert!(!valid_upload_id(&"A".repeat(32)));
        assert!(!valid_upload_id("../stage"));
        assert!(!valid_upload_id(&"a".repeat(33)));
    }
}
