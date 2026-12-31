# Autonomia operacional — A01/A02 R2

31/12/2026. Base R1: PR #167 `f9e0f87ea82411f30a474a84239c133885b7ca8a` com Foundation e Validation aprovados (4345 backend, 223 frontend, 23 Rust). Independência: PR #166 congelada em `cbb5dd59d5dd33ae1a64dfb5aa36ec337eefffc0`. Nenhuma alteração de Launcher, instalação, Guardian ou PQD-001.

## Implementação

- Recibo de repasse com SHA-256 canônico sobre projeto, definição de destino, número da tentativa, resultado produzido e conteúdo integral das fontes aceitas utilizadas (inclusive nota de aceite e definição). Nunca é autorização, assinatura digital ou proteção contra um escritor malicioso com acesso integral ao banco.
- Revalidar fontes diretas, inclusive conteúdo além dos excertos, antes de publicar o resultado. Verificar cadeia de dependências aceitas com visita única por fonte e rejeição de ciclos. Resultado adulterado, ausente ou incompatível não é oferecido como repasse válido e não pode ser aceito; candidato derivado de fonte inválida não recebe nova tentativa.
- Preservar resultados legados sem digest quando identidade, dependências e excertos correspondem exatamente. A interface identifica essa limitação separadamente. Não há migração nem reescrita de registros históricos. Um escritor que possa recalcular ou remover hashes pode adulterar a evidência; proteção contra ataque com acesso de escrita arbitrário está fora do contrato.
- Última checagem de Guardian/epoch antes de devolver histórico ou atividade, confirmar aceitação e publicar resultado. Reversão transacional diante de revogação observada. Nenhuma ampliação de autoridade.
- Acrescentar smoke nativo da sugestão de lote, sem execução implícita, e sua rejeição após mudança de checkpoint. Ativar o smoke de recuperação/coordenação existente no CI de desktop. Sem execução de modelo real nessa etapa.

## Testes

`python -m unittest discover -s tests -p test_project_coordination.py -v`: 11/11 PASS, 7 adicionais à R1; SQLite e Guardian independentes reais, RAM simulada. Mudança de nota fora do excerto, alteração legada, falha transitiva, replay entre projetos, persistência após reinício do store, revogação durante leitura, publicação e aceite. Compilação sintática Python: PASS. Frontend e smoke nativo aguardam CI no novo SHA.

## Pendências

Revisão física posterior no Launcher, somente após resistência e autorização. Ainda não há orquestração persistente automática de Dots, inferência real entre especialistas ou execução recorrente Mission. Próxima etapa: revisar integração consentida com Dots e a observabilidade de evidências sem conceder permissões novas.
