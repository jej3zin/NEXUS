# NEXUS — Registro de pesquisa futura: Blood, Freenet e Hyphanet

- Data da decisão: 31/12/2026
- Estado: interesse e registro documental aprovados por Hamdom; pesquisa experimental e adoção não homologadas.
- Janela: após a conclusão e homologação da lista prioritária de independência operacional.
- Escopo atual: anotações; nenhum desenvolvimento, instalação, integração, migração, benchmark ou publicação de dados autorizado por este registro.

## Objetivos

Investigar eficiência de componentes locais, redes descentralizadas opcionais, colaboração entre instalações e preservação de conhecimento, sem comprometer o funcionamento offline, o controle humano e a arquitetura Foundation existente.

## Projetos distintos

| Projeto | Finalidade | Aplicação candidata no NEXUS |
| --- | --- | --- |
| [Blood](https://blood-lang.org/) | Linguagem de sistemas emergente | Pesquisa textual, indexação, processamento JSON, compressão e manutenção, em utilitários isolados |
| [Freenet](https://freenet.org/) | Nova plataforma descentralizada de aplicações, baseada em Rust e contratos WebAssembly | Comunicação, sincronização e distribuição de conhecimento e atualizações assinadas |
| [Hyphanet](https://www.hyphanet.org/) | Projeto anteriormente denominado Freenet, voltado ao armazenamento e publicação distribuídos | Descoberta e preservação seletiva de conteúdos autorizados, por conector independente |

O novo Freenet e Hyphanet são projetos diferentes e não devem ser tratados como protocolos intercambiáveis. Complementam, mas não substituem automaticamente, a proposta de distribuição BitTorrent da biblioteca.

## Backlog experimental proposto (não iniciado)

| ID | Projeto | Experimento futuro |
| --- | --- | --- |
| BLD-01 | Blood | Verificar maturidade, licença, cadeia de ferramentas e compilação no EndeavourOS |
| BLD-02 | Blood | Comparar busca e indexação com a implementação existente, usando dados sintéticos ou autorizados |
| BLD-03 | Blood | Comparar JSON, compressão e varredura por tempo, CPU, RAM, correção e estabilidade |
| FNT-01 | Freenet | Avaliar protocolo, API, instalação isolada e desligamento completo |
| FNT-02 | Freenet | Comunicação autorizada entre duas instalações de teste |
| FNT-03 | Freenet | Distribuição de conhecimento público ou com licença de redistribuição, com proveniência |
| FNT-04 | Freenet | Distribuição de atualizações assinadas, sem execução automática de conteúdo recebido |
| FNT-05 | Freenet | Estudar colaboração computacional; exige protocolo adicional, isolamento e limites |
| HYP-01 | Hyphanet | Avaliar arquitetura, requisitos, maturidade, disponibilidade e privacidade real |
| HYP-02 | Hyphanet | Avaliar recuperação seletiva de documentos autorizados em ambiente isolado |
| HYP-03 | Hyphanet | Estudar preservação distribuída e limites de retenção, revogação e remoção |

## Princípios e critérios para eventual adoção

- A instalação NEXUS permanece funcional offline, com identidade e memória locais. Rede opcional, desativada por padrão, com controles explícitos.
- Preservar Rust, Python, Tauri e SQLite como base atual. Blood não deve substituir o Guardian, criptografia, TLS ou componentes críticos enquanto maturidade, segurança e manutenção não forem comprovadas.
- Comparar resultados reproduzíveis no i5-13420H, RTX 2050 de 4 GB e EndeavourOS; medir também consumo de disco, energia e falhas. Benchmarks de terceiros não comprovam benefício no NEXUS; não presumir ganho de inferência.
- Guardian e PQD-001 permanecem obrigatórios: autorização granular, negação por padrão, revogação, auditoria, recibos e separação de privilégios. Nenhum conector contorna controles existentes.
- Dados recebidos são não confiáveis: validar integridade, origem, licença, conteúdo, malware e possíveis instruções maliciosas; isolar antes de indexar. Origem assinada não garante veracidade.
- Nunca publicar automaticamente memória pessoal, credenciais, dados privados, arquivos locais ou conteúdo sem autorização de redistribuição. Informar riscos de remoção difícil, metadados e privacidade; não prometer anonimato absoluto ou permanência.
- Limitar CPU, RAM, armazenamento e banda. Verificar isolamento, interrupção, recuperação e rollback. Atualizações exigem validação criptográfica por âncoras confiáveis e autorização conforme política.
- Nenhuma dependência experimental é requisito obrigatório para o Foundation. Aprovação futura separada para iniciar protótipos e, posteriormente, para adoção.

## Decisão de prioridade

A independência operacional do NEXUS mantém prioridade exclusiva. Este registro não muda o roadmap vigente, não autoriza alterar a instalação ativa ou o Launcher, não interfere na PR em homologação e não autoriza merge ou deploy. Os identificadores do backlog são propostas documentais, não marcos concluídos ou compromissos de calendário.

## Referências para auditoria futura

- Blood: https://blood-lang.org/
- Freenet (novo): https://freenet.org/ e https://github.com/freenet
- Hyphanet (antigo Freenet): https://www.hyphanet.org/

Características, APIs, versões, licenças e alegações de desempenho devem ser revalidadas nas fontes oficiais na ocasião da pesquisa. Não houve testes locais nesta etapa.
