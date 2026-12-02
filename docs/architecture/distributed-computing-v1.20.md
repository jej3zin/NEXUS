# Computação distribuída do Foundation v1.20.0

## Pulso Vital

O planejador usa CPU e memória disponível do dispositivo local. Para VRAM usa a
maior quantidade livre em uma GPU detectada. O operador pode cadastrar até 20
perfis estimados com requisitos de NPU, digest SHA-256 do modelo e custo relativo.
A consulta local usa o catálogo do Ollama quando o requisito inclui um digest e lê os aceleradores Linux de drivers NPU reconhecidos. Um recurso desconhecido ou um digest diferente exclui o candidato quando exigido.
O dispositivo local tem preferência. Entre os demais candidatos compatíveis vale o
menor custo informado, com desempate pela ordem do cadastro.

A simulação indica capacidade declarada no momento da consulta. Para usar a
sugestão no benchmark, associe o perfil ao ID de um nó autorizado, consulte o
inventário de execução e confirme o destino. Cadastrar um perfil no painel não
autoriza conexões.

## Executar e repetir

O benchmark compara o tempo de SHA-256 de 16 MiB sintéticos gerados no nó. O
contrato aceita somente a versão do algoritmo e um UUID. O executor verifica
o digest conhecido e devolve o tempo do cálculo em nanossegundos. Esse número
exclui a conexão SSH e a inicialização. O workload mede CPU. Dados de modelos,
conversas e arquivos de trabalho ficam fora do protocolo.

A API local exige o bearer do perfil e o Guardian. O destino inicial é local.
Uma execução remota exige confirmação e uma aprovação de uso único vinculada ao
nó, usuário, porta e trabalho. Os modos offline e privado negam essa aprovação.

Cada coordenador e executor admite um trabalho de cada vez. O executor reserva o
UUID no SQLite antes do cálculo, limita novos trabalhos a 12 por minuto e mantém
até 10.000 recibos. Repetir o UUID no mesmo executor recupera o tempo original.
Uma reserva sem recibo após interrupção retorna conflito. O operador decide se
inicia outro UUID. A quota total evita expirar IDs e reexecutar silenciosamente.

O coordenador supervisiona a operação por até 12 s. Cancelar, parar o Guardian ou
remover o cadastro do nó encerra o canal e descarta a resposta. A desconexão
interrompe o cálculo entre blocos. Um resultado já persistido continua recuperável.
O arquivo `compute-disabled` no diretório de dados do executor também bloqueia
novos pedidos e interrompe o cálculo. As retiradas de autorização são prospectivas.

## Conectar um nó OpenSSH

O executor é opcional. Em um nó sob seu controle, use uma conta Linux dedicada,
sem acesso aos dados do desktop, com uma instalação do backend Foundation. Um
wrapper de caminho fixo inicia o módulo com a instalação dessa conta. Por exemplo:

```sh
#!/bin/sh
cd /opt/NEXUS/apps/backend || exit 1
exec /opt/NEXUS/apps/backend/.venv/bin/python -m nexus.compute_worker
```

O administrador registra o wrapper como subsistema do sshd e restringe a conta
a esse comando. Exemplo para a conta dedicada `nexus-worker`:

```
Subsystem nexus-compute-v1 /usr/local/libexec/nexus-compute-worker
Match User nexus-worker
    AuthenticationMethods publickey
    DisableForwarding yes
    PermitTTY no
    PermitUserRC no
    ForceCommand /usr/local/libexec/nexus-compute-worker
```

Instale a chave pública do coordenador em authorized_keys da conta dedicada,
com a opção `restrict`. O operador administra separadamente a conta, as chaves e
o serviço SSH. Na pasta privada do perfil do **coordenador** (a mesma do
`api-token`), configure:

- `compute-peers.json` com até 16 destinos. Exemplo:
  `{"lab":{"host":"worker.example.org","port":22,"user":"nexus-worker"}}`.
- `compute-key-lab` com a identidade SSH dedicada, modo 0600, legível pelo
  cliente sem interação. O cliente usa a chave específica do ID.
- `compute-known-hosts` com a chave de host conferida por um canal independente.
  Para porta diferente de 22 use a forma `[host]:porta` do OpenSSH.

O cliente usa OpenSSH em modo batch com conferência estrita da chave de host,
sem encaminhamento e sem agente de chaves. O frontend recebe somente os IDs.
Nenhum serviço novo é aberto pelo Foundation. Não há varredura de rede,
instalação automática ou provisionamento de modelos nos nós.

## Contratos locais

- `GET /api/v1/compute/peers` lista IDs de execução e versão do protocolo.
- `POST /api/v1/compute/jobs` aceita `id`, `peer` e `confirmed`.
- `POST /api/v1/compute/jobs/{id}/cancel` solicita a interrupção da operação ativa.

O SQLite de recibos pertence ao executor e fica no diretório de dados privado
do Foundation. A mesma conta Linux controla esse armazenamento e a configuração SSH.
O planejamento de modelos não executa inferência multi-nó. llama.cpp, Ollama e
LocalAI permanecem referências para adaptadores futuros.
