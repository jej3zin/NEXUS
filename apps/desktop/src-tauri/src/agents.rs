use super::{intelligence_client, local_token};

#[tauri::command]
pub(crate) async fn backend_agents(action: String, agent: String, goal: String, task: String, provider: Option<String>, confirmed: Option<bool>) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/agents/tasks";
 let provider = provider.as_deref().unwrap_or("ollama");
 if !matches!(provider, "ollama" | "llamacpp" | "localai") { return Err("Invalid local provider".into()); }
 let req = match action.as_str() {
  "list" => client.get(base),
  "collaboration-activity" => client.get("http://127.0.0.1:8765/api/v1/agents/collaboration-activity"),
  "collaborations" => client.get("http://127.0.0.1:8765/api/v1/agents/collaborations"),
  "evidence" if !agent.is_empty() && agent.len()<=64 && agent.bytes().all(|b|b.is_ascii_lowercase()||b==b'-') => client.get(format!("http://127.0.0.1:8765/api/v1/agents/evidence/{agent}")),
  "history" if !agent.is_empty() && agent.len()<=64 && agent.bytes().all(|b|b.is_ascii_lowercase()||b==b'-') => client.get(format!("http://127.0.0.1:8765/api/v1/agents/history/{agent}")),
  "pause" | "resume" if task.len()==36 && task.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') && goal=="confirmed" => client.post(format!("{base}/{task}/{action}")).json(&serde_json::json!({"confirmed":true})),
  "dot-permission-capabilities" => client.get("http://127.0.0.1:8765/api/v1/agents/dots/permission-capabilities"),
  "dot-permissions" => client.get("http://127.0.0.1:8765/api/v1/agents/dots/permissions"),
  "dot-permission-revoke" if confirmed==Some(true) && task.len()==32 && task.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b)) =>
   client.post(format!("http://127.0.0.1:8765/api/v1/agents/dots/permissions/{task}/revoke")).json(&serde_json::json!({"confirmed":true})),
  "dot-preview" | "dot-dispatch" if confirmed==Some(true) && matches!(agent.as_str(),"planner"|"archivist"|"reviewer") && !goal.trim().is_empty() && goal.chars().count()<=4000 && task.len()<=768 => {
   let refs: serde_json::Value = serde_json::from_str(&task).map_err(|_| "Invalid Dot references")?;
   let dispatch = action=="dot-dispatch";
   if dispatch && provider!="ollama" { return Err("Dot runtime unavailable".into()); }
   let object = refs.as_object().filter(|o| (if dispatch { (3..=6).contains(&o.len()) } else { (2..=3).contains(&o.len()) }) && o.contains_key("model") && o.contains_key("skill")).ok_or("Invalid Dot references")?;
   let model = object.get("model").and_then(|v|v.as_str()).filter(|s|s.len()<=265).ok_or("Invalid model identity")?;
   let skill = object.get("skill").filter(|v|v.is_null()||v.as_str().is_some_and(|s|s.len()<=44)).ok_or("Invalid skill identity")?;
   let mut payload=serde_json::json!({"agent":agent,"provider":provider,"model":model,"skill":skill,"goal":goal,"confirmed":true});
   let project_ref=object.get("project_ref");
   if let Some(reference)=project_ref {
    let r=reference.as_object().filter(|o|o.len()==3).ok_or("Invalid project reference")?;
    let valid_hex=|s:&str|s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b));
    let id=r.get("project_id").and_then(|v|v.as_str()).filter(|s|s.len()==36&&s.bytes().enumerate().all(|(i,b)|if matches!(i,8|13|18|23){b==b'-'}else{b.is_ascii_digit()||(b'a'..=b'f').contains(&b)})).ok_or("Invalid project identity")?;
    let key=r.get("task_key").and_then(|v|v.as_str()).filter(|s|!s.is_empty()&&s.len()<=40&&s.as_bytes()[0].is_ascii_lowercase()&&s.bytes().all(|b|b.is_ascii_lowercase()||b.is_ascii_digit()||b==b'-')).ok_or("Invalid project task")?;
    let checkpoint=r.get("checkpoint").and_then(|v|v.as_str()).filter(|s|s.len()==64&&valid_hex(s)).ok_or("Invalid project checkpoint")?;
    if provider!="ollama" || !skill.is_null() {return Err("Project Dot requires text-only Ollama".into());}
    payload["project_ref"]=serde_json::json!({"project_id":id,"task_key":key,"checkpoint":checkpoint});
   }
   if dispatch {
    let review=object.get("review_id").and_then(|v|v.as_str()).filter(|s|s.len()==32 && s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))).ok_or("Invalid Dot review")?;
    payload["review_id"]=serde_json::json!(review);
    let mode=match object.get("permission_mode"){
     None => "task",
     Some(v) => v.as_str().filter(|s|matches!(*s,"task"|"always"|"persistent"|"saved")).ok_or("Invalid permission mode")?,
    };
    let expected=3+(if object.contains_key("permission_mode"){1}else{0})+(if mode=="saved"{1}else{0})+(if project_ref.is_some(){1}else{0});
    if (project_ref.is_some() && mode!="task") || object.len()!=expected || (mode!="saved" && object.contains_key("permission_id")) || (mode!="task" && !skill.is_null()) { return Err("Invalid permission scope".into()); }
    payload["permission_mode"]=serde_json::json!(mode);
    if mode=="saved" {
     let id=object.get("permission_id").and_then(|v|v.as_str()).filter(|s|s.len()==32 && s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))).ok_or("Invalid permission identity")?;
     payload["permission_id"]=serde_json::json!(id);
    }
    client.post("http://127.0.0.1:8765/api/v1/agents/dots/dispatch").timeout(std::time::Duration::from_secs(150)).json(&payload)
   } else {
    if object.len()!=2+(if project_ref.is_some(){1}else{0}) {return Err("Invalid Dot preview fields".into());}
    client.post("http://127.0.0.1:8765/api/v1/agents/dots/preview").timeout(std::time::Duration::from_secs(15)).json(&payload)
   }
  },
  "submit" => client.post(base).json(&serde_json::json!({"agent":agent,"goal":goal})),
  "plan" if task.len()==36 && task.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') && ((!goal.is_empty() && provider=="ollama") || (goal.is_empty() && confirmed==Some(true))) => client.post(format!("{base}/{task}/plan")).timeout(std::time::Duration::from_secs(125)).json(&serde_json::json!({"model":if goal.is_empty() { None } else { Some(goal) }, "provider":provider,"confirmed":confirmed.unwrap_or(false)})),
  "run" | "cancel" if task.len()==36 && task.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') => client.post(format!("{base}/{task}/{action}")),
  _ => return Err("Invalid agent action".into())
 };
 let req=if matches!(action.as_str(),"dot-permission-capabilities"|"dot-permissions"|"dot-permission-revoke"){req.timeout(std::time::Duration::from_secs(5))}else{req};
 let response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Agent operation failed".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_learning(action: String, item: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/learning/proposals";
 let knowledge = "http://127.0.0.1:8765/api/v1/learning/knowledge";
 let valid_uuid = |id: &str| id.len()==36 && id.bytes().enumerate().all(|(i,b)| {
  if matches!(i,8|13|18|23) { b==b'-' } else { b.is_ascii_digit() || (b'a'..=b'f').contains(&b) }
 });
 let valid_id = valid_uuid(&item);
 let req = match action.as_str() {
  "import-audit" => client.get(format!("{knowledge}/import-review")).query(&[("limit",25)]),
  "knowledge-history" if valid_id => client.get(format!("{knowledge}/history/{item}")),
  "knowledge-link" if payload.get("confirmed").and_then(|v|v.as_bool())==Some(true) => {
   let previous_id = payload.get("previous_id").and_then(|v|v.as_str()).filter(|s|valid_uuid(s)).ok_or("Invalid previous record")?;
   let replacement_id = payload.get("replacement_id").and_then(|v|v.as_str()).filter(|s|valid_uuid(s)&&*s!=previous_id).ok_or("Invalid replacement record")?;
   let valid_digest = |s:&str| s.len()==64 && s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b));
   let previous_digest = payload.get("previous_digest").and_then(|v|v.as_str()).filter(|s|valid_digest(s)).ok_or("Invalid previous digest")?;
   let replacement_digest = payload.get("replacement_digest").and_then(|v|v.as_str()).filter(|s|valid_digest(s)).ok_or("Invalid replacement digest")?;
   let note = payload.get("note").and_then(|v|v.as_str()).filter(|s|!s.trim().is_empty()&&s.chars().count()<=2000).ok_or("Invalid review note")?;
   client.post(format!("{knowledge}/history/link")).json(&serde_json::json!({
    "previous_id":previous_id,"replacement_id":replacement_id,"previous_digest":previous_digest,
    "replacement_digest":replacement_digest,"note":note,"confirmed":true
   }))
  },
  "knowledge-preference" if valid_id => {
   let before = match payload.get("before_revision") {
    None => 2147483647u64,
    Some(value) => value.as_u64().filter(|n| (1..=2147483647).contains(n)).ok_or("Invalid revision cursor")?,
   };
   client.get(format!("{knowledge}/history/{item}/preference")).query(&[("before_revision",before),("limit",25u64)])
  },
  "knowledge-preference-set" if valid_id && payload.get("confirmed").and_then(|v|v.as_bool())==Some(true) => {
   let choice = payload.get("choice").and_then(|v|v.as_str()).filter(|s| matches!(*s,"previous"|"replacement"|"neutral")).ok_or("Invalid preference")?;
   let revision = payload.get("expected_revision").and_then(|v|v.as_u64()).filter(|n| *n<=2147483645).ok_or("Invalid expected revision")?;
   let note = payload.get("note").and_then(|v|v.as_str()).filter(|s| !s.trim().is_empty() && s.chars().count()<=2000).ok_or("Invalid review note")?;
   client.post(format!("{knowledge}/history/{item}/preference")).json(&serde_json::json!({
    "choice":choice,"expected_revision":revision,"note":note,"confirmed":true
   }))
  },
  "list" => client.get(base),
  "review-schedule" => client.get("http://127.0.0.1:8765/api/v1/learning/knowledge/schedule"),
  "review-schedule-start" if payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true) => client.post("http://127.0.0.1:8765/api/v1/learning/knowledge/schedule/start").json(&payload),
  "review-schedule-pause" => client.post("http://127.0.0.1:8765/api/v1/learning/knowledge/schedule/pause"),
  "review-plan" => {
   let offset = payload.get("offset").and_then(|v| v.as_u64()).filter(|v| *v <= 100000).ok_or("Invalid review offset")?;
   client.get(format!("http://127.0.0.1:8765/api/v1/learning/knowledge/review-plan?offset={offset}&limit=25"))
  },
  "propose" => client.post(base).json(&payload),
  "review" if item.len()==36 && item.bytes().all(|b| b.is_ascii_hexdigit() || b==b'-') => client.post(format!("{base}/{item}/review")).json(&payload),
  _ => return Err("Invalid learning action".into())
 };
 let bounded_review = action == "review-plan" || action.starts_with("review-schedule") || action == "import-audit" || action.starts_with("knowledge-");
 let req = if bounded_review { req.timeout(std::time::Duration::from_secs(20)) } else { req };
 let mut response = req.bearer_auth(local_token()?).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err(format!("Learning operation failed (HTTP {})",response.status().as_u16())); }
 if !bounded_review {
  return response.json().await.map_err(|_| "Invalid response".into());
 }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Review response interrupted")? {
  if bytes.len().saturating_add(chunk.len()) > 262144 { return Err("Review response too large".into()); }
  bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid review response".into())
}

