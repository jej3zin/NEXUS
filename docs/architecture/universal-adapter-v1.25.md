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
