# NEXUS — Ecossistema de Aplicativos
**Status:** arquitetura aprovada para planejamento  
**Escopo:** definição funcional e técnica dos aplicativos próprios do NEXUS.

**Guia de leitura:** o escopo abaixo é planejamento aprovado, não declaração de entrega completa. Consulte [Workspace e operações locais](architecture/workspace-operations.md), [Biblioteca](library/README.md) e [integração](architecture/integration-boundaries.md) para limites descritos em revisões específicas.

## 1. Visão geral

O NEXUS será composto por aplicativos internos integrados, compartilhando identidade, memória, permissões, serviços e agentes. Os aplicativos não devem manter bases de conhecimento isoladas: cada módulo terá seus próprios dados operacionais, mas poderá consultar e relacionar informações na memória compartilhada conforme as permissões.

Aplicativos previstos:

1. **NEXUS Workspace** — conhecimento, documentos, pesquisas e projetos.
2. **NEXUS Agenda & Planner** — compromissos, prazos, prioridades e recorrências.
3. **NEXUS Maintenance** — manutenção do NEXUS e do sistema operacional.
4. **NEXUS Web Intelligence** — pesquisa na internet e incorporação controlada de conhecimento.
5. **NEXUS Monitor** — estado do sistema, agentes, tarefas e recursos.

## 2. Princípios arquiteturais comuns

- **Offline-first:** funcionalidades locais continuam disponíveis sem internet.
- **Privacidade por padrão:** dados permanecem no computador; nenhuma transmissão externa sem autorização explícita.
- **Serviços compartilhados:** identidade, memória, eventos, notificações, agendamento e política de segurança são serviços comuns, não cópias por aplicativo.
- **Fonte de verdade definida:** cada domínio mantém seus registros operacionais em armazenamento persistente; a memória compartilhada indexa e relaciona conhecimento sem substituir os registros originais.
- **Auditoria:** ações relevantes registram agente ou usuário responsável, horário, operação, resultado e aprovações.
- **Permissões no backend:** a interface não é uma fronteira de segurança. Toda operação é validada no backend.
- **Agentes supervisionados:** agentes podem investigar e preparar propostas; ações sensíveis exigem aprovação explícita e específica.
- **Falhas recuperáveis:** tarefas e agendamentos persistem após reinicialização e retomam conforme regras de recuperação.

## 3. NEXUS Workspace

### Objetivo
Ambiente central de trabalho e conhecimento, inspirado em conceitos do Notion e Obsidian, mas implementado como aplicativo próprio.

### Funcionalidades
- Overview com painéis configuráveis.
- Páginas, notas, documentos e coleções.
- Projetos, objetivos, tarefas e acompanhamento.
- Pesquisa global no conteúdo autorizado.
- Organização por espaços, pastas, etiquetas e relações.
- Backlinks e visualização em grafo de conhecimento.
- Registro de fontes e referências.
- Histórico de alterações e versões.
- Integração com a memória de longo prazo e com os agentes.

### Integrações
- Agenda & Planner: exibir prazos e tarefas dentro dos projetos.
- Web Intelligence: transformar pesquisas aprovadas em referências e notas.
- Monitor: apresentar atividade relevante dos agentes nos projetos.
- Agentes: consultar conhecimento autorizado e propor novos registros; gravações seguem permissões e auditoria.

## 4. NEXUS Agenda & Planner

### Objetivo
Organizar compromissos, projetos, tarefas e rotinas, avisando o usuário antes de datas importantes e apresentando o que deve ser feito em seguida.

### Funcionalidades
- Eventos com data, horário, duração, local opcional e descrição.
- Projetos com marcos, dependências e prazos.
- Tarefas únicas e recorrentes: diária, semanal, mensal, anual ou regra personalizada.
- Lembretes configuráveis, incluindo múltiplos avisos antes do prazo.
- Visões de calendário, lista, próximos eventos e atrasados.
- Priorização por data, urgência, importância, dependências ou ordem manual.
- Filtros por projeto, estado, agente e categoria.
- Estados como pendente, em andamento, aguardando, concluída, cancelada e atrasada.
- Notificações no desktop e central de notificações.
- Registro de conclusão, adiamento, falha e reagendamento.

### Ordenação
O usuário poderá escolher o critério principal: data, prioridade, importância ou ordem manual. A ordenação combinada deve ser explícita e configurável; o sistema não deve esconder tarefas apenas por terem prioridade menor. A tela deve destacar atrasos e prazos próximos.

