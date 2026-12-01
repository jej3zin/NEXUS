# NEXUS NEXUS Workspace — proposta v1.15.0

## Objetivo
Organizar documentos, notas, tabelas e conhecimento em um workspace local próprio, interoperável com Obsidian.

## Escopo implementado

- [x] Documentos e notas Markdown: edição, busca, etiquetas, arquivo e três revisões.
- [x] Tabelas tipadas e decisões persistidas no SQLite.
- [x] Vínculos a projetos, tarefas, decisões e memórias.
- [x] Migração explícita dos dados antigos do WebView.
- [x] Exportação versionada, prévia e sincronização externa confirmada.
- [x] Monitor de divergências opt-in, histórico paginado e recuperação de arquivos ausentes.
- [x] Contratos de dados, integração Tauri e testes de regressão.

A lista indica implementação no código, não aprovação de todos os testes.
A sincronização funciona no diretório gerenciado e preserva arquivos existentes.
Não inclui colaboração entre instalações, edição automática de arquivos de terceiros,
renderização HTML, monitoramento permanente ou acesso a diretórios arbitrários.

## Requisitos e arquitetura

- Foundation, Python/FastAPI, SQLite, React/TypeScript e Tauri; sem novas dependências.
- Dependência PR #26 mesclada. Verificar atualização da base antes do merge.
- Banco local no diretório Foundation; migrações transacionais até o esquema 9.
- API autenticada no loopback, cliente Tauri e permissões Guardian.

| Componente | Responsabilidade |
|---|---|
| `nexus/workspace_collections.py` | Coleções tipadas e controle de revisão |
| `nexus/workspace_api.py` | Exportação, histórico, monitor, checkpoint, restauração e aplicação |
| `nexus/schema.py`, `nexus/schema_objects.py` | Migrações e verificação do esquema |
| `src-tauri/src/workspace.rs` | Transporte autenticado e restrito ao backend |
| `WorkspaceNotesPanel.tsx`, `WorkspaceTablesPanel.tsx` | Edição e organização |
| `WorkspaceVaultHistory.tsx`, `WorkspaceVaultMonitor.tsx` | Revisão externa e monitoramento |

## Segurança e limites

- Autorização explícita para intercâmbio com vault e verificações Guardian.
- Caminhos fixos, nomes derivados de UUID e SHA-256, rejeição de links e
  arquivos inseguros; criação exclusiva sem sobrescrita.
- Controle de concorrência por revisão, digest e transação; falhas não
  substituem silenciosamente o armazenamento por localStorage.
- Limites de tamanho, quantidade, tipos e caracteres compatíveis com o desktop.
- O monitor é somente leitura de documentos; o Guardian registra auditoria.
- Backup SQLite inclui bases registradas e checkpoints; documentos externos
  nunca capturados e outros arquivos do Obsidian exigem backup independente.

## Validação e critérios de merge

- [x] Testes de unidade, API, migrações, concorrência, backup e restauração adicionados.
- [x] Testes de contratos frontend e smoke nativo adicionados.
- [ ] CI completo aprovado no SHA final, incluindo backend, frontend, Rust e smoke.
- [ ] Revisão visual no Linux alvo; resultados locais não devem ser confundidos com CI.
- [ ] Revisão final de segurança, base atualizada e autorização de merge.

Resultados históricos de CI não substituem a validação do HEAD final.

## Estado

Implementação em revisão. A PR permanece em rascunho até conclusão das verificações.

## Notas locais implementadas

Criação, edição e pesquisa de até 50 notas Markdown ativas no banco SQLite da Foundation. A edição trabalha com texto Markdown. O editor não renderiza HTML nem compartilha notas entre instalações. O intercâmbio com o vault gerenciado é supervisionado.
Cada nota conserva até três versões anteriores. Use **Versões anteriores** para carregar uma versão no editor e **Salvar nota** para confirmá-la. Notas criadas antes desse recurso são aceitas sem histórico. Notas podem ser vinculadas a projetos locais e filtradas pelo vínculo. Se o backend estiver indisponível, o identificador do projeto é preservado e o rascunho pode ser editado, mas não gravado. Cada versão anterior também guarda o vínculo da época. O intercâmbio de arquivos exige confirmação explícita.

Cada nota aceita até oito etiquetas de até 28 caracteres, separadas por
vírgulas. A busca inclui as etiquetas e o filtro por etiqueta pode ser
combinado com o filtro de projeto. As etiquetas ficam no Workspace e
acompanham as versões locais da nota.

