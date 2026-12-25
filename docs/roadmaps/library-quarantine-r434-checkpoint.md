# R4.34 — Correções de segurança do candidato (25/12/2026, America/Sao_Paulo)

PR #147; parent bca735b626904d78264ee5cf675d7076143fdbb7. Escopo: desenvolvimento interno sem ativação, merge, instalação ou mudança de política.

## Evidência anterior (parent)
- CI Foundation e Validation aprovados.
- R4.33a: amostra benigna suspeita, EICAR detectado, engine 1.5.5.
- R4.33b: interrupção 5,03 s, sem unidades residuais.
- R4.33c: RuntimeError, zero publicações, estado inconclusivo na recuperação, origem preservada. A implementação anterior convertia cancelamento no hash de verificação em RuntimeError; esta é a causa provável do log, não há traceback confirmando o caminho exato.
- R4.33d: configuração de 2 GiB/50% de um núcleo/32 tarefas/120 s observada; grupo observado vazio após cancelamento. Não houve teste de exaustão.

## Correções
- Revogação/cancelamento distinguido de falha de integridade no workflow e verified_input.
- O_PATH/NOFOLLOW e fstat antes de abrir para I/O; identidade revalidada; FIFO e symlink não acessados como conteúdo.
- Admissão por flock em arquivo privado estável em /run/user/UID, um scanner candidato por usuário entre processos cooperantes. Marcador da unidade gravado antes da tentativa de lançamento e retido se limpeza não for confirmada. Não apagar/substituir lock; nenhum procedimento automático de recuperação ainda. Uma falha de confirmação pode exigir intervenção autorizada; não presumir que ausência de launcher significa fim do serviço.
- Consultar systemd para verificar unidade inativa/ausente e, quando apresentado, cgroup vazio; encerrar unidade em falha e manter marcador se resultado incerto. RuntimeMaxSec segue como fallback independente.
- Evidência CLEAN com identidade do motor/assinaturas explicitamente desconhecida é recusada. Não é atestado de autenticidade nem de idade das assinaturas: o candidato continua sem CLEAN, identidade da base permanece unverified. Não foi alterado o comando físico de análise, nem a ativação padrão.

## Evidência atual
Python do sistema 3.13.5; 7 testes de admissão/entrada/contrato + 14 de executor passaram (21/21, exit 0). Testes de flock com dois processos reais; subprocessos benignos reais para a execução; controle systemd simulado em testes unitários. Compileall exit 0. Testes pytest completos e homologação física no novo SHA pendentes.

## Pendências e rollback
Revalidar no PC: resposta real systemctl show após sucesso e cancelamento, bloqueio entre processos, revogação, ausência de unidade/cgroup residual, recuperação supervisionada de marcador retido e controle sob carga. A admissão é por usuário e processo cooperante, não cobre scanners externos nem orçamento agregado de snapshots antes do executor. Necessário comprovar identidade exata e atualidade de base assinada, cobertura e limites; revisão independente. Permanecer desativado até homologação. Reverter commit candidato se necessário; nenhuma mudança na master, schema ou instalação.
