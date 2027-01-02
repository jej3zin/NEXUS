# R26 — inicialização do backend com auditorias simultâneas

01/01/2027, horário de Brasília. NEXUS V1.4 A01/A02, PR #167 em rascunho. Branch feature/operational-autonomy-a01-a02-r1 sobre master (f22ff27e81def5618ca5b9a7497e82228ead199c). Base R25 em c8be355c18285d8d8401eb7d1a13926ac2b8d2aa. SHA candidato e CI registrados na PR. Referências preservadas da #166 em cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0 e da #168 em 94ecebb19b7794ab1181f2b70f9697afd763c0c5.

## Resultado

O backend concluiu a inicialização com dois relatórios de delegação suspensos em processos separados, nos quatro cenários avaliados. O registro de acesso pode exigir escrita depois da inicialização. No perfil local com DELETE, as duas leituras prolongadas impediram essa escrita até a liberação.

| Perfil descartável | SQLite | Inicialização R25¹ | Inicialização R26 | Saúde e delegações autenticadas na R26 durante a leitura | Após liberação |
|---|---|---|---|---|---|
| Local | DELETE | SQLITE_BUSY | Concluída | HTTP 503 | HTTP 200 |
| Local | WAL | Concluída | Concluída | HTTP 200 | HTTP 200 |
| Gerenciado | DELETE | SQLITE_BUSY | Concluída | HTTP 200 | HTTP 200 |
| Gerenciado | WAL | Concluída | Concluída | HTTP 200 | HTTP 200 |

¹ A reprodução inicial da R25 usou uma leitura suspensa. A R26 ampliou o cenário para duas. Em ambos os casos houve somente um servidor por perfil. A trava de serviço permaneceu ativa.

## Alterações

A observação de transações em perfis sintéticos confirmou que, em DELETE, a confirmação de uma transação de escrita sem mudanças podia aguardar aproximadamente cinco segundos e retornar SQLITE_BUSY. A verificação do esquema era a primeira barreira. O mesmo problema foi reproduzido isoladamente na retenção e na fila. Os quatro ajustes em apps/backend/nexus mantêm a reserva de escrita durante a decisão.

- schema.py verifica todos os objetos mesmo na versão atual. Libera a transação vazia com rollback quando não há criação nem migração. Criação e migrações continuam transacionais.
- daily_journal.py só executa a remoção se houver entradas vencidas, usando o mesmo instante para verificar e remover.
- agents.py verifica a propriedade das tarefas e só confirma a recuperação se houver tarefas abandonadas. Nenhuma execução é disparada na abertura.
- main.py verifica se o Guardian incorporado já está parado no perfil gerenciado. Se necessário, grava e confere a parada antes de prosseguir. A autoridade permanece no Guardian independente, aberto antes da inicialização do esquema. A falha na gravação obrigatória impede que o serviço fique pronto.

Não houve mudança de política, de permissões, de esquema, de modo de diário ou de prazos. Não foram modificados os módulos de controle e armazenamento do Guardian.

## Verificação

Em apps/backend/tests/test_delegation_contention.py, quatro combinações de perfil e diário exercitam o ciclo de vida real do FastAPI em modo offline. Cada uma usa dois projetos sintéticos com seis recibos distintos. Os leitores param antes da publicação. O teste verifica autenticação, revogação, recuperação dos relatórios, integridade e preservação das tabelas de projeto e da fila. No perfil local, o controle independente de teste pertence aos leitores externos. A API desse perfil utiliza o registro de acesso incorporado. Nos perfis gerenciados, a API também observa a revogação compartilhada.

Dois casos adicionais cobrem o bloqueio da parada obrigatória com reabertura posterior e a persistência de trabalhos necessários. Após dois inícios, apenas o registro vencido foi excluído, a tarefa sem dono teve uma interrupção e o Guardian incorporado permaneceu parado.

Linux, Python 3.12.16 e SQLite 3.55.0. Cópia parcial da revisão, com os módulos do backend recuperados pelo SHA base. Em apps/backend, com o pytest temporário em /tmp/r26test, foram executados os comandos abaixo.

```bash
python -m compileall -q nexus tests
PYTHONPATH=/tmp/r26test python -m pytest -q tests/test_delegation_contention.py -k 'backend_' --tb=short
PYTHONPATH=/tmp/r26test python -m pytest -q tests --tb=short
```

A compilação retornou 0. A seleção inicial na base retornou 1 com duas falhas em DELETE e três aprovações. A seleção final retornou 0 com seis aprovações. Na regressão local, 352 aprovações e uma falha, saída 1. O caso test_revision_and_batch_api recebeu 403 por indisponibilidade da leitura de RAM efetiva. A mesma falha ocorreu com os arquivos da base. Com uma amostra de 4 GiB apenas nesse teste via plugin temporário local, a regressão retornou 0 com 353 aprovações e dois avisos de dependências. O plugin não faz parte da candidata. A preparação dos projetos reutiliza a amostra sintética da R24. Não houve inferência.

Ensaios adicionais com PYTHONPATH=.:tests:/tmp/r26test python, em roteiros temporários, saída 0 nas execuções finais.

- /tmp/r26-probe.py comparou as transações antes e depois. A confirmação de esquema atualizado, a retenção vazia e a recuperação vazia deixaram de bloquear a abertura. No perfil gerenciado só a primeira abertura exigiu gravar a parada incorporada.
- /tmp/r26-http.py executou o Uvicorn com HTTP em 127.0.0.1 e porta efêmera. O ambiente recusou a criação do socket Unix na primeira tentativa. Com loopback, as quatro combinações iniciaram, recusaram acesso sem credencial e recuperaram os mesmos relatórios após a liberação.
- /tmp/r26-embedded.py manteve as duas leituras durante a consulta autenticada em DELETE local. Saúde e delegações responderam 503 em 5,14 s e 5,21 s. Após a liberação, ambas responderam 200.

## Limites e continuidade

O início ocioso bem-sucedido não garante disponibilidade para escritas obrigatórias. O próximo passo sugerido é medir a resposta da interface a essa indisponibilidade temporária, incluindo invalidação de recibos e recuperação após a liberação. Manter a exigência de auditoria para cada consulta autenticada.

Perfis descartáveis, sem homologação física. Launcher, instalação ativa, PQD-001 e ensaios externos preservados. Sem merge ou deploy. Reverter o commit da R26 devolve o comportamento da R25 sem migração de dados e reintroduz as confirmações vazias.
