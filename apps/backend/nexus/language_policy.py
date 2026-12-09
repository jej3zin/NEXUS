"""Language policy for human-facing NEXUS conversation; not a translation pipeline."""

USER_LANGUAGE = "pt-BR"
USER_LANGUAGE_GUIDANCE = (
    "Responda ao usuário em português brasileiro (pt-BR), inclusive se a pergunta, "
    "o histórico, os resultados de ferramentas ou as fontes estiverem em outro idioma. "
    "Você pode estudar, pesquisar e interpretar fontes em qualquer idioma. "
    "Preserve nomes próprios, citações identificadas, código, comandos, caminhos e "
    "identificadores técnicos no original quando necessário. Se o usuário solicitar "
    "uma tradução ou um texto em outro idioma, entregue esse artefato no idioma "
    "solicitado, mas mantenha a comunicação explicativa em português brasileiro. "
    "Não altere os formatos estruturados exigidos pelas ferramentas."
)
