# Gerenciador de Ciclo de Vida — NEXUS Foundation

## Decisão do fundador
Escopo aprovado: instância única, autostart opcional, carregamento espectral, watchdog, encerramento seguro, reinício integrado, recuperação, gerenciamento de recursos, atualização validada com rollback, opções de fechamento e supervisão systemd de usuário no Linux.

## Requisitos e critérios de aceitação

| Recurso | Critério de aceitação | Estado |
| --- | --- | --- |
| Inicialização conjunta | Backend local saudável, autenticado e com SQLite disponível antes de abrir o desktop; falha impede a abertura e limpa processos próprios. | Launcher implementado na PR #118; testes ainda por validar |
| Encerramento conjunto | Encerrar a sessão do desktop e backend, dar prazo limitado às tarefas para finalizar e preservar dados consistentes; nunca matar Ollama ou serviços externos. | Supervisor inicial implementado; coordenação de tarefas e validação pendentes |
| Instância única | Bloqueio exclusivo por usuário, segunda abertura direciona à sessão existente; corrida de inicialização não inicia dois backends. | Bloqueio por usuário e ativação via socket local implementados; foco real depende do compositor |
| Autostart | Opção explícita, desativada por padrão; iniciar somente na sessão gráfica apropriada; desativar sem afetar serviços legados. | Entrada XDG explícita implementada; validação no login pendente |
| Splash | Espectro roxo oficial, etapas reais e mensagens de falha; não simular progresso. | Pendente |
| Watchdog | Detectar saída ou falha de saúde; recuperar somente falhas recuperáveis com tentativas limitadas e backoff; não reiniciar após desligamento intencional. | Após a primeira inicialização saudável, watchdog verifica a cada 10 s; saída ou três falhas seguidas acionam até duas recuperações do backend mantendo a janela |
| Reiniciar | Reiniciar os dois componentes sem terminal, com desligamento ordenado e sem sessões duplicadas. | Configurações → Inicialização envia pedido confirmado ao supervisor local |
| Recuperação | Diagnóstico local, acesso aos logs sem segredos, versão anterior e reparo autorizado; não modificar dados silenciosamente. | Diagnóstico do launcher disponível. Reparo e reversão pendentes |
| Recursos | Liberar processos e recursos próprios, incluindo descendentes, e verificar ausência de órfãos; preservar serviços externos. | Limpeza de grupos de processos no launcher; supervisão robusta pendente |
| Atualização | Verificar integridade, executar validação isolada, preservar configuração e dados, promover versão autorizada e reverter falhas com migrações compatíveis. | Pendente |
| systemd --user | Unidade/scope da sessão com controle por cgroup, encerramento de descendentes mesmo se supervisor falhar; sem root, sem restart após saída voluntária. | Atalho usa unidade transitória com KillMode=mixed e Restart=no; ensaio real pendente |
| Tray | Abrir/restaurar a janela, status, notificações, configurações, reiniciar e encerrar; usar logo oficial aprovada na PR #117. | Pendente |

## Semântica do botão fechar

- **Encerrar completamente (padrão):** finalizar frontend e backend.
- **Minimizar para a tray:** ocultar a janela, mantendo desktop e backend ativos; reabrir a mesma instância. Se a bandeja estiver indisponível, não esconder a única janela.
- **Perguntar:** oferecer as duas ações e cancelamento, sem escolha automática silenciosa.
- A opção Encerrar no menu da tray sempre encerra a sessão inteira.
- Preferência local persistida; restaurar padrão retorna ao encerramento completo.
- Nenhum watchdog ou serviço de autostart deve reabrir o sistema após desligamento intencional na sessão atual.

## Ordem de implementação proposta
1. Validar launcher, testes de falha, encerramento e propriedade dos processos.
2. Integrar supervisão systemd, instância única, atalho e autostart opcional.
3. Integrar tray, splash, preferências de fechamento e reinício.
4. Implementar watchdog limitado, diagnóstico e recuperação.
5. Integrar atualização validada e rollback com os mecanismos locais já existentes.
6. Executar testes automatizados e smoke nativo Linux, incluindo Wayland/X11 quando disponíveis.

## Limites
A aprovação é de requisitos, não de merge sem testes. O launcher existente ainda depende do ponto de entrada em scripts/launch-foundation.py; executar diretamente o binário Tauri não inicia a API. A limpeza por cgroup é necessária para cobrir morte abrupta do supervisor. Não há implementação ou teste dos itens marcados pendentes neste registro documental.

Na sessão gerenciada, **Configurações → Inicialização** consulta o supervisor
e permite alterar o início no login quando o aplicativo usa um binário
compilado. O estado da opção vem do arquivo XDG do usuário. Uma entrada
externa com o mesmo nome é preservada. Reinício requer confirmação. A
bandeja e suas artes finais seguem pendentes.


## Diagnosticar a inicialização no Linux

Na raiz do repositório, execute `python3 scripts/launch-foundation.py --diagnose`.
Se o atalho usa outro executável, acrescente `--binary /caminho/para/nexus-desktop`.
O comando informa se o Python do backend e o desktop são executáveis, se há
uma sessão gráfica no ambiente atual e qual é o estado da entrada de autostart.
Em `systemd_user_unit`, `LoadState=not-found` pode ser normal após o término
da unidade transitória. O valor `null` indica que a consulta não obteve estado.
