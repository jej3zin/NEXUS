//! Fixed local Developer metadata bridge. No process or approval entry point.
use super::{intelligence_client, local_token};
use reqwest::{Method, RequestBuilder};
use serde_json::Value;

const BASE: &str = "http://127.0.0.1:8765/api/v1/developer";
const MAX_RESPONSE: usize = 8 * 1024 * 1024;

#[derive(Debug, PartialEq)]
struct Operation {
    method: Method,
    url: String,
    body: Option<Value>,
}

fn valid_id(id: &str) -> bool {
    id.len() == 36 && id.bytes().enumerate().all(|(i, b)| {
        if matches!(i, 8 | 13 | 18 | 23) {
            b == b'-'
        } else {
            b.is_ascii_digit() || (b'a'..=b'f').contains(&b)
        }
    })
}

fn exact_fields(body: &Value, fields: &[&str]) -> bool {
    body.as_object().is_some_and(|object| {
        object.len() == fields.len() && fields.iter().all(|key| object.contains_key(*key))
    })
}

fn bounded_text(body: &Value, key: &str, maximum: usize, nonempty: bool) -> bool {
    body.get(key).and_then(Value::as_str).is_some_and(|s| {
        s.len() <= maximum * 4 && s.chars().count() <= maximum &&
            (!nonempty || !s.trim().is_empty())
    })
}

fn create_payload(body: &Value) -> bool {
    exact_fields(body, &["kind", "title", "body"])
        && matches!(body["kind"].as_str(), Some("issue" | "review" | "release"))
        && bounded_text(body, "title", 200, true)
        && bounded_text(body, "body", 16000, false)
}

fn change_payload(body: &Value) -> bool {
    exact_fields(body, &["action", "expected_state", "note"])
        && matches!(body["action"].as_str(), Some("open" | "comment" | "request_changes" | "reopen"))
        && matches!(body["expected_state"].as_str(), Some("draft" | "open" | "changes_requested" | "approved" | "closed"))
        && bounded_text(body, "note", 16000, body["action"].as_str() == Some("comment"))
}

