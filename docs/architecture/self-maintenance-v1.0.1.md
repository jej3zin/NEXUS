# NEXUS Self-Maintenance v1.0.1 — núcleo

**Status:** implementação inicial do núcleo (dry-run + apply de logs/cache/tmp).  
**Escopo desta entrega:** limpeza confirmada e allowlisted sob o data root do Foundation.  
**Fora de escopo nesta etapa:** timer de 6 h, limpeza no startup/shutdown automático, painel desktop, otimização SQLite VACUUM, exclusão de órfãos fora de `logs/`, `cache/` e `tmp/`.

## Objetivo

Impedir acúmulo de lixo digital (logs, cache e temporários) sem risco de apagar banco, credenciais, backups ou evidências.

## Modelo de segurança

- Somente caminhos sob `${XDG_DATA_HOME:-$HOME/.local/share}/nexus/foundation`.
- Árvores permitidas: `logs/`, `cache/`, `tmp/`.
- Arquivos protegidos por nome (nunca elegíveis): `nexus.db*`, `api-token`, marcadores Guardian, `backup-*.db`, `recovery-*.db`, locks.
- Symlinks, arquivos de outro UID e escapes de diretório são recusados.
- Teto por execução: 500 candidatos e 512 MiB.
- Profundidade máxima de varredura: 6.
- Dry-run (`POST /api/v1/maintenance/cleanup/preview`) exige `maintenance.cleanup.preview`.
- Apply (`POST /api/v1/maintenance/cleanup/apply`) exige `confirmed=true`, revision SHA-256 idêntica e `maintenance.cleanup.apply`.
- Apply serializa com o lock de manutenção existente e publica sob `Guardian.authorized_publication`.
- Parada do Guardian ou mudança de epoch cancela a operação.

## Retenção padrão (segundos)

| Categoria | Retenção |
|-----------|----------|
| logs | 7 dias |
| cache | 24 horas |
| tmp | 24 horas |

Arquivos mais novos que a retenção não entram no plano.

## Contratos

### POST `/api/v1/maintenance/cleanup/preview`

Resposta:

- `revision` — digest do plano
- `policy_seconds` — política aplicada
- `candidate_count` / `candidate_bytes`
- `truncated` — true se o limite de candidatos foi atingido
- `items[]` — `{path, bytes, mtime, category}`

### POST `/api/v1/maintenance/cleanup/apply`

Corpo: `{ "revision": "<sha256>", "confirmed": true }`

Resposta: `{ removed_count, freed_bytes, removed, truncated_list }`

## Testes

`apps/backend/tests/test_self_maintenance.py` cobre:

- exclusão de protegidos e arquivos recentes do plano
- estabilidade do revision
- apply com revision inválida vs. válida
- recusa de symlink

## Limitações conhecidas

- Não há execução periódica automática nesta entrega.
- Não há detecção avançada de “arquivo em uso” além de falha de `unlink` e checagem de mtime/size.
- Não remove diretórios vazios residualmente (apenas arquivos regulares elegíveis).
- Não altera a política de retenção de backups já existente em `resources_api`.

## Próximos passos sugeridos

1. Hooks opcionais de startup/shutdown em modo dry-run report-only.
2. Painel de manutenção no desktop com confirmação explícita.
3. Rotação de logs estruturados quando o backend passar a escrever em `logs/`.
4. Testes negativos de regressão no suite Foundation completo.
