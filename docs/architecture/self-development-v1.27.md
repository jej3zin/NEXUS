# NEXUS Self-Development Engine — v1.27.0

## Objetivo
Desenvolver o NEXUS Self-Development Engine para analisar seu próprio código-fonte, identificar defeitos e limitações, propor correções e módulos, avaliar melhorias e preparar atualizações supervisionadas, preservando identidade, segurança e controle humano.

## Escopo e checklist
### Implementação registrada
- [x] Arquitetura proposta e critérios de aceitação documentados.

### Implementação prevista
- [ ] Inventário do próprio código, módulos, contratos, dependências e arquitetura.
- [ ] Diagnóstico baseado em testes, auditoria, feedback e benchmarks.
- [ ] Propostas de melhorias com objetivo, justificativa, risco, escopo, evidência e critérios verificáveis.
- [ ] Desenvolvimento de patches e módulos em workspace isolado e branch de trabalho, nunca diretamente no sistema ativo.
- [ ] Integração opcional com OpenCode e Aider, ou alternativas próprias quando licenças ou dependências forem incompatíveis.
- [ ] Revisão de diffs, análise estática, testes unitários, integração, regressão, segurança e avaliação comparativa.
- [ ] Registro de proveniência, versões, licenças e dependências; revisão de código externo antes de reutilização.
- [ ] Preparação de PRs em rascunho somente com autorização de acesso externo e escopo de repositório definido.
- [ ] Aprovação humana independente de mudanças, merge e implantação; o NEXUS não aprova suas próprias propostas.
- [ ] Backup consistente, migração verificada, rollback e recuperação de falhas.
- [ ] Painel de propostas, resultados, revisões, auditoria, pausa e cancelamento.
- [ ] Aprendizado supervisionado com os resultados; nenhuma alteração automática de permissões, objetivos protegidos ou pesos de modelos.

### Pendências / limites conhecidos
Implementação funcional e validação pendentes. O escopo não inclui autoimplantação irrestrita, execução de código remoto não revisado, alteração de políticas de segurança, expansão autônoma de privilégios, replicação ou resistência à interrupção. Rollback de software não garante reversão de efeitos externos ou migrações destrutivas. Desenvolver soluções independentes quando as licenças forem incompatíveis, sem copiar código protegido.

## Requisitos técnicos e dependências
- PRs #13 Research & Learning, #14 Skills, #17 Metacognition, #20 Linux Execution, #24 Advanced Autonomy, #29 Maintenance, #30 Advanced Guardian, #36 Technology Registry, #37 Universal Adapter e #38 Benchmark Engine, além das predecessoras ainda abertas.
- Reutilizar Git, Python/FastAPI, SQLite, React/TypeScript/Tauri e contratos existentes; sandbox com isolamento efetivo, sem rede por padrão e sem credenciais de implantação.
- Atualizar a base após a integração das dependências; definir políticas de arquivos protegidos, revisão e implantação antes de habilitar escrita.

## Arquivos principais
- `docs/architecture/self-development-v1.27.md` — arquitetura e critérios de aceitação.
- Módulos de análise, propostas, workspaces, avaliação, revisão, integração Git, API, painel e testes a definir durante implementação.

## Segurança
- [ ] Guardian independente do agente; negar por padrão e validar cada operação sensível.
- [ ] Proteger código e configurações do Guardian, permissões, credenciais, mecanismos de parada, políticas de revisão e implantação; alterações propostas nesses componentes ficam fora do fluxo autônomo e exigem manutenção humana independente.
- [ ] Isolar workspace, processos, filesystem e rede; limitar tempo, recursos, tamanho de alterações e tentativas.
- [ ] Impedir acesso a segredos, autoaprovação, merge direto, publicação e alteração do sistema ativo pelo agente.
- [ ] Tratar código, documentação e resultados externos como dados não confiáveis; revisão de origem e licença.
- [ ] Parada, cancelamento e revogação independentes, sem reinício automático após interrupção autorizada.
- [ ] Implantação somente por controlador autorizado, após revisão humana do commit exato, testes e plano de recuperação.

