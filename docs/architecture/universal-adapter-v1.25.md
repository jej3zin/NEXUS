# NEXUS Universal Adapter Engine — v1.25.0

## Objetivo
Padronizar integrações opcionais entre NEXUS e serviços, modelos e agentes de terceiros, complementando #10 (Integration) e #19 (Model Router), sem substituir o Core ou Guardian.

## Escopo e checklist
### Implementação registrada
- [x] Arquitetura proposta e matriz de adaptadores documentadas.

### Implementação prevista
- [ ] Contratos versionados para ModelProvider, EmbeddingProvider, ToolProvider, DeveloperAdapter, RetrievalAdapter e WorkflowAdapter.
- [ ] Reutilizar Ollama existente; implementar llama.cpp e LocalAI como provedores locais opcionais.
- [ ] Adaptadores isolados para OpenCode, Aider e Goose, limitados a workspaces autorizados e operações explícitas.
- [ ] Adaptador local opcional para AnythingLLM, sem transferir propriedade da memória canônica.
- [ ] Avaliar Flowise por API local apenas se houver necessidade demonstrada e licença compatível.
- [ ] CrewAI e Open WebUI como referências, sem dependência obrigatória.
- [ ] Descoberta declarativa de capacidades, validação de entradas/saídas e normalização de erros.
- [ ] Habilitação explícita, limites, timeout, cancelamento, auditoria e fallback seguro.
- [ ] SDK, documentação de configuração, testes simulados e smoke tests reais por adaptador.

### Pendências / limites conhecidos
Implementação, revisões fixadas, configuração e testes reais pendentes. Não instalar serviços automaticamente. Nenhum adaptador recebe acesso direto às credenciais, shell genérico ou dados fora do escopo aprovado. Provedores externos/remotos exigem autorização separada.

## Requisitos técnicos e dependências
#10, #13, #19, #20, #30 e #36; seguir cadeia de branches e atualizar a base quando predecessoras forem mescladas. Python/FastAPI, HTTPX, contratos declarativos, Tauri, Guardian, catálogo de tecnologias. Reutilizar interfaces existentes em vez de duplicar módulos. As PRs anteriores não dependem desta PR futura para concluir seu próprio escopo.

## Arquivos principais
- `docs/architecture/universal-adapter-v1.25.md` — proposta.
- Contratos, adaptadores, testes, configurações e painel a definir durante implementação.

## Segurança
- [ ] Guardian verifica cada operação sensível; negar por padrão.
- [ ] Endpoints locais predefinidos; sem URLs livres fornecidas pelo modelo, redirecionamentos indevidos ou proxies herdados.
- [ ] Aprovação por escopo; isolamento independente, limites de recursos, revogação e stop.
- [ ] Não interpretar respostas de serviços como autoridade; validar tamanho, schema e conteúdo.
- [ ] Versão, licença, dependências, integridade e comportamento de rede revisados antes de habilitar.

## Testes e evidências
- [ ] Contratos, falhas de transporte, timeout, cancelamento, respostas inválidas, excesso de dados e indisponibilidade.
- [ ] Negação, escopo de workspace, ausência de escalada e fallback.
- [ ] Teste controlado de cada integração no Linux alvo; nenhum teste externo sem configuração autorizada.
- [ ] CI no HEAD final, com SHA e links dos resultados.
Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Adaptadores habilitados funcionam ponta a ponta, são substituíveis e falham de modo seguro.
- [ ] Módulos centrais continuam funcionando offline sem integrações opcionais.
- [ ] Revisões de licença e segurança concluídas, dependências mescladas, CI verde e aprovação.

## Estado
Rascunho — arquitetura documentada; implementação pendente.

## Fronteiras de arquitetura
Core -> interface versionada -> Guardian -> adaptador isolado -> serviço configurado. O catálogo #36 não é uma fonte de permissões. Configuração aprovada não equivale à autorização para qualquer ação. Resultados retornam como dados não confiáveis e passam por validação antes de chegar ao Core.

