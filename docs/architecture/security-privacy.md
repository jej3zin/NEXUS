# Segurança e privacidade — visão técnica por domínio

**Referência editorial:** revisão `f7f71bccb15803e35e3f47d225d95d433c246ff7`. Este guia reúne o escopo e os limites descritos nas fontes, não comprova a cobertura atual do runtime. Não modifica Guardian, Constituição, PQD-001 ou permissões.

## Fronteiras de controle

| Fronteira | Mecanismo documentado | Limite explícito |
| --- | --- | --- |
| Autoridade | [Constituição vigente](../../vault/04-Decisions/Constituicao-NEXUS.md), [PQD-001](../governance/NEXUS-PQD-001.md), Guardian | A autorização vem da política e do controlador efetivo, não do agente, memória ou modelo. |
| API local | [Guardian v1.18](advanced-guardian-v1.18.md) | O bearer autentica clientes locais; processo com acesso à mesma conta Linux pode ler dados privados da conta. |
| Aprovação | Guardian v1.18 descreve vinculação ação/recurso/componente, consumo único e expiração (máximo de 60 s; 15 s para execução de sistema e escrita). | Não reaproveitar comprovante. Bloqueio global e reinício invalidam aprovações. Valores são da revisão descrita, não uma nova política. |
| Parada | [Guardian experimental v0.4](guardian-v0.4.md) e v1.18 | Negar novas operações protegidas; cancelamento de streaming não é término imediato de computação externa. Se persistência da parada não for confirmada, v1.18 registra resposta HTTP 503 específica e aviso. |
| Dados e auditoria | SQLite local, token protegido por permissões do OS | Auditoria não é inviolável a quem pode escrever no banco; criptografia em repouso depende da proteção do volume. |
| Perfis | [Perfis v1.19](profiles-personalization-v1.19.md) | Diretórios XDG separados dentro da mesma conta não equivalem a isolamento de segurança de usuários Linux. |
| Execução Linux | [Linux Execution v1.8](linux-execution-v1.8.md) e [Integration v0.8](integration-v0.8.md) | Presença de um binário ou diagnóstico Bubblewrap fixo não prova sandbox genérico, execução isolada ou acesso seguro a arquivos. |
| Integrações | Registro local, manifestos, autorização por invocação, endpoints definidos e limites de resposta | Conteúdo externo é não confiável; o carregamento de plugins de terceiros permanece desabilitado na revisão descrita até teste de runtime isolado. |

## Privacidade de sessão e conhecimento

Os modos offline e private descritos em Perfis v1.19 bloqueiam transporte externo via Guardian. O modo privado utiliza diretórios temporários e sua remoção depende do fechamento normal; encerramento abrupto pode deixar dados. Arquivos exportados e serviços externos ao processo, inclusive Ollama, têm retenções próprias.

Em [Memory v1.6](advanced-memory-v1.6.md), arquivamento não é exclusão. Exclusão canônica remove registros e derivados no SQLite descritos no contrato, mas não apaga backups, cópias exportadas ou fontes independentes. Obsidian é intercâmbio manual delimitado, não rastreamento integral de arquivos ou garantia de apagamento físico.

## Revisão da proteção

A evidência de uma candidata deve identificar SHA, perfil, política e ambiente e distinguir autenticação, autorização, revogação, interrupção efetiva, persistência, isolamento e recuperação. Antes de declarar proteção, conferir os testes aplicáveis do PQD-001, incluindo negativos e falhas de persistência, redigindo segredos. Não executar essas verificações na instalação ativa sem autorização.

Para participação e relato de vulnerabilidade, consultar [SECURITY.md](../../SECURITY.md). Nenhuma certificação de segurança ou invulnerabilidade é inferida.
