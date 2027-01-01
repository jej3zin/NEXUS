# NEXUS Resources — v0.7.0

**Estado:** implementação de telemetria e admissão básica descrita na revisão de origem, com complemento da consolidação V1. Não constitui prova de admissão global ou homologação atual.

## Objetivo

Monitorar CPU, RAM, armazenamento e GPU NVIDIA opcional localmente, em modo somente leitura protegido pelo Guardian, amostragem limitada e degradação controlada.

## Implementação registrada e limites

- Admissão básica de RAM para geração local e agentes; limiar de 512 MiB de RAM disponível. Admissão compartilhada específica por operação permanece planejada na descrição inicial; o limiar não é reserva compartilhada ou garantia de capacidade.
- Estado de recursos inclui capacidade e bytes livres de swap, bytes livres e inodes disponíveis no filesystem temporário configurado e em `/tmp`. Amostras desconhecidas ou inválidas são null, não zero.
- Observações adicionais não alteram a política de admissão nem excluem arquivos, nem revelam caminhos temporários, nem encerram processos.
- Sem término automático de processos, mudanças de driver ou computação remota nesta entrega.
- Diferenciar falha de detecção e ausência de GPU; limites de cgroup, admissão compartilhada e medições no hardware alvo são requisitos de consolidação separados. Painel desktop e testes de regressão são necessários.

## Admissão sob limites cgroup v2 (consolidação v1)

O backend já possui uma instância por perfil, protegida por lease de arquivo. O slot de geração é compartilhado no processo. A telemetria continua reportando RAM física em `ram`; `cgroup_memory` informa limite e margem dos níveis visíveis de cgroup v2, e `effective_ram` usa o menor valor entre a margem do sistema e do cgroup. A admissão de modelos/compute e os perfis de agentes usam essa margem; o agente reavalia ao adquirir o slot. Cgroup v2 ilegível permanece desconhecido e impede admissão; hierarquia sem limites visíveis ou não v2 conserva a admissão física anterior. A inspeção assume o mount convencional /sys/fs/cgroup. Não altera cgroups, não reserva memória, não mede o limite de um servidor Ollama em outro cgroup e não implementa quotas CPU/VRAM ou exclusão entre perfis diferentes. Testes reais e medições continuam obrigatórios.

## Referências

- [Texto original fixado na revisão de origem](https://github.com/jej3zin/NEXUS/blob/f7f71bccb15803e35e3f47d225d95d433c246ff7/docs/architecture/resources-v0.7.md).
- [Recursos e independência](resources-independence.md).
