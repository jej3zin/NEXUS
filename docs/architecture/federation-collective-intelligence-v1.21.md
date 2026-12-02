# NEXUS Federation & Collective Intelligence — proposta v1.21.0

## Objetivo
Permitir colaboração entre instâncias NEXUS autenticadas, com compartilhamento seletivo de conhecimento e tarefas.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Protocolo versionado de identidade e confiança entre instâncias
- [ ] Conexões opt-in com autenticação mútua e criptografia
- [ ] Mensagens e propostas de colaboração com contratos e proveniência
- [ ] Compartilhamento seletivo de resultados e conhecimentos revisados
- [ ] Coordenação de tarefas, resolução de conflitos, auditoria e revogação
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #32 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/federation-collective-intelligence-v1.21.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Sem confiança transitiva automática, acesso global à memória, replicação de instâncias ou autoridade compartilhada sobre permissões locais; cada instância mantém controle humano.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Testes de autenticação, replay, revogação, isolamento, conflito, perda de conexão e mensagens não confiáveis.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no ambiente alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — proposta pós-MVP; implementação pendente.

## Intercâmbio explícito de propostas e resultados

Em **Conhecimento → Intercâmbio de colaboração**, digite uma proposta
ou um resultado, revise o conteúdo e baixe um pacote JSON v1. Para
receber um pacote, abra o arquivo local, confira a origem declarada e
escolha se deseja salvá-lo na caixa. A caixa limita a coleção a 30
pacotes e recusa identificadores duplicados.

O formato carrega apenas o texto digitado, título, tipo, origem
declarada, versão e identificador. A origem ainda não é autenticada.
O painel não envia dados pela rede, executa propostas ou incorpora
os textos à memória. Transporte e identidade persistente seguem pendentes.

A opção de assinatura usa ECDSA P-256 e SHA-256 do Web Crypto. A chave
privada não é exportável e dura a sessão do WebView. Na importação de
um pacote assinado, o painel verifica o conteúdo e mostra a impressão
digital da chave pública. A confirmação da origem exige comparar essa
impressão digital por outro canal. Pacotes antigos continuam aceitos
com aviso de que não estão assinados.

Na revisão de um pacote assinado, a impressão digital obtida por um
canal independente pode ser colada no campo de conferência. O painel
compara todos os dígitos hexadecimais e aceita espaços, dois-pontos e
letras maiúsculas. Enquanto o valor informado divergir, a gravação
na caixa local fica bloqueada.
