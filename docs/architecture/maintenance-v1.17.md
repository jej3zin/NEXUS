# NEXUS NEXUS Maintenance — proposta v1.17.0

## Objetivo
Detectar falhas, diagnosticar o ambiente e oferecer manutenção preventiva e recuperação segura.

## Escopo e checklist
### Implementação registrada
- [x] Proposta de arquitetura e critérios documentados.

### Implementação prevista
- [ ] Inventário autorizado de software e hardware e indicadores de saúde
- [ ] Diagnóstico contínuo com sinais verificáveis e alertas configuráveis
- [ ] Verificação de integridade e políticas de backup, restauração e retenção
- [ ] Planejamento de atualizações, verificação de origem e migração
- [ ] Prévia de alterações, aprovação, rollback e relatórios de manutenção
- [ ] Contratos, documentação, tratamento de erros e integração desktop quando aplicável.

### Pendências / limites conhecidos
- Especificação detalhada, aprovação de escopo, implementação e validação pendentes.
- Não confundir proposta com capacidade disponível.

## Requisitos técnicos e dependências
- PR #28 e dependências anteriores concluídas e mescladas; atualizar base após merge.
- Reutilizar arquitetura local-first, Python/FastAPI, SQLite, React/TypeScript/Tauri, Guardian e contratos existentes; validar dependências adicionais.

## Arquivos principais
- `docs/architecture/maintenance-v1.17.md` — arquivo de arquitetura desta PR.
- Módulos, APIs, SDK, interface e testes a definir durante implementação.

## Segurança
- [ ] Diagnóstico somente leitura por padrão; nenhuma atualização, remoção, alteração de configuração ou elevação de privilégio sem autorização apropriada.
- [ ] Guardian, menor privilégio, auditoria sem segredos, limites e cancelamento.

## Testes e evidências
- [ ] Falha de disco simulada, diagnóstico degradado, backup/restauração, atualização inválida, cancelamento e rollback.
- [ ] Testes unitários, integração, segurança e regressão.
- [ ] Smoke test controlado no Linux alvo, quando aplicável.
- [ ] CI verde no HEAD final, com SHA e links dos resultados.

Nenhum teste funcional executado nesta proposta.

## Critérios de aceitação e merge
- [ ] Escopo aprovado e funcionalidades comprovadas ponta a ponta.
- [ ] Casos negativos e limites de segurança validados.
- [ ] Dependências mescladas, revisão concluída, CI verde e ausência de conflitos ou bloqueios críticos.
- [ ] Aprovação para merge.

## Estado
Rascunho — proposta pós-MVP; implementação pendente.

## Verificação rápida do SQLite

O painel de integridade consulta o banco Foundation em modo somente
leitura. A API local autenticada exige `resources.read`, impõe um limite à
consulta e descarta resultados revogados pelo Guardian. Em **Monitor → Integridade do banco local**, o relatório separa a
verificação rápida do SQLite da compatibilidade da versão, dos objetos
e do registro de estado do Guardian esperados pelo Foundation. As
checagens usam a mesma leitura do banco e dividem o limite de tempo.
Agendamento, reparos e atualizações seguem pendentes.

A **Prévia de backup** estima o tamanho de uma cópia SQLite a partir
da contagem e do tamanho das páginas. Ela compara esse valor com o
espaço livre no volume do banco. A estimativa cobre o SQLite e depende
do estado do volume no momento da consulta. Vault, configurações e
espaço disponível em outros destinos devem ser avaliados separadamente.

Em **Criar backup SQLite**, confirme a criação de uma cópia no diretório
privado do Foundation. O backend verifica a integridade antes de publicar
um arquivo novo com permissões privadas. O Guardian pode revogar a
publicação durante a cópia. O painel permite uma operação por vez e até
20 cópias gerenciadas. A restauração continua manual pelo guia de
instalação e recuperação.

**Listar backups** mostra as cópias gerenciadas no diretório privado, com
tamanho e data de modificação. **Verificar backup** reavalia a integridade
SQLite e a compatibilidade do esquema de uma cópia selecionada. A
verificação é somente leitura e a restauração continua manual.

**Preparar recuperação** faz uma nova cópia verificada do backup selecionado
no diretório privado, com o Guardian parado na cópia. O banco ativo é
preservado e o arquivo de recuperação existente não é sobrescrito.
A preparação exige confirmação e aceita backups com o esquema atual.
A ativação continua manual, com os processos encerrados, seguindo o
[guia de instalação e recuperação](../guides/mvp-installation-recovery.md).

**Retenção de backups** permite calcular uma prévia para conservar entre
1 e 20 cópias mais recentes. Cada exclusão exige confirmação do nome
específico, a permissão `maintenance.backup.prune` e uma prévia atual.
Antes de excluir, o backend verifica integridade e compatibilidade da
cópia protegida mais recente e confere de novo os arquivos e o Guardian.
A política abrange apenas backups gerenciados no diretório privado. Após
cada exclusão, consulte novamente as cópias para decidir sobre as demais.