fn priority_payload(body: &Value) -> bool {
    exact_fields(body, &["priority", "expected_revision"])
        && matches!(body["priority"].as_str(), Some("low" | "normal" | "high" | "critical"))
        && body["expected_revision"].as_str().is_some_and(|s| s.len() == 64 &&
            s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
}

fn proposal_payload(body: &Value) -> bool {
    let hex = |key: &str| body[key].as_str().is_some_and(|s| {
        s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    });
    exact_fields(body, &["source", "receipt", "paths", "goal", "name", "digest", "confirmed"])
        && body["confirmed"].as_bool() == Some(true)
        && body["source"].as_str().is_some_and(|s| (1..=64).contains(&s.len()) &&
            s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-'))
        && hex("receipt") && hex("digest")
        && bounded_text(body, "goal", 1000, true) && bounded_text(body, "name", 200, true)
        && body["paths"].as_array().is_some_and(|paths| (1..=2).contains(&paths.len()) &&
            paths.iter().all(|p| p.as_str().is_some_and(|s| matches!(s,
                "apps/backend/nexus/agenda_events.py" | "apps/backend/nexus/ollama_metrics.py" |
                "apps/desktop/src/agendaCalendar.ts" | "apps/desktop/src/audioSpectrum.ts" |
                "apps/desktop/src/chatReactions.ts" | "apps/desktop/src/profileSounds.ts" |
                "apps/desktop/src/memoryUniverse.ts"))) &&
            (paths.len() == 1 || paths[0] != paths[1]))
}

fn operation(action: &str, id: Option<&str>, limit: Option<u32>,
             offset: Option<u32>, payload: Option<Value>) -> Result<Operation, String> {
    let paged = |path: String| -> Result<Operation, String> {
        let limit = limit.unwrap_or(20);
        let offset = offset.unwrap_or(0);
        if !(1..=30).contains(&limit) || offset > 10000 {
            return Err("Invalid Developer pagination".into());
        }
        Ok(Operation { method: Method::GET,
            url: format!("{BASE}{path}?limit={limit}&offset={offset}"), body: None })
    };
    let valid_id = id.filter(|value| valid_id(value));
    match action {
        "proposal" if id.is_none() && limit.is_none() && offset.is_none()
            && payload.as_ref().is_some_and(proposal_payload) =>
            Ok(Operation { method: Method::POST, url: format!("{BASE}/proposals"), body: payload }),
        "startup" if id.is_none() && limit.is_none() && offset.is_none() && payload.is_none() =>
            Ok(Operation { method: Method::GET, url: format!("{BASE}/startup"), body: None }),
        "records" | "runs" if id.is_none() && payload.is_none() =>
            paged(format!("/{action}")),
        "history" if valid_id.is_some() && payload.is_none() =>
            paged(format!("/records/{}/history", valid_id.unwrap())),
        "run-detail" if valid_id.is_some() && payload.is_none()
            && limit.is_none() && offset.is_none() =>
            Ok(Operation { method: Method::GET,
                url: format!("{BASE}/runs/{}", valid_id.unwrap()), body: None }),
        "endurance-reservation" if id.is_none() && limit.is_none() && offset.is_none() && payload.is_none() =>
            Ok(Operation { method: Method::GET, url: format!("{BASE}/endurance/reservation"), body: None }),
        "endurance-list" if id.is_none() && limit.is_none() && offset.is_none() && payload.is_none() =>
            Ok(Operation { method: Method::GET, url: format!("{BASE}/endurance/runs"), body: None }),
        "endurance-detail" if valid_id.is_some() && payload.is_none()
            && limit.is_none() && offset.is_none() =>
            Ok(Operation { method: Method::GET,
                url: format!("{BASE}/endurance/runs/{}", valid_id.unwrap()), body: None }),
        "create" if id.is_none() && limit.is_none() && offset.is_none()
            && payload.as_ref().is_some_and(create_payload) =>
            Ok(Operation { method: Method::POST, url: format!("{BASE}/records"), body: payload }),
        "priority" if valid_id.is_some() && limit.is_none() && offset.is_none()
            && payload.as_ref().is_some_and(priority_payload) =>
            Ok(Operation { method: Method::POST, url: format!("{BASE}/records/{}/priority", valid_id.unwrap()), body: payload }),
        "change" if valid_id.is_some() && limit.is_none() && offset.is_none()
            && payload.as_ref().is_some_and(change_payload) =>
            Ok(Operation { method: Method::POST,
                url: format!("{BASE}/records/{}/change", valid_id.unwrap()), body: payload }),
        _ => Err("Invalid Developer metadata operation".into()),
    }
}

fn request(client: &reqwest::Client, operation: Operation) -> RequestBuilder {
    let req = client.request(operation.method, operation.url);
    match operation.body {
        Some(body) => req.json(&body),
        None => req,
    }
}

fn append_bounded(bytes: &mut Vec<u8>, chunk: &[u8]) -> Result<(), String> {
    if bytes.len().saturating_add(chunk.len()) > MAX_RESPONSE {
        return Err("Developer response too large".into());
    }
    bytes.extend_from_slice(chunk);
    Ok(())
}

fn decode(bytes: &[u8]) -> Result<Value, String> {
    let value: Value = serde_json::from_slice(bytes).map_err(|_| "Invalid Developer response")?;
    if value.get("authorization_to_execute").and_then(Value::as_bool) != Some(false) {
        return Err("Invalid Developer response authority".into());
    }
    Ok(value)
}

#[tauri::command]
pub(crate) async fn backend_developer(action: String, id: Option<String>, limit: Option<u32>,
                                      offset: Option<u32>, payload: Option<Value>) -> Result<Value, String> {
    let operation = operation(&action, id.as_deref(), limit, offset, payload)?;
    let client = intelligence_client()?;
    let mut response = request(&client, operation)
        .bearer_auth(local_token()?)
        .timeout(std::time::Duration::from_secs(if action == "proposal" { 135 } else { 8 }))
        .send().await.map_err(|_| "Developer operation unconfirmed; refresh before retrying")?;
    if !response.status().is_success() {
        return Err(format!("Developer operation denied or unconfirmed (HTTP {}); refresh before retrying",
                           response.status().as_u16()));
    }
    if response.content_length().is_some_and(|size| size > MAX_RESPONSE as u64) {
        return Err("Developer response too large".into());
    }
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| "Developer response interrupted; refresh before retrying")? {
        append_bounded(&mut bytes, &chunk)?;
    }
    decode(&bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    const ID: &str = "12345678-1234-1234-1234-123456789abc";

    #[test]
    fn proposal_has_fixed_scope_and_never_accepts_execution() {
        let body = json!({"source":"fixture","receipt":"a".repeat(64),
            "paths":["apps/backend/nexus/agenda_events.py"],"goal":"Correct fixture",
            "name":"qwen3:4b","digest":"b".repeat(64),"confirmed":true});
        let op = operation("proposal", None, None, None, Some(body.clone())).unwrap();
        assert_eq!(op.url, format!("{BASE}/proposals"));
        assert_eq!(op.method, Method::POST);
        for (key, value) in [("confirmed",json!(false)),("paths",json!(["apps/backend/nexus/guardian.py"])),
            ("execute",json!(true)),("receipt",json!("wrong"))] {
            let mut invalid=body.clone();
            invalid[key]=value;
            assert!(operation("proposal", None, None, None, Some(invalid)).is_err());
        }
        assert!(operation("proposal", Some(ID), None, None, Some(body)).is_err());
    }

    #[test]
    fn startup_status_is_read_only_and_has_no_arguments() {
        let op = operation("startup", None, None, None, None).unwrap();
        assert_eq!(op.method, Method::GET);
        assert_eq!(op.url, format!("{BASE}/startup"));
        assert!(operation("startup", Some(ID), None, None, None).is_err());
        assert!(operation("startup", None, Some(1), None, None).is_err());
        assert!(operation("startup", None, None, None, Some(json!({}))).is_err());
    }

    #[test]
    fn fixed_get_routes_and_pagination() {
        for (action, id, suffix) in [
            ("records", None, "/records?limit=20&offset=0"),
            ("runs", None, "/runs?limit=20&offset=0"),
            ("history", Some(ID), "/records/12345678-1234-1234-1234-123456789abc/history?limit=20&offset=0"),
            ("run-detail", Some(ID), "/runs/12345678-1234-1234-1234-123456789abc"),
        ] {
            let op = operation(action, id, None, None, None).unwrap();
            assert_eq!(op.url, format!("{BASE}{suffix}"));
            assert_eq!(op.method, Method::GET);
            assert!(op.body.is_none());
        }
        assert_eq!(operation("records", None, Some(30), Some(10000), None).unwrap().url,
                   format!("{BASE}/records?limit=30&offset=10000"));
        for (limit, offset) in [(0,0), (31,0), (1,10001)] {
            assert!(operation("records", None, Some(limit), Some(offset), None).is_err());
        }
    }

    #[test]
    fn endurance_is_fixed_read_only() {
        let status = operation("endurance-reservation", None, None, None, None).unwrap();
        assert_eq!(status.method, Method::GET);
        assert_eq!(status.url, format!("{BASE}/endurance/reservation"));
        assert!(status.body.is_none());
        assert!(operation("endurance-reservation", Some(ID), None, None, None).is_err());
        assert!(operation("endurance-reservation", None, Some(1), None, None).is_err());
        assert!(operation("endurance-reservation", None, None, Some(0), None).is_err());
        assert!(operation("endurance-reservation", None, None, None, Some(json!({}))).is_err());
        let list = operation("endurance-list", None, None, None, None).unwrap();
        assert_eq!(list.method, Method::GET);
        assert_eq!(list.url, format!("{BASE}/endurance/runs"));
        assert!(list.body.is_none());
        assert!(operation("endurance-list", Some(ID), None, None, None).is_err());
        assert!(operation("endurance-list", None, Some(1), None, None).is_err());
        assert!(operation("endurance-list", None, None, Some(0), None).is_err());
        assert!(operation("endurance-list", None, None, None, Some(json!({}))).is_err());
        let op = operation("endurance-detail", Some(ID), None, None, None).unwrap();
        assert_eq!(op.method, Method::GET);
        assert_eq!(op.url, format!("{BASE}/endurance/runs/{ID}"));
        assert!(op.body.is_none());
        assert!(operation("endurance-detail", None, None, None, None).is_err());
        assert!(operation("endurance-detail", Some("../guardian"), None, None, None).is_err());
        assert!(operation("endurance-detail", Some(ID), Some(1), None, None).is_err());
        assert!(operation("endurance-detail", Some(ID), None, Some(0), None).is_err());
        assert!(operation("endurance-detail", Some(ID), None, None, Some(json!({}))).is_err());
        for action in ["endurance-start", "endurance-recover", "endurance-approve"] {
            assert!(operation(action, Some(ID), None, None, None).is_err());
        }
    }

    #[test]
    fn exact_metadata_post_payloads() {
        let body = json!({"kind":"review","title":"Revisão","body":"Fixture"});
        let op = operation("create", None, None, None, Some(body.clone())).unwrap();
        assert_eq!(op.method, Method::POST);
        assert_eq!(op.url, format!("{BASE}/records"));
        assert_eq!(op.body, Some(body));
        for action in ["open", "comment", "request_changes", "reopen"] {
            let body = json!({"action":action,"expected_state":"open","note":"Fixture"});
            let op = operation("change", Some(ID), None, None, Some(body.clone())).unwrap();
            assert_eq!(op.url, format!("{BASE}/records/{ID}/change"));
            assert_eq!(op.method, Method::POST);
            assert_eq!(op.body, Some(body));
        }
    }

    #[test]
    fn priority_metadata_has_fixed_route_and_revision() {
        let body = json!({"priority":"high","expected_revision":"a".repeat(64)});
        let op = operation("priority", Some(ID), None, None, Some(body.clone())).unwrap();
        assert_eq!(op.url, format!("{BASE}/records/{ID}/priority"));
        assert_eq!(op.method, Method::POST);
        assert_eq!(op.body, Some(body));
        for body in [json!({"priority":"execute","expected_revision":"a".repeat(64)}),
                     json!({"priority":"high","expected_revision":"bad"}),
                     json!({"priority":"high","expected_revision":"a".repeat(64),"confirmed":true})] {
            assert!(operation("priority", Some(ID), None, None, Some(body)).is_err());
        }
    }

    #[test]
    fn no_sensitive_actions_or_extra_fields() {
        for action in ["execute", "approve", "close", "merge", "shell", "native-review",
                       "conflict-resolve", "system-install", "../guardian", "https://example.invalid"] {
            assert!(operation(action, None, None, None, None).is_err());
            let body = json!({"action":action,"expected_state":"open","note":""});
            assert!(operation("change", Some(ID), None, None, Some(body)).is_err());
        }
        for body in [
            json!({"kind":"issue","title":"x","body":"","confirmed":true}),
            json!({"kind":"issue","title":"x","body":"","state":"approved"}),
            json!({"kind":"issue","title":" ","body":""}),
            json!({"kind":"issue","title":"x".repeat(201),"body":""}),
            json!({"kind":"issue","title":"x","body":"x".repeat(16001)}),
            json!({"kind":"issue","title":"x","body":3}),
        ] {
            assert!(operation("create", None, None, None, Some(body)).is_err());
        }
        assert!(operation("change", Some(ID), None, None, Some(
            json!({"action":"comment","expected_state":"open","note":""}))).is_err());
    }

    #[test]
    fn refuses_injected_ids_and_unexpected_arguments() {
        for id in ["../guardian", "12345678-1234-1234-1234-123456789ab/", "12345678-1234-1234-1234-123456789abC",
                   "123456781234-1234-1234-123456789abc-", ""] {
            assert!(operation("history", Some(id), None, None, None).is_err());
        }
        assert!(operation("records", Some(ID), None, None, None).is_err());
        assert!(operation("runs", None, None, None, Some(json!({}))).is_err());
        assert!(operation("run-detail", Some(ID), Some(1), None, None).is_err());
        assert!(operation("create", None, Some(1), None, Some(json!({"kind":"issue","title":"x","body":""}))).is_err());
    }

    #[test]
    fn bounded_response_requires_explicit_no_authority() {
        let mut buffer = vec![0; MAX_RESPONSE - 1];
        append_bounded(&mut buffer, b"x").unwrap();
        assert!(append_bounded(&mut buffer, b"x").is_err());
        assert_eq!(buffer.len(), MAX_RESPONSE);
        assert!(decode(br#"{"authorization_to_execute":false}"#).is_ok());
        for bytes in [b"{}".as_slice(), br#"{"authorization_to_execute":true}"#,
                      br#"{"authorization_to_execute":0}"#, b"null", b"invalid"] {
            assert!(decode(bytes).is_err());
        }
    }

    #[test]
    fn built_request_preserves_fixed_local_destination_and_body() {
        let client = intelligence_client().unwrap();
        let body = json!({"kind":"issue","title":"Fixture","body":""});
        let req = request(&client, operation("create", None, None, None, Some(body.clone())).unwrap())
            .bearer_auth("fixture-not-real-token").build().unwrap();
        assert_eq!(req.url().as_str(), format!("{BASE}/records"));
        assert_eq!(req.method(), Method::POST);
        assert_eq!(req.headers()["authorization"], "Bearer fixture-not-real-token");
        let actual: Value = serde_json::from_slice(req.body().unwrap().as_bytes().unwrap()).unwrap();
        assert_eq!(actual, body);
    }
}