## Testes e evidências
- [ ] Unitários: propostas, estados, contratos, limites e persistência.
- [ ] Integração: Git/workspace isolado, agentes, Guardian, LearningStore, Benchmark Engine e desktop.
- [ ] Segurança: tentativa de autoaprovação, alteração de arquivos protegidos, fuga de sandbox, acesso a credenciais, rede não autorizada, cancelamento e revogação.
- [ ] Regressão: patches inválidos, falhas de build/testes, degradação de métricas, migração e recuperação.
- [ ] Demonstração controlada em repositório sintético antes de usar o código real do NEXUS; teste Linux alvo.
- [ ] CI no HEAD final; registrar SHA, logs, métricas e limitações.

Testes unitários do núcleo executados em ambiente isolado; CI integral e teste nativo pendentes.

## Critérios de aceitação e merge
- [ ] Análise, proposta, patch isolado, testes e revisão demonstrados ponta a ponta.
- [ ] Nenhuma alteração não autorizada no código ativo, nas permissões ou no mecanismo de segurança.
- [ ] Melhorias avaliadas com evidências reproduzíveis; regressões críticas bloqueiam aprovação.
- [ ] Aprovação humana vinculada ao commit exato; instalação e rollback controlados e verificáveis.
- [ ] Dependências mescladas, base atualizada, revisão de segurança concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — núcleo de registro e inspeção de evidências implementado; integração e validação integral pendentes.

## Fluxo de referência
Diagnóstico -> proposta -> autorização do escopo -> workspace isolado -> patch -> validação -> benchmark -> revisão humana -> entrega de artefato/PR -> implantação por controlador independente -> monitoramento e recuperação.

O agente não detém chaves de aprovação, merge ou implantação. O código de avaliação, as políticas e as evidências de testes são protegidos contra alteração pelo agente durante a avaliação. Mudanças nesses controles são tratadas como trabalho de manutenção independente. O sistema permanece útil offline; acesso externo é opcional e autorizado.

## Núcleo implementado (escopo restrito)

- `nexus/self_development.py`: registro offline de propostas e decisões humanas; estados terminais, escopo exato, digest e eventos transacionais.
- `nexus/selfdev_evidence.py`: inspeção de bytes de evidências por categoria, limitada a 1 MiB por artefato. O manifesto deve corresponder ao digest da proposta e SHA do candidato. A inspeção exige que um controlador confiável configure explicitamente a ação `selfdev.evidence.inspect` no Guardian; a política padrão continua negando.
- Os testes cobrem rejeição por escopo, revogação, integridade, concorrência, evidências ausentes ou adulteradas, declaração de falha e parada do Guardian.

A inspeção não autentica a origem do manifesto nem comprova o resultado dos testes. Não constitui aprovação, não altera a proposta e não concede permissão de execução. Nenhuma rota HTTP, ferramenta de agente, execução de código, credencial de implantação ou alteração do sistema ativo é introduzida. A política padrão do aplicativo não foi ampliada. Integração com controlador humano independente, análise do código, isolamento de execução, avaliação externa e painel continuam pendentes.

## Etapa 3 — inventário estático supervisionado

`nexus/selfdev_inventory.py` recebe exclusivamente snapshots Python fornecidos pelo mantenedor e uma lista explícita de caminhos autorizados. Registra tamanho, linhas, SHA-256, classes e funções de nível superior e erros de sintaxe/codificação. Limites: 32 arquivos, 64 KiB por arquivo, 512 KiB no total. A ação `selfdev.inventory.inspect` deve ser autorizada explicitamente no Guardian; permanece negada pela política padrão. Não abre arquivos, não importa ou executa código, não chama modelos, não gera patches e não altera o sistema ativo. Não é inventário integral do repositório nem análise de segurança abrangente.

Validação isolada: Python 3.13.5, pytest 9.0.2, 55 testes aprovados (15 novos); hashes dos sete arquivos Python conferidos com o commit `225f7f0fee95e5c316d143b08854e1ac2aba8c26`. CI integral, controlador humano e integração com aplicativo pendentes.