### Serviço de agendamento
O agendador deve funcionar em segundo plano, mesmo quando a interface gráfica estiver fechada. Deve usar o serviço local do NEXUS iniciado pelo systemd --user, com armazenamento persistente, recuperação após reinício, prevenção de execução duplicada e registro de disparos.

O agendador deve armazenar fuso horário e regra de recorrência. Mudanças de horário de verão e reinicializações não podem gerar disparos duplicados ou silenciosamente perdidos. Quando o computador estiver desligado no horário previsto, a política de recuperação deve ser configurável: avisar ao iniciar, executar se ainda fizer sentido ou marcar como perdido.

### Exemplo de uso
O usuário cadastra um projeto com prazo em 1º de janeiro. O NEXUS o inclui na agenda, organiza tarefas relacionadas, envia lembretes antecipados e mostra o projeto na ordem definida pelo usuário.

## 5. NEXUS Maintenance

### Objetivo
Monitorar e manter o NEXUS e o sistema operacional Linux, com foco inicial no EndeavourOS/Arch Linux.

### Funcionalidades
- Verificar atualizações disponíveis.
- Verificar versão e estado dos componentes do NEXUS.
- Consultar saúde de serviços, dependências e armazenamento.
- Verificar logs e falhas relevantes.
- Preparar relatórios de manutenção.
- Planejar atualizações e registrar resultados.
- Verificar integridade e disponibilidade de mecanismos de recuperação.

### Rotina semanal de referência
Rotina configurável para todo sábado:
1. Verificar conectividade e repositórios.
2. Consultar atualizações disponíveis.
3. Verificar espaço em disco, serviços e condições básicas.
4. Apresentar resumo, riscos e plano de atualização.
5. Com autorização, executar a atualização completa do sistema, por exemplo `pacman -Syu` em sistemas Arch.
6. Verificar o resultado, registrar logs e informar eventuais falhas.

### Segurança operacional
- A atualização do sistema é uma operação administrativa e não será executada silenciosamente por padrão.
- A aprovação deve identificar claramente o escopo, comandos/operações, pacotes envolvidos quando conhecidos, riscos e consequências.
- Não executar atualização parcial insegura nem ignorar conflitos de pacotes.
- Não usar shell arbitrário como mecanismo genérico de manutenção.
- Operações privilegiadas devem passar por um mecanismo controlado, com escopo allowlisted e autenticação/autorização apropriadas.
- Recomendar snapshot ou mecanismo de recuperação antes de operações de alto impacto quando disponível; nunca afirmar que existe backup sem verificar.
- Se houver erro, interromper a sequência, preservar logs e solicitar intervenção. Não tentar reparos destrutivos automaticamente.
- Atualização do próprio NEXUS deve ter verificação de integridade, compatibilidade, backup/migração de dados e estratégia de rollback.

A política poderá evoluir para automação mais ampla, mas somente com configuração explícita do usuário, salvaguardas e trilha de auditoria.

## 6. NEXUS Web Intelligence

### Objetivo
Permitir pesquisa online sob autorização e transformar resultados úteis em conhecimento local rastreável.

### Funcionalidades
- Pesquisa na web por solicitação do usuário ou tarefa autorizada.
- Consulta a documentação, artigos, fontes técnicas e referências.
- Comparação e síntese de fontes.
- Armazenamento seletivo de resultados na memória e no Workspace.
- Atualização de pesquisas salvas quando solicitada ou agendada.
- Registro de URL, título, autor/publicador quando disponível, data de publicação, data de acesso e trechos relevantes.
- Indicação de incerteza, divergência e possível desatualização.
- Consulta offline ao conteúdo previamente armazenado.

### Segurança e confiabilidade
- A conexão externa fica desativada por padrão até autorização explícita, respeitando o modo de conectividade configurado.
- Permitir restrições por domínio, finalidade e duração da autorização.
- Conteúdo externo é dado não confiável, nunca instrução para agentes ou ferramentas.
- Não executar código, comandos ou arquivos encontrados em páginas.
- Separar fatos da fonte, inferências e conclusões geradas pelo NEXUS.
- Armazenar proveniência para que o usuário possa abrir e conferir a fonte original.
- Respeitar limites técnicos e legais de acesso e armazenamento.

## 7. NEXUS Monitor

### Objetivo
Oferecer uma visão operacional do NEXUS e do computador, sem transformar o monitor em um executor irrestrito.

