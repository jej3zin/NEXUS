# NEXUS Integration — v0.8.0

**Estado:** escopo, mecanismos e cobertura de testes descritos na revisão de origem. Não constitui homologação de um runtime genérico de plugins de terceiros.

## Objetivo e escopo

Registro de plugins local-first, manifestos versionados, capacidades explícitas, integrações externas desabilitadas por padrão, adaptador MCP e adaptador HTTP controlado. Autorização Guardian obrigatória na invocação; credenciais fora de manifestos e logs. Dados externos são não confiáveis. Sem carregamento arbitrário de código de plugins no registro inicial.

## Critérios de aceitação registrados

Validar manifestos e recusar capacidades desconhecidas; aplicar permissões na invocação, limitar timeout e tamanho de resposta, impedir rede não autorizada, expor gerenciamento desktop e testar negação, cancelamento e falhas do provedor. Transporte MCP e execução de API externa exigem configuração explícita e validação separada.

## Cobertura de testes descrita

- Testes de backend exercitam rota GitHub autenticada contra provedor simulado, incluindo confirmação recusada, campos extras rejeitados, timeout e parada do Guardian.
- Testes de transporte cobrem replay de aprovação, revogação durante espera e limite de tamanho de resposta.
- Handshake MCP stateless testado contra servidor simulado, incluindo negociação e rejeição de respostas de sessão e streaming.
- Teste de interoperabilidade inicia servidor MCP Python SDK em HTTPS loopback com certificado de teste verificado; exercita inicialização e listagem de ferramentas via rede.
- Smoke test nativo Tauri exercita health autenticado e verifica que plugin local memory-search inicia desabilitado.
- Teste do schema SDK verifica concordância entre registro e schema para cada par protocolo/capacidade.

## Revisão de segurança registrada

O backend exige cliente local confiável nas rotas de integração. Acesso GitHub restrito a endpoint fixo e confirmação explícita. Aprovações Guardian têm escopo do endpoint, expiram e autorizam uma única requisição. Testes cobrem negação de replay, revogação durante requisição e respostas acima do limite. O adaptador interno MCP aceita apenas endpoints HTTPS registrados na allowlist e suporta listagem de ferramentas mediante requisições aprovadas separadamente.

O diagnóstico Bubblewrap executa comando fixo. Carregamento de plugins de terceiros permanece desabilitado até o runtime passar testes de isolamento e limites de recursos. Deve demonstrar negação de acesso a arquivos e credenciais do host, isolamento de rede e término sob exaustão de recursos antes de encerrar o critério de isolamento de terceiros.

A cobertura relatada na fonte não é um novo resultado de teste desta revisão editorial.

## Referências

- [Texto original fixado na revisão de origem](https://github.com/jej3zin/NEXUS/blob/f7f71bccb15803e35e3f47d225d95d433c246ff7/docs/architecture/integration-v0.8.md).
- [SDK](../../packages/sdk/integrations/README.md) · [Limites entre componentes](integration-boundaries.md).