#[tauri::command]
pub(crate) async fn backend_skills(action: String, slug: String, version: u32, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/skills";
 let valid = !slug.is_empty() && slug.len() <= 40 && slug.as_bytes()[0].is_ascii_lowercase() && slug.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') && (1..=100).contains(&version);
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
   "list" => client.get(base),
   "audit" => client.get(format!("{base}/audit")),
   "propose" => client.post(base).json(&payload),
   "suggest" => client.post(format!("{base}/suggest")).json(&payload),
   "compare" if valid => client.post(format!("{base}/{slug}/{version}/compare")).json(&payload),
   "evaluate" if valid => client.post(format!("{base}/{slug}/{version}/evaluate")),
   "review" | "activate" | "deactivate" if valid && confirmed => client.post(format!("{base}/{slug}/{version}/{action}")).json(&payload),
   "run" if valid => client.post(format!("{base}/{slug}/{version}/run")).json(&payload),
   _ => return Err("Invalid skill action".into())
 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(50)).send().await.map_err(|_| "Skills unavailable")?;
 if !response.status().is_success() { return Err("Skill operation denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Skill response interrupted")? {
   if bytes.len().saturating_add(chunk.len()) > 1048576 { return Err("Skill response too large".into()); }
   bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid skill response".into())
}

#[tauri::command]
pub(crate) async fn backend_projects(action: String, project: String, key: String, payload: serde_json::Value) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let base = "http://127.0.0.1:8765/api/v1/projects";
 let valid_project = project.len() == 36 && project.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-');
 let valid_key = !key.is_empty() && key.len() <= 40 && key.as_bytes()[0].is_ascii_lowercase() && key.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-');
 let confirmed = payload.get("confirmed").and_then(|v| v.as_bool()) == Some(true);
 let req = match action.as_str() {
   "list" => client.get(base),
   "create" => client.post(base).json(&payload),
   "preview" if confirmed => client.post(format!("{base}/preview")).json(&payload),
   "autonomy-preview" => client.post(format!("{base}/autonomy-preview")).json(&payload),
   "autonomy-review" => client.get(format!("{base}/autonomy-review")),
   "autonomy-save" if confirmed => client.post(format!("{base}/autonomy-review")).json(&payload),
   "batch" if valid_project && confirmed => client.post(format!("{base}/{project}/batch")).json(&payload),
   "get" if valid_project => client.get(format!("{base}/{project}")),
   "delegations" if valid_project && key.is_empty() && payload == serde_json::json!({}) => client.get(format!("{base}/{project}/delegations")),
   "audit" if valid_project => client.get(format!("{base}/{project}/audit")),
   "approve" | "pause" | "resume" | "cancel" if valid_project && confirmed => client.post(format!("{base}/{project}/control/{action}")).json(&payload),
   "run" | "accept" | "retry" if valid_project && valid_key && confirmed => client.post(format!("{base}/{project}/tasks/{key}/{action}")).json(&payload),
   _ => return Err("Invalid project action".into())
 };
 // Allow the bounded 300s backend preview to finish, without changing other actions.
 let timeout = if action == "preview" { 310 } else { 100 };
 let mut response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(timeout)).send().await.map_err(|_| "Projects unavailable")?;
 // Only disclose a bounded failure category to the read-only audit panel.
 if action == "delegations" {
  match response.status().as_u16() {
   401 | 403 => return Err("delegations_denied".into()),
   503 => return Err("delegations_unavailable".into()),
   _ => {}
  }
 }
 if !response.status().is_success() { return Err("Project operation denied or unavailable".into()); }
 let mut bytes = Vec::new();
 while let Some(chunk) = response.chunk().await.map_err(|_| "Project response interrupted")? {
   if bytes.len().saturating_add(chunk.len()) > 1048576 { return Err("Project response too large".into()); }
   bytes.extend_from_slice(&chunk);
 }
 serde_json::from_slice(&bytes).map_err(|_| "Invalid project response".into())
}

