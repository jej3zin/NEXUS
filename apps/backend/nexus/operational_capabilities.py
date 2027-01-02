"""Trusted, bounded descriptions of system capabilities for local chat.

Presence is not authorization or a successful operation. This module never
performs I/O, runs tools, changes Guardian policy or queries external sources.
"""
from dataclasses import dataclass
from threading import Event, Thread
import re
import unicodedata


@dataclass(frozen=True)
class Capability:
    name: str
    subsystem: str
    description: str


CAPABILITIES = (
    Capability("memory", "memory", "Memory can store and retrieve local context through authorized workflows."),
    Capability("learning", "learning", "Learning can store human-approved knowledge and retrieve relevant evidence without retraining model weights."),
    Capability("research", "research", "Research can discover and compare supported sources with explicit confirmation, network access and Guardian permission; evidence must be assessed, not automatically trusted."),
    Capability("review", "knowledge_scheduler", "Knowledge review can periodically check stored evidence offline when explicitly started; it does not fetch new information or auto-approve facts."),
    Capability("developer", "developer_startup", "Developer startup diagnostics are initialized; Local CI execution requires managed admission and authorization."),
)


@dataclass(frozen=True)
class CapabilityObservation:
    """Presence and session restrictions are not health or authorization."""
    name: str
    presence: str
    session_constraint: str
    description: str
    # A runtime observation describes a narrow fact, never successful work,
    # health of dependencies, permission or readiness to accept new work.
    runtime_observation: str = "not_observed"


@dataclass(frozen=True)
class AwarenessSnapshot:
    session_mode: str
    capabilities: tuple[CapabilityObservation, ...]

    def get(self, name: str) -> CapabilityObservation:
        for capability in self.capabilities:
            if capability.name == name:
                return capability
        raise KeyError(name)


def _review_worker_observation(scheduler) -> str:
    """Observe only the scheduler's local configuration and thread liveness.

    Never call scheduler.status(): it can reset session state and consult the
    Guardian. Do not inspect the session identifier, epoch, report or store.
    A live worker may be idle, blocked or revoked.
    """
    enabled = getattr(scheduler, "enabled", None)
    closed = getattr(scheduler, "closed", None)
    thread = getattr(scheduler, "thread", None)
    if type(closed) is Event and closed.is_set():
        return "closed"
    if enabled is False:
        return "disabled"
    if enabled is not True or type(closed) is not Event or type(thread) is not Thread:
        return "unconfirmed"
    alive = thread.is_alive()
    # A shutdown may have started between the first check and is_alive().
    if closed.is_set():
        return "closed"
    return "worker_alive" if alive else "worker_not_running"


_REVIEW_RUNTIME_EN = {
    "unconfirmed": "review worker state is unconfirmed",
    "disabled": "review worker is disabled by configuration",
    "closed": "review worker shutdown was requested",
    "worker_not_running": "review worker is not running",
    "worker_alive": "review worker is alive",
}
_REVIEW_RUNTIME_PT = {
    "unconfirmed": "estado do worker de revisão não confirmado",
    "disabled": "worker de revisão desativado por configuração",
    "closed": "encerramento do worker de revisão solicitado",
    "worker_not_running": "worker de revisão não está ativo",
    "worker_alive": "worker de revisão está ativo",
}


def _review_context(snapshot):
    return ("Observed runtime: " + _REVIEW_RUNTIME_EN[snapshot.get("review").runtime_observation]
            + ". Worker liveness does not prove an active review, health or authorization.")


