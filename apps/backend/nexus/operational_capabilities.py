"""Trusted, bounded descriptions of system capabilities for local chat.

Presence is not authorization or a successful operation. This module never
performs I/O, runs tools, changes Guardian policy or queries external sources.
"""
from dataclasses import dataclass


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


def capability_context(state):
    """Report only initialized components and the known session restriction."""
    mode = getattr(state, "session_mode", None)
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
    for capability in CAPABILITIES:
        if getattr(state, capability.subsystem, None) is not None:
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
