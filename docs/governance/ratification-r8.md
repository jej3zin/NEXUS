# Deliberação institucional R8 — preparação de ratificação

**Estado:** proposta de revisão documental; sem ratificação automática, alteração de runtime ou aprovação de merge. Data: 01/01/2027. Base: `c578a6ed066565fbf7ee00a5ea1a0c1f71a9fe89`. Registro histórico; a deliberação posterior está em [R13](ratification-r13.md).

## Referências fixadas

- [Constituição vigente de 01/12/2026](../../vault/04-Decisions/Constituicao-NEXUS.md), blob Git `f4efbabed31f229feb401da17d01607837083f11`.
- [Minuta R2, 12 artigos](constitution-r2-draft.md), blob Git `c988fb49e348d28923ba02b2c89edd18ddc1020b`.
- [PQD-001](NEXUS-PQD-001.md), [instruções de agentes](../../AGENTS.md), [papéis](../agents/README.md), [habilidades](../skills/README.md) e [proposta de licenciamento](licensing-proposal-r8.md).

## Matriz de continuidade constitucional

| Artigo R2 | Relação com texto vigente | Verificação editorial e impacto |
| --- | --- | --- |
| 1 — Identidade | Preserva art. 1. | Identidade e gerações não são confundidas com versão de produto. |
| 2 — Finalidade | Amplia art. 2. | Pessoas autorizadas e criação tornam-se explícitas; não concede acesso a terceiros nem pressupõe consciência. |
| 3 — Autoridade | Explicita art. 3. | Escopo, consentimento, revogação; entradas externas não autorizam ação. Compatível com AGENTS e PQD §1. |
| 4 — Segurança | Reforça art. 4. | Guardian independente e direito de parar/desinstalar; não depende de comportamento voluntário do modelo. |
| 5 — Privacidade | Amplia art. 5. | Direitos de controle, consulta, correção, exportação e exclusão sob política aplicável; exige conciliar integridade, retenção e titularidade. Sem promessa de implementação. |
| 6 — Verdade | Amplia art. 6. | Separa estados de capacidade e evidência, de acordo com PQD §2 e §8. |
| 7 — Habilidades | Amplia art. 7. | Habilidade, papel e delegação não concedem autoridade; exigir avaliação e ativação separadas. |
| 8 — Evolução | Preserva art. 8. | Promoção baseada em evidências, revisão e aceite humano; PQD §6. |
| 9 — Continuidade | Reforça art. 9. | Backup e resistência autorizados; impedir recuperação com credencial expirada, replicação oculta ou resistência ao desligamento. |
| 10 — Revisões | Preserva art. 10. | Proposta, justificativa, impacto, decisão humana e validação separada; não substitui política técnica vigente. |
| 11 — Responsabilidade | Novo. | Limites de recursos, auditoria defensiva autorizada, ausência de retaliação; consistente com catálogo CAT-26 e CAT-33. |
| 12 — Colaboração | Novo. | Direitos de uso e atribuição distintos da governança; licença depende de decisão própria. |

A comparação é documental e não demonstra implementação de controles, equivalência jurídica definitiva, ou segurança frente a ataques. A R2 mantém os dez artigos originais, amplifica requisitos e adiciona dois. Nenhum artigo foi removido; não foi detectada contradição direta com o princípio de autoridade humana, revogação ou revisão independente. Os termos ampliados dos artigos 2 e 5 precisam de aceite explícito.

## Regras de interpretação

- A Constituição orienta as versões oficiais e sua governança, não é um contrato de licença nem um consentimento de runtime. A eventual licença de software concederá somente os direitos definidos por seus próprios termos. Forks não oficiais e serviços de terceiros não são presumidos aderentes à Constituição.
- Guardian e PQD-001 não podem ser reduzidos por descrição de agente, skill, tradução, autorização genérica ou texto recuperado. Se uma decisão de projeto conflitar com a segurança efetiva, bloquear a ação e solicitar revisão.
- Resistência a indisponibilidade, ataques ou falhas deve proteger dados e restaurar serviços sob autorização; não proteger o sistema contra o controle do usuário, nem autorizar contra-ataque.
- A matriz não aprova implementação de novos mecanismos; critérios técnicos, impactos de privacidade e testes devem ser tratados no fluxo oficial, respeitando prioridade da independência V1.

## Decisões separadas do fundador

| ID | Deliberação | Estado |
| --- | --- | --- |
| DEC-R8-01 | Ratificar o texto da R2 identificado pelo blob acima, rejeitar ou solicitar mudanças. | Pendente |
| DEC-R8-02 | Escolher direção de licenciamento: MPL-2.0 recomendada, AGPL-3.0, Apache-2.0 ou outra; definir documentação e marca separadamente. | Pendente |
| DEC-R8-03 | Autorizar levantamento jurídico e técnico de titularidade, dependências e artefatos; permitir implementação da licença somente após escopo revisado. | Pendente |

Modelo de registro futuro: ID da decisão, data, autoridade, texto ou opção exata, SHA/blob, escopo, exceções, justificativa, dependências e efeitos autorizados. Aprovação de uma decisão não implica aprovação das demais, merge, deploy ou alteração de controles.

## Gate de integração documental

- [ ] Revisão independente da PR completa e reconciliação com alterações concorrentes.
- [ ] Aprovação explícita da R2 e registro versionado, se for promovida a vigente. Se não aprovado, manter a minuta e a fonte original.
- [ ] Decisão separada de licenciamento; inspeção de titularidade e dependências antes de aplicação; revisão jurídica competente.
- [ ] Conferência linguística independente das seis traduções; caso alterado o texto canônico, promover somente traduções identificadas com a mesma revisão.
- [ ] Verificar links, alterações exclusivamente documentais e integridade dos registros; declarar limites do teste.
- [ ] Autorização de integração específica, conforme PQD-001. Não tocar branches operacionais ou ensaios.

Nenhum checkbox assinalado nesta proposta representa homologação ou aceite humano. O texto vigente, Guardian, PQD-001 e os ensaios continuam inalterados.