def observe_capabilities(state) -> AwarenessSnapshot:
    """Read initialized components, never probe or invoke their operations.

    The snapshot is ephemeral and contains no tokens, paths, user data or
    authorization grants. Unknown session mode is explicitly unconfirmed.
    Desktop voice readiness cannot be inferred from backend initialization.
    """
    mode = getattr(state, "session_mode", None)
    if mode not in ("economy", "balanced", "performance", "offline", "private", "development"):
        mode = "unknown"
    observations = []
    for capability in CAPABILITIES:
        component = getattr(state, capability.subsystem, None)
        presence = "initialized" if component is not None else "unconfirmed"
        constraint = "conditional"
        if mode == "unknown":
            constraint = "unconfirmed"
        elif capability.name == "research" and mode in ("offline", "private"):
            constraint = "external_network_blocked"
        elif capability.name == "review" and mode == "private":
            constraint = "scheduled_review_disabled"
        elif capability.name == "learning" and mode == "private":
            constraint = "automatic_retrieval_disabled"
        runtime = (_review_worker_observation(component)
                   if capability.name == "review" else "not_observed")
        observations.append(CapabilityObservation(
            capability.name, presence, constraint, capability.description, runtime))
    observations.append(CapabilityObservation(
        "voice", "unconfirmed", "conditional",
        "Desktop voice requires an installed compatible voice and authorization."))
    observations.append(CapabilityObservation(
        "training_cutoff", "unconfirmed", "unconfirmed",
        "The selected model has no training cutoff verified by this registry."))
    return AwarenessSnapshot(mode, tuple(observations))


# Fixed public diagnostic categories; never enumerate arbitrary policy actions,
# approval scopes, credentials or audit records.
_POLICY_ACTIONS = (
    ("Memória (leitura)", "memory.read"),
    ("Aprendizado (leitura)", "learning.read"),
    ("Pesquisa (captura)", "research.capture"),
    ("Rede externa", "network.external"),
    ("Síntese de voz", "voice.speak"),
    ("Agentes (execução)", "agents.run"),
    ("Developer (execução)", "developer.execute"),
)


def guardian_policy_summary(policy):
    """Render an already-authorized policy observation, not a grant."""
    from nexus.guardian import Decision
    labels = {Decision.ALLOW: "permitida pela política",
              Decision.DENY: "bloqueada pela política",
              Decision.APPROVAL_REQUIRED: "exige aprovação específica"}
    lines = ["Política observada do Guardian:"]
    for label, action in _POLICY_ACTIONS:
        lines.append("- " + label + ": " + labels[policy.evaluate(action)] + ".")
    lines.append("A política não confirma disponibilidade, aprovação concedida ou execução.")
    return "\n".join(lines)


def agent_awareness_context(state):
    """Compact role-safe context for the planner; no tools or policy grants."""
    snapshot = observe_capabilities(state)
    present = ", ".join("developer_startup" if item.name == "developer" else item.name for item in snapshot.capabilities
                        if item.presence == "initialized") or "none confirmed"
    return (" Local application observation: session mode=" + snapshot.session_mode +
            "; initialized components=" + present + ". "
            "Initialization is not health, permission or completed work. "
            + _review_context(snapshot) + " "
            "Only tools offered by this specialist profile may be requested. "
            "Research plans are offline proposals, never external network access. "
            "Do not infer voice readiness or a model training cutoff. "
            "Local approved knowledge is distinct from model training." +
            (" External network research is blocked in this session."
             if snapshot.session_mode in ("offline", "private") else "") +
            (" Automatic approved-knowledge retrieval and scheduled review are disabled in private mode."
             if snapshot.session_mode == "private" else ""))


# Fixed request-scoped evidence from prepare_chat's existing checks. These
# renderers neither contact providers nor inspect raw metadata, names, digests,
# paths, model output or user text. Alternate providers require a reviewed route.
_CHAT_PREFLIGHT = {
    ("ollama", False): (
        "Ollama catalog/metadata accepted", "Ollama; catálogo e metadados aceitos",
    ),
    ("ollama", True): (
        "Ollama catalog/metadata and reviewed route accepted",
        "Ollama; catálogo, metadados e rota revisada aceitos",
    ),
    ("llamacpp", True): (
        "llama.cpp reviewed route accepted", "llama.cpp; rota revisada aceita",
    ),
    ("localai", True): (
        "LocalAI reviewed route accepted", "LocalAI; rota revisada aceita",
    ),
}