#[tauri::command]
pub(crate) async fn backend_agent_controls(kind: String, name: String, enabled: Option<bool>) -> Result<serde_json::Value, String> {
 let client = intelligence_client()?;
 let url = "http://127.0.0.1:8765/api/v1/agents/availability";
 let req = match enabled {
  None => client.get(url),
  Some(value) if ((kind == "area" || kind == "agent") && name.len() <= 64) || (kind == "all_optional" && name == "optional") => client.put(url).json(&serde_json::json!({"kind":kind,"name":name,"enabled":value})),
  _ => return Err("Invalid availability preference".into())
 };
 let response = req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_| "Backend unavailable")?;
 if !response.status().is_success() { return Err("Availability operation failed".into()); }
 response.json().await.map_err(|_| "Invalid response".into())
}

#[tauri::command]
pub(crate) async fn backend_agent_profile(agent:String, payload:Option<serde_json::Value>) -> Result<serde_json::Value,String>{
 if agent.is_empty()||agent.len()>64||!agent.bytes().all(|b|b.is_ascii_lowercase()||b==b'-'){return Err("Invalid specialist".into());}
 let client=intelligence_client()?;
 let url=format!("http://127.0.0.1:8765/api/v1/agents/profiles/{agent}");
 let req=match payload{
  None=>client.get(url),
  Some(value) if value.get("confirmed").and_then(|v|v.as_bool())==Some(true)=>client.put(url).json(&value),
  _=>return Err("Confirmation required".into())
 };
 let response=req.bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(5)).send().await.map_err(|_|"Backend unavailable")?;
 if !response.status().is_success(){return Err("Profile operation denied or stale".into());}
 response.json().await.map_err(|_|"Invalid profile response".into())
}

