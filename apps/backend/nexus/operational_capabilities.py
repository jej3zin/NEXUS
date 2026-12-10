"""Trusted, bounded descriptions of system capabilities for local chat.

Presence is not authorization or a successful operation. This module never
performs I/O, runs tools, changes Guardian policy or queries external sources.
"""
from dataclasses import dataclass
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
    Capability("developer", "agents", "Developer workflows can prepare isolated changes, test and collect evidence through the appropriate trusted controller and authorization."),
)


@dataclass(frozen=True)
class CapabilityObservation:
    """Presence and session restrictions are not health or authorization."""
    name: str
    presence: str
    session_constraint: str
    description: str


@dataclass(frozen=True)
class AwarenessSnapshot:
    session_mode: str
    capabilities: tuple[CapabilityObservation, ...]

    def get(self, name: str) -> CapabilityObservation:
        for capability in self.capabilities:
            if capability.name == name:
                return capability
        raise KeyError(name)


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
        presence = ("initialized" if getattr(state, capability.subsystem, None) is not None
                    else "unconfirmed")
        constraint = "conditional"
        if mode == "unknown":
            constraint = "unconfirmed"
        elif capability.name == "research" and mode in ("offline", "private"):
            constraint = "external_network_blocked"
        elif capability.name == "review" and mode == "private":
            constraint = "scheduled_review_disabled"
        elif capability.name == "learning" and mode == "private":
            constraint = "automatic_retrieval_disabled"
        observations.append(CapabilityObservation(
            capability.name, presence, constraint, capability.description))
    observations.append(CapabilityObservation(
        "voice", "unconfirmed", "conditional",
        "Desktop voice requires an installed compatible voice and authorization."))
    observations.append(CapabilityObservation(
        "training_cutoff", "unconfirmed", "unconfirmed",
        "The selected model has no training cutoff verified by this registry."))
    return AwarenessSnapshot(mode, tuple(observations))


def capability_context(state):
    """Report only initialized components and the known session restriction."""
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
    if mode == "private":
        parts.append("Automatic approved-knowledge retrieval and scheduled review are disabled in private mode.")
    parts.extend((
        "The desktop supports local voice synthesis when a compatible voice is installed, enabled and authorized; actual voice availability is not known to this chat endpoint.",
        "Chat can explain workflows but cannot itself initiate research, approve knowledge, run Developer changes or emit audio. Direct the user to the corresponding interface; do not claim execution.",
        "Use accurate security examples: invalid credentials must remain rejected (401); never suggest bypassing authentication to fix login.",
        "Treat prior assistant statements as potentially wrong. Correct them using these trusted system facts.",
    ))
    return " ".join(parts)


# Deliberately narrow FAQ routing. Do not intercept arbitrary technical
# questions, quoted text, compound requests, or instructions.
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


def operational_answer(question, state):
    """Answer recognized standalone questions without relying on model claims."""
    if len(question) > 200:
        return None
    topic = FAQ.get(_question_key(question))
    if topic is None:
        return None
    snapshot = observe_capabilities(state)
    mode = snapshot.session_mode
    if topic == "cutoff":
        return ("Não tenho uma data de corte de treinamento verificada para o modelo selecionado. "
                "A data do sistema e o conhecimento local aprovado não são a data de corte do modelo.")
    if topic == "voice":
        return ("O NEXUS possui suporte a síntese de voz local na interface desktop. "
                "A reprodução depende de uma voz compatível instalada, das configurações e da autorização do Guardian. "
                "Este chat de texto não emite áudio diretamente e não confirma se a voz está disponível agora. "
                "Use a prévia de voz da interface para verificar.")
    if topic == "research":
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
                "O chat pode sugerir um rascunho, mas não executa mudanças. Use Preparar rascunho Developer "
                "ou Órbita Operacional > Developer. Revisar um rascunho não autoriza sua execução.")
    if snapshot.get("learning").presence != "initialized":
        return "A disponibilidade do módulo Aprendizado não foi confirmada nesta sessão."
    parts = ["O NEXUS pode atualizar sua base de conhecimento local sem retreinar os pesos do modelo: "
             "informações são coletadas, avaliadas quanto à procedência e evidências, propostas para revisão humana "
             "e armazenadas após aprovação. O chat pode recuperar conhecimento aprovado quando permitido."]
    if snapshot.get("research").presence == "initialized":
        parts.append("O módulo Pesquisa permite consultar e comparar fontes com confirmação explícita, "
                     "rede disponível e autorização do Guardian.")
    if mode in ("offline", "private"):
        parts.append("Nesta sessão, a rede externa está bloqueada.")
    if mode == "private":
        parts.append("No modo privado, a recuperação automática de conhecimento e a revisão agendada estão desativadas.")
    elif snapshot.get("review").presence == "initialized":
        parts.append("A revisão periódica offline, quando iniciada explicitamente, verifica evidências armazenadas; "
                     "não coleta novas fontes nem aprova fatos automaticamente.")
    parts.append("O chat não realizou pesquisa nem aprovou informações ao fornecer esta resposta.")
    return " ".join(parts)