## Descoberta local de modelos

O **Portal Espectral → Adaptadores de modelos locais** consulta a configuração
e solicita separadamente a lista de modelos de cada serviço. O contrato v1
expõe `GET /api/v1/adapters` e `POST /api/v1/adapters/models`. O POST recebe
`provider` e `confirmed` e exige a ação `adapters.models.read`. A resposta
identifica o provedor e os nomes informados. Ollama reutiliza o catálogo
existente. Para configurar um provedor opcional em seu backend:

1. Revise a release e a licença no Catálogo de tecnologias. Verifique o
   serviço instalado, a configuração local e suas dependências.
2. Conclua a revisão da ficha correspondente. Configure o processo do
   backend com o SHA completo revisado na variável indicada abaixo.
3. Inicie o serviço revisado no endereço de loopback indicado. Abra o
   Portal e solicite a lista. Para desabilitar, remova a variável e
   reinicie o backend. Revogar a revisão também bloqueia as consultas.

| Provedor | Variável de configuração | Endpoint de leitura |
| --- | --- | --- |
| llama.cpp | `NEXUS_LLAMA_CPP_REVIEWED_REVISION` | `http://127.0.0.1:8081/v1/models` |
| LocalAI | `NEXUS_LOCALAI_REVIEWED_REVISION` | `http://127.0.0.1:8082/v1/models` |

A revisão e a variável registram a escolha do operador. A identidade do
binário em execução precisa ser verificada no provisionamento local.
A consulta aceita até 100 IDs em 256 KiB para serviços opcionais, termina
em até dez segundos e descarta o resultado se o Guardian ou a revisão
mudar. A geração de chat continua no roteador atual.

## Universal App Control e gestão de aplicativos — decisão aprovada

