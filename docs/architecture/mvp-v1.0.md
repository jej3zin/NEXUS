# NEXUS MVP Stable v1.0.0

Release only after Integration and Beta are validated and merged. Verify offline essentials, persistent memory and provenance, authorized Linux operations, Guardian stop and denial, backup and restore, model switching without data loss, resource limits and desktop startup on target hardware. Require documented installation, migration, rollback, known limitations, reproducible dependency locks and passing CI on the release commit. Do not enable external integrations or third-party execution until their security acceptance gates pass. Prepare candidate version metadata and draft release notes on this branch; publish only after acceptance. No stable tag before approval.

## Diretriz visual aprovada

A identidade visual oficial do NEXUS é roxa, imutável como assinatura da marca e padrão visual da interface Linux. O futuro avatar personalizável preservará olhos roxos e assinatura visual roxa. A PR #23 define as invariantes de identidade e a PR #31 prevê a seção Armário para alterações permitidas do avatar. Esta anotação não antecipa a implementação do Armário nem altera os gates de lançamento do MVP; paleta exata e design inicial serão definidos posteriormente.

## Experiência de navegação e áudio — decisão registrada
O aplicativo desktop Linux terá animações de navegação e transições de interface, com opção de desativação completa e respeito à preferência de movimento reduzido do sistema quando disponível. Prever efeitos sonoros configuráveis para cliques, conclusão de tarefas e notificações, sem impedir a operação silenciosa. A personalização avançada de áudio e voz do avatar será detalhada nas PRs #25, #28 e #31, sem ampliar automaticamente os gates do MVP. Requisito documental; implementação pendente.

The candidate keeps schema version 1 and refuses unsupported or unversioned existing databases before store initialization; no implicit migration. The application health contract must match candidate version metadata. Use the locked source build script and complete Linux validation before declaring release readiness.
