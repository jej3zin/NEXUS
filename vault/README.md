# Memória narrativa do NEXUS

Registro inicial consolidado em 2026-12-01, por solicitação do fundador. Este vault contém Markdown humano-legível, versionável e portável. Não é uma cópia do SQLite operacional nem concede permissões aos agentes.

## Índice
- [Perfil do fundador](01-Personal/Perfil-do-Fundador.md)
- [Preferências e colaboração](01-Personal/Preferencias-e-Colaboracao.md)
- [Identidade e direção](03-Projects/NEXUS-Identidade-e-Direcao.md)
- [Arquitetura e estado](03-Projects/NEXUS-Arquitetura-e-Estado.md)
- [Decisões oficiais](04-Decisions/NEXUS-Decisoes-Oficiais.md)
- [História e marcos](05-Experiences/NEXUS-Historia-e-Marcos.md)
- [Agentes e evolução NX](06-Agents/NEXUS-Agentes-e-Evolucao.md)
- [Roadmap NV2](07-Research/NEXUS-NV2.md)
- [Ambiente técnico](02-Knowledge/Ambiente-Tecnico-do-Fundador.md)

## Ampliação aprovada em 2026-12-01
- [Objetivos-e-Ambicoes](01-Personal/Objetivos-e-Ambicoes.md)
- [Principios-e-Valores](01-Personal/Principios-e-Valores.md)
- [Perfil-de-Aprendizado](01-Personal/Perfil-de-Aprendizado.md)
- [Preferencias-de-Decisao](01-Personal/Preferencias-de-Decisao.md)
- [Feedback-do-Fundador](01-Personal/Feedback-do-Fundador.md)
- [Limites-e-Privacidade](01-Personal/Limites-e-Privacidade.md)
- [Constituicao-NEXUS](04-Decisions/Constituicao-NEXUS.md)
- [Missao-Visao-e-Valores](03-Projects/Missao-Visao-e-Valores.md)
- [Autoconhecimento](06-Agents/Autoconhecimento.md)
- [Erros-e-Licoes-Aprendidas](05-Experiences/Erros-e-Licoes-Aprendidas.md)
- [Hipoteses-e-Descobertas](07-Research/Hipoteses-e-Descobertas.md)
- [Linhagem-NX](06-Agents/Linhagem-NX.md)
- [Objetivos-de-Longo-Prazo](03-Projects/Objetivos-de-Longo-Prazo.md)
- [Indicadores-de-Evolucao](06-Agents/Indicadores-de-Evolucao.md)
- [Questoes-em-Aberto](07-Research/Questoes-em-Aberto.md)
- [Classificacao-e-Metadados-de-Memoria](02-Knowledge/Classificacao-e-Metadados-de-Memoria.md)
- [Ciclo-de-Aprendizado-Continuo](06-Agents/Ciclo-de-Aprendizado-Continuo.md)

## Segunda ampliação aprovada em 2026-12-01
- [Carta-do-Fundador](01-Personal/Carta-do-Fundador.md)
- [Legado-do-Fundador](05-Experiences/Legado-do-Fundador.md)
- [Decisoes-Rejeitadas](04-Decisions/Decisoes-Rejeitadas.md)
- [Diario-Espectral](05-Experiences/Diario-Espectral.md)
- [Mapa-de-Competencias](06-Agents/Mapa-de-Competencias.md)
- [Diretrizes-de-Evolucao](06-Agents/Diretrizes-de-Evolucao.md)
- [Sistemas-Estrategicos](03-Projects/Sistemas-Estrategicos.md)

## Terceira ampliação aprovada em 2026-12-01
- [Estrategias-Comprovadas](02-Knowledge/Estrategias-Comprovadas.md)
- [Limitacoes-Conhecidas](06-Agents/Limitacoes-Conhecidas.md)
- [Historico-de-Experimentos](07-Research/Historico-de-Experimentos.md)
- [Conhecimentos-Contraditorios](02-Knowledge/Conhecimentos-Contraditorios.md)
- [Padroes-Identificados](02-Knowledge/Padroes-Identificados.md)
- [Estado-de-Continuidade](06-Agents/Estado-de-Continuidade.md)
- [Divida-Tecnica-e-Cognitiva](03-Projects/Divida-Tecnica-e-Cognitiva.md)
- [Arquitetura-Cognitiva-e-Continuidade](03-Projects/Arquitetura-Cognitiva-e-Continuidade.md)

## Organização
00-Inbox: entradas provisórias; 01-Personal: perfil e preferências; 02-Knowledge: conhecimento verificável; 03-Projects: projetos; 04-Decisions: decisões; 05-Experiences: experiências e cronologia; 06-Agents: agentes; 07-Research: pesquisas; 99-Archive: registros históricos. Pastas sem conteúdo ainda podem ser criadas conforme necessidade. Os arquivos anteriores em 00-Inbox permanecem intactos.

## Proveniência e manutenção
- Distinguir declaração do fundador, observação técnica, proposta, hipótese e estado verificado.
- Registrar autoria, data, referência, revisão e motivo de alteração; nunca inventar dados nem transformar sugestão em decisão oficial.
- Confirmar divergências com o fundador; uma nota não concede autorização de execução, rede, acesso ou alteração.
- Não registrar senhas, tokens, credenciais ou dados pessoais desnecessários. Acesso ao repositório privado não elimina riscos de exposição no histórico Git. Não publicar este vault nem enviá-lo a terceiros sem consentimento específico.
- Atualizar por adição/versionamento quando apropriado; respeitar pedidos de correção e exclusão, observando que remoção de arquivo não apaga automaticamente histórico Git.
- Referência operacional Foundation: `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation/nexus.db`. O intercâmbio gerenciado exporta notas existentes para `Vault/NEXUS-managed/` ao lado do banco, com identificador e digest, e só reimporta exportações rastreadas mediante confirmação (ver `apps/backend/nexus/memory_vault.py`). Este vault de repositório NÃO é automaticamente indexado pelo aplicativo. Importação/registro local exige fluxo suportado e autorização explícita; nunca fabricar IDs/digests ou alterar diretamente o banco para contornar o Guardian.