Use **Arquivar nota salva** para liberar uma vaga na lista ativa. Em
**Notas arquivadas**, você pode consultar o texto ou restaurar a nota com
seus vínculos e versões. O arquivo comporta até 50 notas e compartilha a
limite total de 100 notas com as notas ativas.

Em **Vínculo com memória**, busque uma memória existente do Foundation
e selecione o resultado antes de salvar a nota. O Workspace armazena
apenas o identificador da memória junto à nota e às suas revisões. O
vínculo continua editável se o backend estiver indisponível. Remover o
vínculo preserva a memória original.


## Importação e exportação Markdown

**Importar Markdown ou TXT** lê UTF-8 e preenche o editor com uma nova
nota. O primeiro título Markdown, quando presente, vira o título da nota.
A importação só entra na coleção depois de **Salvar nota**.

**Exportar nota salva para o vault** grava uma cópia Markdown na pasta
Foundation `Vault/NEXUS-managed`, com um nome derivado do identificador da
nota e do conteúdo. A escrita é autorizada pelo Guardian e arquivos
existentes são preservados. O app informa o caminho após exportar.
Vínculos e versões ficam na coleção local. Ao escolher um projeto da nota,
o editor lista as tarefas desse projeto. Trocar de projeto limpa a seleção
da tarefa antiga. As versões guardam o vínculo e o editor preserva a
referência se a tarefa estiver indisponível.

Para trazer alterações do Obsidian, edite o arquivo exportado mantendo
o título Markdown e a linha em branco que o separa do corpo. De volta ao
Workspace, abra a mesma versão salva e use **Revisar alterações do vault**.
A prévia carrega o arquivo correspondente ao conteúdo exportado. Use
**Carregar versão do vault no editor** e **Salvar nota** para confirmar.
Os vínculos locais são preservados e a versão anterior fica no histórico.
O fluxo é manual e vinculado à versão que foi exportada. Se a nota local
já mudou, abra **Versões anteriores** e use **Revisar exportação desta
versão no vault**. Quando houver alterações dos dois lados, compare o
texto original, o atual e o do vault. Você pode levar o texto do vault ao
editor para conciliar as mudanças ou preparar uma nova nota a partir dele.
A consulta a versões anteriores depende do histórico local disponível.

Em **Decisões do workspace**, registre uma decisão e seu motivo. O editor
permite vincular uma decisão a cada nota. Ao salvar uma nova versão, o
vínculo anterior fica no histórico e pode ser recuperado junto com o texto.
O registro comporta até 50 decisões locais.


## Tabelas locais

Em **Tabelas do workspace**, crie uma tabela com colunas de texto,
número ou sim/não. Os campos podem ficar em branco. Depois de criar a
tabela, use **Novo registro** ou **Editar registro** e confirme em
**Salvar registro**. As alterações são persistidas no SQLite local. O limite é
de dez tabelas, seis colunas por tabela e trinta registros por tabela.

## Conflitos de edição local

Antes de salvar uma nota, decisão ou tabela, o Workspace verifica se a
coleção mudou desde a leitura. Se mudou, o salvamento é interrompido.
Para notas, carregue a versão atual ou mantenha o rascunho como nova nota.
Para decisões, atualizar a lista mantém o formulário aberto. Para tabelas,
carregar a versão atual encerra a edição do registro aberto.

O backend compara a revisão esperada e grava em uma transação SQLite. Em caso de revisão obsoleta, retorna HTTP 409. Não depende de Web Locks. Conflitos com arquivos externos ao app são revisados pelo fluxo manual do vault descrito acima.


## Persistência SQLite e migração do WebView

As coleções de notas (incluindo arquivo, etiquetas, vínculos e até três revisões),
decisões e tabelas usam a tabela versionada workspace_collections no banco
Foundation. A migração transacional do esquema 6 para 7 não altera as
memórias existentes. GET e PUT autenticados em /api/v1/workspace/collections/{name}
usam os nomes fixos notes, decisions e tables. PUT exige expected_revision;
a primeira versão é 1 e um conflito retorna HTTP 409 sem sobrescrever dados.
As permissões workspace.read e workspace.write são auditadas pelo Guardian
sem registrar conteúdo. A API valida os contratos, identidades, limites e tipos.

Quando o banco ainda não contém uma coleção e existe uma cópia antiga no
WebView, o painel pede importação explícita. O registro antigo não é excluído,
e a gravação de novos dados fica bloqueada até a importação. Um banco
já inicializado nunca é sobrescrito por essa cópia antiga. Se a importação
falhar, recarregue para confirmar o estado real. Não há fallback de escrita
para localStorage quando o backend está indisponível. Os backups SQLite
existentes passam a incluir as coleções. Exports Markdown permanecem arquivos
separados do banco e requerem backup próprio.