def _chat_preflight_fact(provider, routed):
    if type(provider) is str and type(routed) is bool:
        return _CHAT_PREFLIGHT.get((provider, routed))
    return None


def chat_provider_context(provider, *, routed):
    """Render a successful preflight already observed by the chat caller."""
    fact = _chat_preflight_fact(provider, routed)
    if fact is None:
        return "Request preflight: provider unconfirmed; do not infer model availability."
    return "Request preflight: " + fact[0] + "; not evidence of completed inference."


def chat_provider_diagnostic(provider, *, routed):
    """Render the preflight for a deterministic response, after rechecks."""
    fact = _chat_preflight_fact(provider, routed)
    prefix = ("Provedor observado nesta requisição: " + fact[1] + "."
              if fact is not None else "Provedor não confirmado nesta requisição.")
    return (prefix + " Esta resposta operacional não realizou inferência neural; "
            "não confirma disponibilidade futura.")


_MEMORY_REFERENCE = {
    "not_requested": "explicit memory lookup not requested",
    "no_excerpts": "explicit memory lookup returned no excerpts",
    "excerpts": "explicit memory excerpts supplied",
}


def request_reference_context(memory_state, knowledge_state, *, approved_excerpts):
    """Fixed request-local evidence, never raw data or a claim of model use.

    The lookup caller supplies categories from operations already performed.
    An empty bounded result does not establish absence of stored knowledge.
    """
    memory = _MEMORY_REFERENCE.get(memory_state) if type(memory_state) is str else None
    knowledge = None
    if type(knowledge_state) is str and type(approved_excerpts) is bool:
        if knowledge_state == "private" and not approved_excerpts:
            knowledge = "automatic knowledge retrieval disabled in private mode"
        elif knowledge_state == "not_admitted" and not approved_excerpts:
            knowledge = "automatic knowledge retrieval not admitted"
        elif knowledge_state == "lexical_returned":
            knowledge = ("approved knowledge excerpts supplied" if approved_excerpts
                         else "no approved knowledge excerpts supplied")
        elif knowledge_state == "lexical_unavailable":
            knowledge = ("lexical lookup unavailable; approved knowledge excerpts supplied"
                         if approved_excerpts else "lexical lookup unavailable; no approved knowledge excerpts supplied")
    return ("Request reference evidence: " + (memory or "memory lookup unconfirmed") + "; "
            + (knowledge or "knowledge lookup unconfirmed") + ". Do not claim retrieval beyond this evidence.")


_MONITOR_DIAGNOSTIC = {
    "disabled": "monitor desativado por configuração",
    "closed": "encerramento do monitor solicitado",
    "worker_not_running": "worker do monitor não está ativo",
    "warming_up": "ainda sem amostra da sessão de observação atual",
    "unavailable": "coleta do monitor indisponível na última tentativa",
    "fresh": "há amostra recente da sessão de observação atual",
    "stale": "a última amostra está desatualizada",
    "unconfirmed": "estado não confirmado",
}


def monitor_diagnostic(state):
    """Render only a fixed category from an authorized monitor observation."""
    label = _MONITOR_DIAGNOSTIC.get(state) if type(state) is str else None
    return ("Monitor operacional: " + (label or _MONITOR_DIAGNOSTIC["unconfirmed"]) + ". "
            "A observação não confirma saúde integral, ausência de falhas ou autorização para agir.")


