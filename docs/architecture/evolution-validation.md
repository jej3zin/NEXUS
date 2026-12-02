# Validação local de evolução e da Forja

## Requisitos

- **UX-014.** Conservar as identidades dos modelos e o critério de comparação. Para uma promoção, reunir também evidência da versão candidata, auditoria do Guardian, integridade das memórias, compatibilidade no equipamento alvo e autorização explícita.
- **UX-015.** Apresentar o estado do isolamento e o histórico de validação aplicável à revisão. A operação do monitor e desta interface é somente leitura.

## Decisões

| Decisão | Motivação | Consequência |
| --- | --- | --- |
| Versionar a suíte como `specialist-exact-v3` | Um modelo testado atingiu o limite da saída e interrompeu a comparação inteira em v2. | A v3 registra um caso com término explícito por limite como falha daquele caso. Resposta interrompida pelo transporte continua invalidando a execução. Os resultados v1 e v2 mantêm o significado original. |
| Verificar identidade e perfil ao longo da execução | Uma troca de tag ou configuração durante a comparação invalida o resultado. | O backend verifica os digests dos modelos, a versão de transporte Ollama, o perfil e o Guardian. Cada relatório inclui a versão do Ollama, o SHA-256 da suíte, o ambiente observado e os parâmetros solicitados. |
| Calcular a revisão a partir dos casos persistidos | Pontuações agregadas podem ocultar regressões individuais. | O backend recompõe as contagens. Uma regressão nos relatórios compatíveis retidos prevalece sobre ganhos. A cobertura exige Planejador, Arquivista e Revisor. Considera-se até 100 relatórios recentes, com até dez execuções em destaque por par. |
| Sondar o Bubblewrap com um programa fixo | A presença do executável não demonstra o funcionamento dos namespaces. | A Forja mostra verificações de rede, arquivos, sessão e ambiente. O diagnóstico não recebe arquivos do candidato. |
| Consultar o diário pela base e pelo candidato exatos | O SHA do candidato sozinho não identifica a base de comparação. | A Forja exige monitor atualizado e árvore limpa. Um resultado favorável no diário exige o registro do início. É apresentado como relato do diário local, sem atestar publicação ou permissão de instalação. |

## Arquitetura

A interface React chama comandos Tauri. O Rust comunica-se por loopback com o backend FastAPI autenticado. A comparação usa somente o catálogo Ollama local, com o mesmo limite de geração do chat. As avaliações ficam na base SQLite da Foundation. A revisão de evidências usa uma transação de leitura. A Forja consulta o estado privado do monitor Linux e o seu diário independente em modo somente leitura. O Guardian verifica a autorização antes de calcular ou retornar evidência protegida.

## Critérios de qualidade

- Os dois modelos recebem os mesmos casos sintéticos e parâmetros. A ordem de execução alterna. Um relatório completo contém seis casos por especialista e nenhum caso pode receber crédito após atingir explicitamente o limite.
- Um ganho preliminar exige cobertura dos três especialistas e ausência de regressões nos relatórios compatíveis retidos. A geração permanece NX-001 enquanto faltarem as evidências de promoção.
- O teste da Forja informa bloqueio quando o namespace de usuário estiver indisponível. O registro de validação de outra base ou candidato é excluído, inclusive na presença de histórico favorável.
- Testar no Tauri com WebKitGTK, persistir o resultado, reabri-lo pela interface e conferir o digest. Restaurar uma cópia criada pela interface em um segundo backend temporário e verificar o conteúdo das memórias. O procedimento usa o backend e o binário da mesma revisão.

Com Ollama local ativo e os dois modelos previamente instalados, execute a partir de `apps/desktop`, com as dependências de smoke test do CI disponíveis:

```sh
xvfb-run -a python smoke_native.py src-tauri/target/release/nexus-desktop \
  --ollama-model smollm2:135m --compare-model qwen2.5:0.5b
```

A execução usa dados temporários. Para evidência de funcionamento offline, rode o backend, o Ollama e o Tauri no mesmo ambiente sem rede externa.