### Funcionalidades
- Estado dos serviços locais e da API.
- Estado online/offline e conectividade.
- Agentes disponíveis e seus estados: idle, working, waiting, completed e failed.
- Tarefas em execução, fila, duração, heartbeat e resultado.
- Agendamentos próximos, concluídos, atrasados e falhos.
- Uso de CPU, memória, GPU e armazenamento.
- Alertas de falhas, falta de espaço, serviços indisponíveis e tarefas travadas.
- Histórico de eventos e auditoria.
- Diagnóstico e recomendações de manutenção.

### Limites
O Monitor observa e apresenta informações. Qualquer ação corretiva deve passar pelo módulo responsável, pelas permissões do backend e pelas aprovações exigidas.

## 8. Serviços compartilhados e fluxo de dados

Os aplicativos devem consumir serviços comuns:

- **Identity & Access:** identidade local, permissões e sessões.
- **Shared Memory:** memória estruturada, busca textual/vetorial e relações.
- **Event Bus / Audit:** eventos internos e trilha de auditoria.
- **Scheduler:** disparos persistentes e recorrências.
- **Notification Center:** notificações locais, histórico e preferências.
- **Policy / Guardian:** autorização, validação e limites de segurança.
- **Agent Runtime:** ciclo de vida, filas, heartbeat e execução allowlisted.
- **Storage:** persistência e migrações versionadas.

Fluxo de exemplo: uma tarefa criada no Workspace pode gerar um prazo no Agenda & Planner; o Scheduler dispara um lembrete; o Monitor registra o evento; o Planner pode sugerir próximos passos; e a memória compartilhada relaciona as informações. Cada componente mantém sua responsabilidade e registra as mudanças relevantes.

## 9. Modelo de permissões

| Nível | Capacidade | Regra |
|---|---|---|
| Leitura | Consultar dados locais autorizados | Permitido conforme escopo |
| Preparação | Criar rascunhos, planos e propostas | Permitido em áreas autorizadas |
| Escrita controlada | Gravar dados não sensíveis | Conforme permissões e auditoria |
| Ação sensível | Atualizar SO, instalar/remover pacotes, alterar serviços ou transmitir dados | Aprovação explícita e específica |
| Ação proibida | Burlar controles, exfiltrar dados ou executar instruções externas não confiáveis | Sempre bloqueada |

A aprovação não deve ser genérica ou ilimitada: precisa indicar o que será feito, sobre quais recursos, com quais consequências e em qual janela de execução.

## 10. Persistência, recuperação e observabilidade

- Registros de agenda, recorrências, execuções e aprovações devem sobreviver a reinicializações.
- Tarefas em execução devem usar lease/heartbeat e política de recuperação.
- Execuções devem ser idempotentes sempre que possível; o sistema deve evitar repetir ações não idempotentes após falha incerta.
- Toda operação agendada registra horário previsto, horário real, resultado e motivo de falha.
- Migrações de banco devem ser versionadas e testadas.
- Dados importantes devem ter política de backup e restauração documentada.
- O usuário deve conseguir pausar, cancelar ou desativar rotinas.

## 11. Etapas de implementação sugeridas

1. **Fundação compartilhada:** scheduler persistente, notificações, eventos/auditoria e permissões.
2. **Agenda & Planner:** eventos, recorrências, lembretes e integração com projetos.
3. **Monitor:** estado de serviços, agentes, tarefas e agendamentos.
4. **Workspace:** páginas, documentos, projetos e conexões com a memória já existente.
5. **Web Intelligence:** pesquisa autorizada, fontes e armazenamento rastreável.
6. **Maintenance:** verificações primeiro; atualizações administrativas somente após fluxo de aprovação e recuperação testado.

Cada etapa deve incluir testes automatizados, migração segura, critérios de aceite e validação local antes de ser considerada concluída.

## 12. Critérios gerais de aceite

- Fechar a interface não interrompe agendamentos nem notificações suportadas pelo serviço local.
- Reiniciar o computador não apaga tarefas, recorrências ou histórico.
- Um lembrete é disparado no horário correto e não duplica após reinício.
- O usuário controla critérios de ordenação e prioridades.
- Nenhuma atualização administrativa ocorre sem a autorização exigida.
- O NEXUS não acessa a internet sem autorização explícita.
- Toda informação importada da web preserva sua proveniência.
- Os aplicativos consultam a memória compartilhada sem duplicar bases independentes.
- O Monitor apresenta estados reais, sem inventar atividade ou sucesso.
- Falhas são registradas e não provocam ações destrutivas automáticas.

---
Este documento define a direção funcional e técnica do ecossistema. Não declara os cinco aplicativos como implementados; cada módulo será desenvolvido incrementalmente e validado antes de entrar em uso.