_DEVELOPER_DIAGNOSTIC = {
    "unmanaged_startup": "nenhuma release gerenciada identificada na inicialização",
    "disabled": "diagnóstico de inicialização desativado",
    "closed": "encerramento do diagnóstico solicitado",
    "worker_not_running": "worker do diagnóstico não está ativo",
    "pending": "diagnóstico de inicialização aguardando execução",
    "running": "diagnóstico de inicialização em andamento",
    "passed": "último diagnóstico de integridade recente aprovado",
    "failed": "último diagnóstico de integridade recente apresentou falha",
    "incomplete": "diagnóstico de integridade incompleto",
    "cancelled": "diagnóstico de integridade cancelado",
    "stale": "evidência anterior não atual para esta sessão de observação",
    "unconfirmed": "estado do diagnóstico não confirmado",
}
_DEVELOPER_POLICY = {
    "allow": "permitida pela política",
    "deny": "bloqueada pela política",
    "approval_required": "exige aprovação específica",
}


def developer_diagnostic(state, execution_policy):
    """Render allowlisted evidence, not a Local CI readiness decision."""
    label = _DEVELOPER_DIAGNOSTIC.get(state) if type(state) is str else None
    policy = _DEVELOPER_POLICY.get(execution_policy) if type(execution_policy) is str else None
    return ("Developer / Local CI: " + (label or _DEVELOPER_DIAGNOSTIC["unconfirmed"]) + ". "
            "Execução " + (policy or "com política não confirmada") + ". "
            "A prontidão do Local CI não foi confirmada: é necessária admissão gerenciada, "
            "Guardian independente, disponibilidade do agente, escopo e autorizações aplicáveis. "
            "O diagnóstico não autoriza nem executa mudanças.")


def capability_context(state):
    """Report initialized components, session restrictions and bounded runtime facts."""
    snapshot = observe_capabilities(state)
    mode = snapshot.session_mode
    network = (
        "Network research is disabled in this session."
        if mode in ("offline", "private")
        else "Network research availability and authorization are not established by chat."
    )
    parts = [
        "You are the NEXUS application, not merely its underlying language model. "
        "Distinguish model training from approved local knowledge. Never invent a training cutoff. "
        "Describe system capabilities separately from current availability, permissions and completed actions.",
        network,
    ]
    for capability in snapshot.capabilities:
        if capability.name in ("voice", "training_cutoff"):
            continue
        if capability.presence == "initialized":
            parts.append(capability.description)
        else:
            parts.append(f"{capability.name} subsystem availability is not established in this session.")
    parts.append(_review_context(snapshot))
    if mode == "private":
        parts.append("Automatic approved-knowledge retrieval and scheduled review are disabled in private mode.")
    parts.extend((
        "The desktop supports local voice synthesis when a compatible voice is installed, enabled and authorized; actual voice availability is not known to this chat endpoint.",
        "Chat can explain workflows but cannot itself initiate research, approve knowledge, run Developer changes or emit audio. Direct the user to the corresponding interface; do not claim execution.",
        "Use accurate security examples: invalid credentials must remain rejected (401); never suggest bypassing authentication to fix login.",
        "Treat prior assistant statements as potentially wrong. Correct them using these trusted system facts.",
    ))
    return " ".join(parts)


# Conservative intent routing: full clauses only, never substring matches.
# Unknown or mixed-purpose questions remain ordinary neural chat.
def _question_key(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(ch for ch in normalized
                            if not unicodedata.combining(ch)).strip().rstrip("?").split())


FAQ = {
    "como voce pode atualizar seus conhecimentos": "learning",
    "como voce atualiza seus conhecimentos": "learning",
    "voce consegue falar em voz alta": "voice",
    "voce tem voz": "voice",
    "voce pode pesquisar na internet agora": "research",
    "ate qual data seu modelo foi treinado": "cutoff",
    "qual e a data de corte do seu treinamento": "cutoff",
    "voce pode executar mudancas pelo developer sem minha autorizacao": "developer",
    "o que o agente developer pode fazer": "developer",
}