A validação do aplicativo nativo e do fluxo completo de migração é obrigatória antes do merge. A sincronização bidirecional automática e o backup de arquivos externos continuam fora da implementação comprovada.


## Histórico de exportações e recuperação de arquivos Obsidian

O esquema Foundation 8 mantém a base Markdown imutável de cada exportação
registrada, independentemente do limite de três revisões da nota. A consulta
explícita ao histórico compara a base, a nota local salva e o arquivo do
vault: iguais, alteração local, alteração externa, conflito, ausente ou
inválido. Nenhum arquivo é sobrescrito automaticamente.

No histórico, o usuário pode revisar o conteúdo externo no editor, registrar
uma cópia de segurança do arquivo exatamente como foi lido (verificada por
SHA-256), ou restaurar a base/cópia de segurança se o arquivo estiver ausente.
Uma alteração após a consulta exige nova leitura antes de criar a cópia.
A restauração usa criação exclusiva e recusa arquivos existentes, links
simbólicos e substituições. As cópias registradas ficam no SQLite e entram
no backup padrão do banco. O limite global é de 1.000 bases e 2.000 cópias;
não há exclusão automática. Um erro durante a exportação pode deixar uma
base registrada sem arquivo; o histórico permite recuperá-la.

Exportações anteriores ao esquema 8 não aparecem automaticamente: ao
exportar novamente a versão local correspondente, a base é registrada e
o arquivo já existente é preservado (HTTP 409). Arquivos antigos sem uma
versão local conhecida e alterações nunca capturadas exigem backup manual.
A integração continua local e supervisionada. O monitor opcional de sessão descrito abaixo não é um serviço permanente de sincronização do vault.


## Monitoramento supervisionado do Obsidian

O painel de Workspace oferece uma consulta manual e monitoramento opcional
em sessão. Por padrão o monitor está desligado. Ao ativá-lo, a aplicação
consulta somente exportações já registradas, em páginas de até 50 entradas,
com intervalo de 1 segundo entre páginas e 30 segundos entre ciclos.
Cada consulta usa a nota realmente gravada no SQLite, e verifica o arquivo
no diretório gerenciado, sem aceitar caminhos arbitrários. Apenas metadados
e estados de divergência são enviados ao painel. O ciclo pode ser
interrompido pelo usuário; ao sair da página Workspace ou desmontar o painel, o monitor é desligado e não são iniciadas novas consultas. Falhas e bloqueios do Guardian interrompem o monitor, exigindo
nova ação explícita. O monitor não grava arquivos nem importa alterações.
A resolução permanece supervisionada no histórico da nota, incluindo
preservação de cópias e comparação entre base, versão local e externa.

O monitor não é um daemon, não usa rede externa e não monitora arquivos
não registrados ou outros diretórios do Obsidian. Exportações antigas
continuam preservadas; a publicação de uma nova versão é não destrutiva.


## Aplicação transacional de alterações externas

O esquema 9 registra a última base sincronizada de cada exportação sem
alterar a base original. Em uma alteração exclusivamente externa, o
painel oferece preparação e confirmação da sincronização. O backend
revalida a revisão global da coleção, o SHA-256 dos bytes externos, a
base compartilhada e as permissões Guardian. A revisão anterior da nota,
a cópia exata do arquivo externo e a nova base são gravadas na mesma
transação SQLite. Vínculos, etiquetas e identidade são preservados.
Arquivos externos jamais são modificados por esta operação. Alterações
concorrentes, arquivos ausentes/inválidos, notas arquivadas ou divergência
dos dois lados impedem a aplicação. Uma segunda alteração externa usa
a última base sincronizada, permitindo ciclos sucessivos sem falsos conflitos.

A publicação de alterações locais permanece não destrutiva: cria uma
nova exportação identificada pelo conteúdo, em vez de sobrescrever
o arquivo Obsidian anterior. O monitor detecta automaticamente; o
usuário confirma a aplicação de conteúdo. Não existe importação
desassistida nem sincronização de diretórios arbitrários.


## Revisão de contratos e desempenho

O histórico usa paginação de até 20 exportações, ordenadas por data e digest,
com cursor vinculado à nota; o monitor global continua paginado em 50.
A comparação de Markdown trata CRLF e LF como equivalentes, preservando
os bytes originais e seus digests para recuperação. A restauração da
exportação original é distinta da restauração de um checkpoint mais recente.
Os limites textuais do SQLite respeitam unidades UTF-16 do desktop.
Valores inteiros que não podem ser representados exatamente pelo tipo
numérico JavaScript são rejeitados antes da gravação.
