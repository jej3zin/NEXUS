# NEXUS Multiplatform & Devices — proposta v1.22.0

## Objetivo
Expandir o NEXUS para Windows, Android, macOS, servidores e dispositivos autorizados, mantendo independência tecnológica.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Contratos portáveis e adaptadores por sistema operacional
- [ ] Matriz de suporte e build/teste incremental por plataforma
- [ ] Clientes desktop, móvel e servidor com capacidades explicitadas
- [ ] Integração opt-in com IoT e sensores por interfaces limitadas
- [ ] Migração de dados, acessibilidade, atualizações verificadas e documentação
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #33 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/multiplatform-devices-v1.22.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Não herdar permissões Linux em outras plataformas; consentimento local para sensores e dados; conexões remotas autenticadas e revogáveis.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Matriz CI por plataforma suportada, testes de permissão, migração, compatibilidade, perda de conexão e smoke tests em hardware real.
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

## Inspeção local do cliente

Em **Monitor → Capacidades deste cliente**, o aplicativo identifica
o ambiente Tauri pelo contrato local v1 ou exibe o ambiente navegador.
O contrato nativo informa a plataforma e a arquitetura do binário e
a presença do adaptador de voz Linux na compilação. O frontend consulta
a disponibilidade das APIs de captura de mídia, síntese de voz e
verificação de assinaturas. A inspeção não abre dispositivos. Presença
da API, disponibilidade física e permissão de acesso são condições
distintas. A validação em cada plataforma segue pendente.

O Monitor oferece uma leitura pontual do serviço Bluetooth SIG Environmental
Sensing (0x181A) em clientes com Web Bluetooth em contexto seguro. O usuário
escolhe o sensor no seletor do sistema. O adaptador tenta ler temperatura e
umidade relativa, aceita sensores com apenas uma delas e encerra a conexão
ao concluir, cancelar, sair da página ou falhar. As medições ficam na memória
da tela. A disponibilidade do recurso depende da WebView e do hardware.

A leitura integrada exige um cliente Tauri com a API Web Bluetooth e um
backend local acessível. Selecionar o sensor abre o seletor do sistema.
Antes de conectar, o Foundation solicita a ação `sensor.environment.read`
ao Guardian. A operação observa a geração da permissão e verifica de novo
antes de publicar a medição. O prazo de leitura é de 15 segundos após a
autorização.
