# Roadmaps — continuidade e prioridades

Este índice organiza referências de planejamento, cópias preservadas e decisões históricas. Para conhecer o projeto antes de consultar os registros, utilize a [Wiki](../wiki/README.md). Datas, revisões de origem e blobs abaixo são parâmetros históricos e não certificam o estado do candidato atual.

O [mapa de conciliação documental R4](../editorial/reconciliation-r4.md) esclarece diferenças entre as referências, sem alterar o estado de snapshots, as prioridades ou gates.

Para orientação por domínio e conciliação de numeração, consulte a [navegação de roadmaps](navigation.md) e a [Biblioteca](../library/README.md). As cópias abaixo são preservadas.

**Registro autorizado pelo proprietário — 11/12/2026.** Preservação documental, local-first, sem antecipar merge ou implantação das PRs de origem.

Começar por [NCP-001](NCP-001.md), que descreve o caminho V1 → V4, as 24 regras NC-R01–NC-R24 e as oito provas de independência. O princípio final de continuidade foi aprovado pelo proprietário: **NEXUS deve poder continuar sem ChatGPT; nunca deve continuar contra a vontade do proprietário.**

| Cópia local | PR de origem | Revisão exata de origem | Blob Git |
|---|---|---|---|
| [NCP-001.md](NCP-001.md) | [#39](https://github.com/jej3zin/NEXUS/pull/39) | [b7d5497ea4ca](https://github.com/jej3zin/NEXUS/blob/b7d5497ea4ca760389df1a5b01a266d50dba10d6/docs/governance/NCP-001.md) | `49cf02c23e2d5dafbd5bbb0fde3ae232d64fdb0a` |
| [foundation-v2.0.0.md](foundation-v2.0.0.md) | [#126](https://github.com/jej3zin/NEXUS/pull/126) | [796c9f5de778](https://github.com/jej3zin/NEXUS/blob/796c9f5de778e1e109a82cb2745f4ceeea20ceeb/docs/architecture/foundation-v2.0.0.md) | `934a628e4ec029e91135d647bb54142f478e4690` |
| [foundation-v3.0.0.md](foundation-v3.0.0.md) | [#127](https://github.com/jej3zin/NEXUS/pull/127) | [97776a90e6cc](https://github.com/jej3zin/NEXUS/blob/97776a90e6cc2d7cb28413efdfe8e5c65169c99e/docs/architecture/foundation-v3.0.0.md) | `cb82bfac2094311cff15dff313d2ee8bdbb35352` |
| [foundation-v4.0.0.md](foundation-v4.0.0.md) | [#128](https://github.com/jej3zin/NEXUS/pull/128) | [674c26310af0](https://github.com/jej3zin/NEXUS/blob/674c26310af020709da6988b1be4c14f263c2425/docs/architecture/foundation-v4.0.0.md) | `bd1a968d4df05bf3dc96c7361ad4c639ea3c2613` |

As quatro cópias preservam os blobs originais, inclusive itens pendentes, propostas, critérios não executados e limitações. Não são prova de implementação, homologação, concessão de permissões ou autorização para iniciar V2/V3/V4. A prova de independência como gate adicional da V1 continua pendente de aprovação específica e reconciliação com #129/#39. Sugestões adicionais de defesa contra intrusões na V3 continuam pendentes de aceite específico.

A Constituição ([arquivo local](../../vault/04-Decisions/Constituicao-NEXUS.md)), a autoridade humana e o Guardian prevalecem. Para PQD-001, Mission e consolidação V1, consultar a PR [#129](https://github.com/jej3zin/NEXUS/pull/129) e sua revisão homologada quando disponível. O ELO e sua assinatura estão em [docs/identity/ELO.md](../identity/ELO.md).

**Fonte de verdade e atualização:** estes arquivos são snapshots documentais, não uma segunda linha de implementação. Alterações futuras dos roadmaps devem ser reconciliadas com as PRs/documentos canônicos, revisadas pelo proprietário e refletidas por atualização documental explícita deste índice e dos blobs. Não presumir sincronização automática ou tratar versões divergentes como decisões novas. Links relativos internos dos snapshots conservam o contexto original; para resolvê-los, consultar a revisão de origem indicada na tabela. Os textos estão disponíveis localmente após sincronizar a master; os links GitHub são referências opcionais. Não incluem código candidato, dependências, modelos, segredos ou backup completo de recuperação.

**Limite desta mudança:** apenas documentação em docs/roadmaps/. Nenhuma PR operacional mesclada, rebase, alteração de runtime, pipeline, modelo, permissão ou versão. A mudança do SHA da master deve ser considerada nas futuras reconciliações e verificações PQD, sem invalidar retrospectivamente evidências de candidatos fixados.

## Complemento NPE e referências offline da V1 (proposta de 11/12/2026)

[NPE-001 — Neuroplasticidade funcional e continuidade cognitiva](NPE-001.md) registra a auditoria estática, as lacunas, os níveis NPE-0–3 e os testes propostos, sem modificar os quatro snapshots anteriores. A revisão da master anterior à mudança não continha PQD-001 ou Mission em seus caminhos canônicos. As cópias abaixo preservam exatamente os blobs da PR [#129](https://github.com/jej3zin/NEXUS/pull/129), revisão `ae4e5e748ad0780ffe99c5a6b323ba15e94e1fc2`, em uma árvore separada para não interferir com a integração da V1.

| Cópia local | Blob original |
|---|---|
| [docs/governance/NEXUS-PQD-001.md](continuity-snapshots/v1/docs/governance/NEXUS-PQD-001.md) | `a08ee87b446cc7dfd548daa773392bf233365bc0` |
| [docs/architecture/nexus-mission.md](continuity-snapshots/v1/docs/architecture/nexus-mission.md) | `8ec75f62daa578a100854be19b6fab93cb08f601` |
| [docs/architecture/foundation-v1-consolidation.md](continuity-snapshots/v1/docs/architecture/foundation-v1-consolidation.md) | `fa6e78ae74b495174b60b2483f2659acab1df83c` |
| [docs/architecture/foundation-transition.md](continuity-snapshots/v1/docs/architecture/foundation-transition.md) | `808b59f2fb083aa6937b8ac6f33094cc7a05b97c` |
| [docs/guides/mvp-installation-recovery.md](continuity-snapshots/v1/docs/guides/mvp-installation-recovery.md) | `1906d1970f8b098d6606501770fb3fc6db1682b3` |

Os documentos mantêm seus links originais. O link do transition para README raiz pode ser resolvido pelo [README do repositório](../../README.md); referências a PRs, issues, código e artefatos ainda exigem exportação local própria. O arquivo de consolidação inclui histórico, não certificação do candidato atual. Não assumir que este conjunto é o pacote NCP completo. Verificar hashes com `git hash-object <arquivo>` e comparar com a tabela. Não alterar as cópias sem reconciliar sua fonte. Nenhum efeito de runtime, alteração do gate ou merge operacional.

[NCE-001 — Catálogo de capacidades e seleção independente de modelos](NCE-001.md): diretriz conceitual aprovada em 11/12/2026, avaliação supervisionada de modelos, independência de fornecedores e continuidade legal; sem alteração operacional.


## Decisão do proprietário — encerramento da expansão conceitual

**Aprovada pelo proprietário nesta rodada.** A arquitetura e os roadmaps já definidos são suficientes para avançar. Congelar a inclusão de novas funcionalidades conceituais; priorizar a finalização das implementações aprovadas, integração, correções, auditoria, otimização, testes e homologação. Ideias futuras devem ser registradas para revisão posterior, não incorporadas automaticamente ao escopo atual. Exceções: defeitos, segurança, regressões e requisitos indispensáveis identificados por evidência, sujeitos ao controle de mudanças e às autorizações vigentes.

Ordem de trabalho: reconciliar backlog e dependências → finalizar implementação → validar componentes e integração frontend/backend → auditar e corrigir → repetir regressões → homologar → merge/release autorizados. Comprovar autoconhecimento funcional, aprendizado, autodesenvolvimento supervisionado, resistência (8h/24h/72h conforme critérios aplicáveis e aprovação), independência offline, recuperação e eficiência. Preservar os gates PQD existentes e distinguir testes adicionais propostos de requisitos já homologados; não antecipar V2–V4 nem impor novos gates por este registro. Nunca declarar conclusão sem evidência do candidato exato.

Princípios permanentes de direção:
- Primeiro, construir uma inteligência confiável. Depois, torná-la extraordinariamente competente.
- Ser eficiente por necessidade, poderoso por evolução e escalável por arquitetura.
- **Menos promessas, mais capacidades demonstradas.**

Este registro não concede autorização de merge, implantação, treinamento, alteração de permissões ou início de versões futuras. Reconciliar com #129, #39, #126 e NCP/NPE/NCE. Nenhum código ou candidato ativo é alterado.