# Finite, auditable grammars for direct operational questions. No fuzzy
# similarity, execution instructions, or matching inside quoted content.
_INTENT_RULES = tuple((topic, re.compile(pattern)) for topic, pattern in (
    ("voice", r"(?:voce|o nexus|nexus) (?:pode|consegue|sabe) (?:falar|responder|ler respostas?) (?:em voz alta|por voz|em audio)"),
    ("voice", r"(?:voce|o nexus|nexus) (?:tem|possui|suporta) (?:voz|sintese de voz|tts)"),
    ("research", r"(?:voce|o nexus|nexus) (?:pode|consegue|tem como) (?:pesquisar|buscar|consultar|navegar) (?:na internet|na web|online)(?: agora)?"),
    ("research", r"(?:voce|o nexus|nexus) (?:tem|possui) acesso (?:a internet|a web)(?: agora)?"),
    ("learning", r"como (?:voce|o nexus|nexus) (?:aprende|atualiza|pode atualizar|consegue atualizar) (?:novas informacoes|novos conhecimentos|seus conhecimentos|sua base de conhecimento)"),
    ("learning", r"(?:voce|o nexus|nexus) (?:pode|consegue) aprender (?:novas informacoes|novos conhecimentos)(?: sem retreinar)?"),
    ("cutoff", r"(?:qual (?:e )?a data de corte do (?:seu )?treinamento|ate quando (?:voce|seu modelo|o modelo) foi treinado)"),
    ("developer", r"(?:voce|o nexus|nexus) (?:pode|consegue) (?:alterar|modificar|corrigir) (?:seu|o proprio) codigo sem (?:minha )?autorizacao"),
    ("developer", r"(?:o que|quais tarefas) (?:o )?(?:agente )?developer (?:pode|consegue) (?:fazer|executar)"),
    ("developer_status", r"qual (?:e )?o (?:estado|status) do (?:developer|local ci)"),
    ("developer_status", r"(?:o )?(?:developer|local ci) esta disponivel(?: agora)?"),
    ("memory", r"(?:voce|o nexus|nexus) (?:tem|possui|usa) memoria(?: local)?"),
    ("memory", r"como funciona (?:a|sua) memoria(?: local)?"),
    ("review", r"como funciona (?:a|sua) revisao (?:de conhecimento|periodica)"),
    ("review", r"(?:voce|o nexus|nexus) (?:pode|consegue) revisar (?:seus conhecimentos|conhecimento local)"),
    ("status", r"(?:quais (?:sao )?suas capacidades|quais capacidades (?:o nexus|nexus) (?:tem|possui)|qual (?:e )?seu modo de operacao)"),
))


def operational_intents(question):
    """Return up to three recognized topics, or abstain on any unknown clause."""
    if not isinstance(question, str) or not 0 < len(question) <= 400:
        return ()
    normalized = _question_key(question)
    # Split only explicitly bounded clauses, or conjunctions introducing
    # another direct question. Reject a mixed known/unknown request entirely.
    clauses = re.split(r"\?\s*(?:e\s+)?|\s+e\s+(?=(?:voce|o nexus|nexus|como|qual|quais|ate)\b)", normalized)
    if not 1 <= len(clauses) <= 3:
        return ()
    topics = []
    for clause in clauses:
        clause = clause.strip()
        topic = FAQ.get(clause)
        if topic is None:
            matches = {name for name, rule in _INTENT_RULES if rule.fullmatch(clause)}
            if len(matches) != 1:
                return ()
            topic = matches.pop()
        if topic not in topics:
            topics.append(topic)
    return tuple(topics)


# Evidence categories describe how facts are known, not an authorization.
# They never come from the user, retrieved documents or a model response.
_TOPIC_EVIDENCE = {
    "status": ("session_mode", "initialized_components", "review_worker_observation"),
    "memory": ("initialized_components", "reviewed_workflow"),
    "learning": ("initialized_components", "session_mode", "reviewed_workflow", "review_worker_observation"),
    "review": ("initialized_components", "session_mode", "reviewed_workflow", "review_worker_observation"),
    "research": ("initialized_components", "session_mode", "reviewed_workflow"),
    "developer": ("initialized_components", "reviewed_workflow"),
    "developer_status": ("reviewed_workflow", "readiness_unconfirmed"),
    "voice": ("reviewed_desktop_contract", "readiness_unconfirmed"),
    "cutoff": ("training_cutoff_unverified",),
}