#[tauri::command]
pub(crate) async fn backend_specialist_consult(task:String,payload:serde_json::Value)->Result<serde_json::Value,String>{
 if task.len()!=36||!task.bytes().all(|b|b.is_ascii_hexdigit()||b==b'-')||
    payload.get("confirmed").and_then(|v|v.as_bool())!=Some(true)||
    payload.get("conversation").and_then(|v|v.as_bool())!=Some(true){
    return Err("Invalid consultation".into());
 }
 let response=intelligence_client()?.post(format!("http://127.0.0.1:8765/api/v1/agents/tasks/{task}/plan"))
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(125)).json(&payload)
  .send().await.map_err(|_|"Local consultation unavailable")?;
 if !response.status().is_success(){return Err("Consultation denied or interrupted".into());}
 response.json().await.map_err(|_|"Invalid consultation result".into())
}

#[tauri::command]
pub(crate) async fn backend_specialist_evaluation(agent:String,payload:serde_json::Value)->Result<serde_json::Value,String>{
 if !["planner","archivist","reviewer"].contains(&agent.as_str()) ||
    payload.get("confirmed").and_then(|v|v.as_bool())!=Some(true){
    return Err("Invalid evaluation request".into());
 }
 let response=intelligence_client()?.post(format!("http://127.0.0.1:8765/api/v1/agents/evaluations/{agent}"))
  .bearer_auth(local_token()?).timeout(std::time::Duration::from_secs(125)).json(&payload)
  .send().await.map_err(|_|"Local evaluation unavailable")?;
 if !response.status().is_success(){return Err("Evaluation denied, busy or unavailable".into());}
 response.json().await.map_err(|_|"Invalid evaluation result".into())
}
