# NEXUS Resources v0.7.0

Local resource telemetry for CPU, RAM, storage and optional NVIDIA GPU. Guardian-protected read-only monitoring, bounded sampling and graceful degradation. Basic RAM admission exists for local generation and agents; shared operation-specific admission remains planned; no automatic process termination, driver changes or remote compute. Desktop dashboard and regression tests required.

The current implementation admits local generation and agent requests using a 512 MiB available-RAM floor; this is not a shared resource reservation or a guarantee of sufficient capacity. Resource status includes swap capacity/free bytes, configured temporary filesystem and system /tmp free bytes and available inodes. Unknown or invalid samples are null, not zero. These additional observations do not change admission policy, delete files, disclose temporary paths or terminate processes. GPU probe failure versus absence, cgroup limits, shared admission and target-hardware measurements remain separate consolidation requirements.


### Admissão sob limites cgroup v2 (consolidação v1)

O backend já possui uma instância por perfil, protegida por lease de arquivo. O slot de geração é compartilhado no processo. A telemetria continua reportando RAM física em `ram`; `cgroup_memory` informa limite e margem dos níveis visíveis de cgroup v2, e `effective_ram` usa o menor valor entre a margem do sistema e do cgroup. A admissão de modelos/compute e os perfis de agentes usam essa margem; o agente reavalia ao adquirir o slot. Cgroup v2 ilegível permanece desconhecido e impede admissão; hierarquia sem limites visíveis ou não v2 conserva a admissão física anterior. A inspeção assume o mount convencional /sys/fs/cgroup. Não altera cgroups, não reserva memória, não mede o limite de um servidor Ollama em outro cgroup e não implementa quotas CPU/VRAM ou exclusão entre perfis diferentes. Testes reais e medições continuam obrigatórios.