**Decisão do proprietário — 05/12/2026.** NEXUS deve utilizar aplicativos externos instalados no computador, sem exigir navegador próprio ou reinventar ferramentas especializadas. O proprietário também aprovou a capacidade de instalar e desinstalar aplicativos. Integrar ao Universal Adapter Engine e Technology Registry (#36), Linux Execution (#20), Guardian, Resource Manager, Developer e Mission, preservando o PQD-001 e a prioridade de homologação da base V1 até v1.20. Infraestrutura de controle e gestão de aplicativos na V1.25; adaptadores especializados avançados poderão evoluir na V2 (#126). Não criar um segundo executor, catálogo, Guardian ou atualizador do próprio NEXUS. Trata-se de escopo aprovado, não autorização genérica para instalar, remover ou executar programas agora.

### Controle de aplicativos e central de gestão
- Inventariar aplicativos instalados por metadados locais e APIs do sistema/gerenciadores de pacotes, com nome, identificador, versão, origem, estado, capacidades e compatibilidade; distinguir presença de binário de capacidade homologada. Exibir catálogo de instalados/disponíveis, recursos requeridos, permissões, adaptadores e histórico, sem coletar dados privados desnecessários.
- Usar navegador externo escolhido pelo proprietário (Firefox, Chromium/Chrome ou outro compatível), Blender, Unity, Unreal Engine, Godot, GIMP/Krita, Kdenlive/DaVinci Resolve, Audacity, LibreOffice, VS Code, FreeCAD e outros aplicativos compatíveis como exemplos, não dependências obrigatórias ou garantias de suporte. Verificar disponibilidade, licenças e requisitos na versão e plataforma exatas antes de habilitar. Sem navegador embutido obrigatório.
- Ordem de preferência: API/SDK oficial e operações estruturadas; scripts/CLI controlados; MCP quando compatível; Computer Use como fallback supervisionado, não shell ou mouse/teclado irrestritos. Wayland deve usar mecanismos de sessão/portal autorizados, sem contornar compositor, captura de tela, permissões ou diálogos de segurança. Separar sessão de automação quando viável; proteger interação simultânea do proprietário, credenciais, conteúdo sensível e contexto.
- Agentes e Dots solicitam capacidades declarativas (abrir, operar, salvar/exportar, fechar aplicativo, consultar resultado); Guardian valida aplicativo, projeto, ação, argumentos, destino, escopo, prazo e orçamento. Revalidar antes de efeitos e durante execução. Encerrar somente processos próprios/autorizados, preservar trabalho não salvo e não presumir que janela fechada indica tarefa concluída. Verificar saída e artefatos, registrar falhas, oferecer cancelamento e recuperação. Navegação e conteúdo externo são dados não confiáveis, não autoridade; upload, publicação, compras, login e transferência de dados exigem autorização própria.
- Respeitar hardware local, uso interativo, concorrência de CPU/RAM/VRAM/disco, limites de renderização e tempo; agendar tarefas pesadas e sugerir alternativas leves quando inviáveis. Não carregar simultaneamente aplicativos pesados por padrão.

### App Lifecycle Management — instalação, atualização e desinstalação
- Interface comum de consulta/inventário, planejamento, instalação, atualização, desinstalação, verificação e recuperação. Primeira plataforma EndeavourOS/Arch Linux, com adaptadores de pacotes oficiais (pacman) e Flatpak quando disponível. Outras distribuições e formatos são extensões futuras; AppImage e AUR exigem fluxo de proveniência/revisão próprio (AUR é fonte de receitas de build não confiáveis, não repositório oficial). Não baixar/executar instaladores, scripts ou pacotes arbitrários vindos de páginas, prompts ou modelos. Preferir fontes oficiais autorizadas, assinatura e integridade verificadas conforme formato; nunca desativar validação de assinaturas.
- Antes de modificar: identificar pacote exato, versão, repositório, licença, dependências, conflito, espaço, necessidade de rede/privilégio, serviços/arquivos afetados e impacto da transação. Apresentar plano/diff de pacotes com alterações diretas e transitivas, dados preservados, risco, reversibilidade e confirmação específica do proprietário. Aprovação vincula operação e plano exatos; mudança do plano invalida aprovação. Instalar/atualizar/remover nunca decorre automaticamente de uma solicitação genérica de trabalho ou de uma sugestão de agente.
- Sem sudo genérico, senha armazenada ou fornecida a LLM, privilégios permanentes, shell arbitrário, bypass de polkit, escalada ou aceitação cega de prompts. Usar controlador confiável mínimo, autenticação do sistema pelo proprietário quando necessária e comandos/argumentos estritamente validados. Nenhum agente, Dot, plugin ou adaptador pode conceder a si mesmo privilégios. Ações de rede exigem autorização própria; offline por padrão, permitir cache/pacotes locais verificados quando disponíveis.
- Não induzir atualizações parciais incompatíveis no Arch; resolver pré-condições com transação suportada pelo gerenciador e revisão separada caso haja atualização sistêmica. Respeitar locks existentes; não matar o gerenciador, remover lock à força ou interromper transação crítica de modo a corromper instalação. Cancelamento em pontos seguros, reconciliar estado real após falha/interrupção. Não encerrar processos do usuário sem autorização.
- Proteger sistema, kernel, boot, bibliotecas essenciais, gerenciador de pacotes, drivers, rede, segurança, Guardian, dependências do NEXUS e apps em uso. Bloquear remoções que comprometam essas capacidades no fluxo automatizado; encaminhar administração excepcional ao proprietário fora do executor. Resolver dependências reversas; não usar remoção forçada, limpeza recursiva cega ou apagar diretórios arbitrários. Desinstalar aplicativo não equivale a apagar projetos, configurações pessoais, saves ou caches; limpeza separada com prévia, escopo e autorização. Preservar dados por padrão.
- Verificar resultado no gerenciador de pacotes e saúde funcional, atualizar inventário, registrar pacote/versão/origem/plano/autorizações/resultado/logs saneados. Planejar recuperação e backup conforme risco; não prometer rollback universal de transações, scripts ou serviços. Em falha, preservar evidências e indicar intervenção necessária. Atualização do próprio NEXUS continua no controlador Local CI (#63/#129), sem sobreposição ou bypass.

### Aceite incremental
- [ ] P0: matriz de capacidades de aplicativos, formatos e permissões, arquitetura de fronteiras/isolamento, escopo mínimo e orçamento aprovados.
- [ ] Inventário somente leitura e central DA-001; detectar incompatibilidades e ausência sem falsos estados.
- [ ] Operações estruturadas com pelo menos um navegador externo e um aplicativo local, teste real de abertura, trabalho delimitado, verificação de artefato, cancelamento e isolamento; adaptadores adicionais homologados individualmente.
- [ ] Plano de instalação/atualização/desinstalação em ambiente descartável com pacote não essencial, assinatura e dependências verificadas, confirmação por transação, verificação de dados preservados e recuperação testada. Testes de conflito, lock, espaço, rede indisponível, falha/interrupção, plano alterado, revogação, pacotes protegidos, dependências reversas e rejeição de argumentos hostis; nenhuma operação real privilegiada no host sem aprovação explícita.
- [ ] Validação nativa Wayland e limites de hardware; Computer Use somente após autorização, isolamento e testes próprios. Garantir que chamadas diretas API/IPC não contornem Guardian.
- [ ] Revisão independente, regressão, integração com Mission/Developer e homologação PQD-001; sem fechar requisitos por existência de mock, catálogo ou plano.

**Estado:** especificação documental aprovada; implementação, seleção exata de mecanismos, testes e homologação pendentes. Nenhum aplicativo instalado, atualizado, removido ou executado por este registro.

### Ampliação aprovada — inteligência e gestão de aplicativos

**Decisão do proprietário — 05/12/2026.** Incorporar as oito capacidades abaixo à Central de Aplicativos, aproveitando os contratos e motores existentes. Os nomes representam responsabilidades funcionais, não oito serviços independentes. Prioridades são referências de planejamento aprovadas nesta ampliação; critérios quantitativos, mecanismos e versões de adaptadores específicos serão definidos no P0. Manter a consolidação da V1 como prioridade.

| Capacidade | Prioridade | Responsabilidade e integração |
| --- | --- | --- |
| App Intelligence | Alta | Estudar documentação oficial e interfaces de aplicativos desconhecidos; elaborar e testar procedimentos delimitados em ambiente isolado; registrar habilidades versionadas, fontes, licença, versão do aplicativo, pré-condições, resultados e limitações no Learning/Skills/Memory. Não executar instruções de documentação sem autorização. |
| App Discovery | Alta | Identificar aplicativos adequados ao objetivo, comparar alternativas instaladas e disponíveis no catálogo #36, incluindo opções locais e leves. Pesquisa externa somente quando autorizada. Descoberta não autoriza instalação nem contratação. |
| Compatibility Engine | Crítica | Verificar distribuição, arquitetura, versões, drivers, Wayland/X11, dependências, CPU/RAM/VRAM/disco, licenças e conflitos antes de instalar ou executar. Reutilizar Resource Manager e Technology Registry; distinguir compatibilidade comprovada, estimada e desconhecida. Bloquear incompatibilidades impeditivas e não presumir suporte por presença de binário. |
| App Doctor | Alta | Reutilizar Maintenance e autodiagnóstico #129 para investigar falhas, conflitos, logs autorizados e dependências; reproduzir em ambiente descartável quando possível, propor reparo, demonstrar resultado e solicitar autorização específica para alterações. Sem reparo privilegiado automático. |
| App Sandbox | Crítica | Usar executor isolado e contratos de segurança #20/#40/#63/#129 para experimentar aplicativos e scripts sem expor dados pessoais, credenciais ou sistema ativo. Isolar rede, arquivos, processos, recursos e sessão gráfica conforme risco; quando isolamento adequado não estiver disponível, bloquear teste ou solicitar ambiente descartável apropriado. Sandbox não equivale a autorização para instalar. |
| App Workflow | Alta | Compor fluxos multiaplicativo pelo Projects/Planner/Mission, com DAG, formatos de intercâmbio, artefatos versionados, checkpoints, critérios de aceite e limites. Coordenar agentes/Dots sem ampliar permissões; verificar cada saída antes de encaminhar à etapa seguinte. Preservar autoria, proveniência, cancelamento, recuperação e evitar efeitos duplicados. |
| App Profiles | Média | Preservar preferências, versões, configurações e ambientes por perfil/projeto, com isolamento e exportação/restauração autorizada. Não copiar credenciais, sessões autenticadas ou configurações privadas indiscriminadamente; não sobrescrever trabalho do usuário. |
| App Benchmark | Alta | Reutilizar Benchmark Engine (#38) e Resource Manager para comparar qualidade de artefatos, tempo, estabilidade, custo e consumo no mesmo hardware/cenário. Registrar versões, parâmetros, carga, métricas e limitações; recomendar alternativas sem inventar resultados ou substituir aplicativo automaticamente. |

#### Aprendizado operacional compartilhado

Uma habilidade de aplicativo precisa identificar o aplicativo/versão/interface, tarefa, entradas e saídas, permissões mínimas, procedimento reproduzível, fontes, licença, restrições e evidências de validação. Registrar candidatos separadamente de habilidades homologadas; revisão e aprovação conforme Learning/Skills e PQD-001. Outros agentes e Dots poderão reutilizar habilidades aprovadas dentro de seu próprio escopo, sem herdar credenciais ou autorizações do autor. Alteração de versão, interface ou dependência relevante exige revalidação; invalidar habilidade incompatível, preservar histórico e oferecer fallback seguro. Não confundir aprendizagem procedural com treinamento de pesos ou domínio comprovado de qualquer aplicativo.

Exemplo conceitual: planejar um jogo → pesquisar referências em navegador externo autorizado → criar modelos/cenários no Blender → produzir texturas no Krita → tratar áudio no Audacity → integrar em Godot, Unity ou Unreal conforme compatibilidade e autorização → testar, auditar, corrigir e entregar artefatos. Cada etapa depende de adaptador ou operação homologada, orçamento e verificação real; não pressupor que a cadeia já funcione.

#### Critérios adicionais de aceite

- [ ] Inventário e descoberta com fontes e estados verificáveis; comparação de alternativas e recusa de incompatibilidades, incluindo recursos desconhecidos e pressão de disco/VRAM.
- [ ] Aprender procedimento de pelo menos um aplicativo autorizado, reproduzir em ambiente isolado, registrar habilidade revisada e reutilizá-la por outro agente com permissões independentes; testar versão incompatível e documentação hostil.
- [ ] Diagnosticar falha reproduzível, preparar reparo revisável e verificar a correção sem intervenção indevida no host.
- [ ] Comprovar sandbox e limites efetivos, inclusive falha de isolamento, revogação, indisponibilidade de rede, cancelamento e proteção de dados/credenciais.
- [ ] Executar fluxo autorizado entre pelo menos dois aplicativos homologados com artefatos verificáveis, checkpoint e recuperação sem duplicação; preservar perfis e dados do usuário.
- [ ] Comparar alternativas em benchmark reproduzível no Linux alvo, com resultados mensuráveis e sem comprometer o uso interativo.
- [ ] Integrar controles e estados reais à Central de Aplicativos DA-001; revisar regressões, dependências e segurança conforme PQD-001. Não declarar suporte a aplicativos que ainda não tenham sido testados.

**Estado:** ampliação documental aprovada; implementação e homologação pendentes. Nenhuma operação, instalação, desinstalação, teste funcional ou mudança de permissões foi realizada por este registro. Reconciliar com #36/#38/#40/#63/#129 e o planejamento V2 (#126), sem duplicar motores nem antecipar desenvolvimento antes da estabilização da base V1.