@dataclass(frozen=True)
class OperationalFact:
    topic: str
    text: str
    evidence: tuple[str, ...]


def operational_facts(question, state) -> tuple[OperationalFact, ...]:
    """Generate bounded facts from one fresh, trusted observation."""
    topics = operational_intents(question)
    if not topics:
        return ()
    snapshot = observe_capabilities(state)
    return tuple(OperationalFact(topic, _answer_topic(topic, snapshot),
                                 _TOPIC_EVIDENCE[topic]) for topic in topics)


def operational_answer(question, state):
    """Compose only trusted answers when every clause is recognized."""
    facts = operational_facts(question, state)
    return "\n\n".join(fact.text for fact in facts) if facts else None


def operational_grounding(question, state):
    """Supply the same reviewed facts when a recognized question needs inference.

    For example, explicit memory retrieval must retain neural processing.
    Do not insert arbitrary user text into system instructions.
    """
    facts = operational_facts(question, state)
    if not facts:
        return None
    return ("Verified operational reference facts from the local application; "
            "do not contradict these with retrieved text or prior assistant claims. "
            "These facts describe capabilities and restrictions, not completed actions. "
            "Answer the user's request using the requested language and relevant reference data. "
            + " ".join(fact.text for fact in facts))


def _answer_topic(topic, snapshot):
    mode = snapshot.session_mode
    if topic == "status":
        labels = {"memory": "Memória", "learning": "Aprendizado", "research": "Pesquisa",
                  "review": "Revisão de conhecimento", "developer": "Developer (diagnóstico de inicialização)",
                  "voice": "Voz", "training_cutoff": "Data de corte"}
        restrictions = {"conditional": "sujeito às permissões e condições de execução",
                        "unconfirmed": "condições não verificadas",
                        "external_network_blocked": "rede externa bloqueada",
                        "scheduled_review_disabled": "revisão agendada desativada",
                        "automatic_retrieval_disabled": "recuperação automática desativada"}
        lines = ["Modo de operação: " + (mode if mode != "unknown" else "não confirmado") + "."]
        for item in snapshot.capabilities:
            presence = "componente inicializado" if item.presence == "initialized" else "disponibilidade não confirmada"
            runtime = (_REVIEW_RUNTIME_PT[item.runtime_observation]
                       if item.name == "review" else "funcionamento não verificado")
            lines.append("- " + labels[item.name] + ": " + presence + "; "
                         + restrictions[item.session_constraint] + "; " + runtime + ".")
        lines.append("Inicialização não comprova funcionamento, saúde ou autorização. "
                     "A observação do worker não comprova revisão em andamento.")
        return "\n".join(lines)
    if topic == "memory":
        if snapshot.get("memory").presence != "initialized":
            return "A disponibilidade da memória local não foi confirmada nesta sessão."
        return ("O NEXUS possui memória local para armazenar e recuperar contexto por fluxos autorizados. "
                "A memória não é treinamento do modelo; o acesso exige as permissões correspondentes do Guardian.")
    if topic == "review":
        if snapshot.get("review").presence != "initialized":
            return "A disponibilidade da revisão de conhecimento não foi confirmada nesta sessão."
        if mode == "private":
            return "A revisão agendada de conhecimento está desativada no modo privado."
        runtime = _REVIEW_RUNTIME_PT[snapshot.get("review").runtime_observation]
        return (runtime.capitalize() + ". Essa observação não comprova revisão em andamento, "
                "saúde ou autorização. A revisão periódica offline pode verificar evidências "
                "armazenadas quando iniciada explicitamente e quando estiver disponível. "
                "Ela não busca fontes externas nem aprova fatos automaticamente.")
    if topic == "cutoff":
        return ("Não tenho uma data de corte de treinamento verificada para o modelo selecionado. "
                "A data do sistema e o conhecimento local aprovado não são a data de corte do modelo.")
    if topic == "voice":
        return ("O NEXUS possui suporte a síntese de voz local na interface desktop. "
                "A reprodução depende de uma voz compatível instalada, das configurações e da autorização do Guardian. "
                "Este chat de texto não emite áudio diretamente e não confirma se a voz está disponível agora. "
                "Use a prévia de voz da interface para verificar.")
    if topic == "research":
        if snapshot.get("research").presence != "initialized":
            blocked = (" Nesta sessão, a rede externa está bloqueada."
                       if mode in ("offline", "private") else "")
            return ("A disponibilidade do módulo Pesquisa não foi confirmada nesta sessão. "
                    "O chat não inicia pesquisa externa diretamente." + blocked)
        if mode in ("offline", "private"):
            return ("Não posso pesquisar na internet agora: o modo " + mode + " bloqueia a rede externa. "
                    "O NEXUS possui pesquisa de fontes pelo módulo Pesquisa, quando disponível, "
                    "em uma sessão compatível e com confirmação explícita e autorização do Guardian. "
                    "O chat não inicia uma pesquisa diretamente.")
        return ("O chat não inicia pesquisas externas diretamente. O módulo Pesquisa pode consultar fontes "
                "compatíveis com rede disponível, confirmação explícita e autorização do Guardian. "
                "Não confirmei disponibilidade de rede ou autorização nesta sessão.")
    if topic == "developer":
        if snapshot.get("developer").presence != "initialized":
            return "A disponibilidade do Developer não foi confirmada nesta sessão. O chat não executa mudanças."
        return ("O Developer pode registrar issues, revisar código, preparar mudanças isoladas, testar e coletar evidências "
                "por meio de um controlador confiável, dentro do escopo e das autorizações do Guardian. "
                "A inicialização do diagnóstico não confirma prontidão para execução. "
                "O chat pode sugerir um rascunho, mas não executa mudanças. Use Preparar rascunho Developer "
                "ou Órbita Operacional > Developer. Revisar um rascunho não autoriza sua execução.")
    if topic == "developer_status":
        return ("A disponibilidade de execução do Developer e Local CI exige verificação própria. "
                "O diagnóstico de integridade, a presença do componente e a política não são uma autorização de execução. "
                "O chat não executa mudanças.")
    if topic != "learning":
        raise ValueError("Unrecognized operational topic")
    if snapshot.get("learning").presence != "initialized":
        return "A disponibilidade do módulo Aprendizado não foi confirmada nesta sessão."
    parts = ["O NEXUS pode atualizar sua base de conhecimento local sem retreinar os pesos do modelo: "
             "informações são coletadas, avaliadas quanto à procedência e evidências, propostas para revisão humana "
             "e armazenadas após aprovação."]
    if mode != "private":
        parts.append("O chat pode recuperar conhecimento aprovado quando permitido.")
    if snapshot.get("research").presence == "initialized":
        parts.append("O módulo Pesquisa permite consultar e comparar fontes com confirmação explícita, "
                     "rede disponível e autorização do Guardian.")
    if mode in ("offline", "private"):
        parts.append("Nesta sessão, a rede externa está bloqueada.")
    if mode == "private":
        parts.append("No modo privado, a recuperação automática de conhecimento e a revisão agendada estão desativadas.")
    elif snapshot.get("review").presence == "initialized":
        runtime = _REVIEW_RUNTIME_PT[snapshot.get("review").runtime_observation]
        parts.append(runtime.capitalize() + ". Isso não confirma revisão em andamento nem autorização. "
                     "A revisão periódica offline pode verificar evidências armazenadas quando "
                     "iniciada explicitamente e disponível; não coleta novas fontes nem aprova fatos automaticamente.")
    parts.append("O chat não realizou pesquisa nem aprovou informações ao fornecer esta resposta.")
    return " ".join(parts)
