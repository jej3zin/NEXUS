
## Consulta e histórico no Foundation

Em **Portal Espectral → Catálogo de tecnologias**, consulte os candidatos
por nome e confira release, commit, estratégia, licença declarada e SHA-256
do arquivo de licença. As referências foram obtidas da release pública
de cada projeto em 02/12/2026. Fixar a revisão e o conteúdo da licença
identifica a base para revisão técnica e jurídica.

O catálogo v2 exige IDs únicos e registros inativos. Abrir, concluir ou
revogar uma revisão exige justificativa, confirmação e a ação Guardian
`technology.review`. O registro usa o digest da ficha completa e o número
da última decisão para detectar edição concorrente ou mudança de versão.
A revisão anterior continua acessível no histórico paginado. A consulta
usa `technology.read`. A migração SQLite 10 → 11 cria o histórico local.
Os endpoints de catálogo, histórico e decisões ficam em
`/api/v1/technology-registry`. A instalação de provedores segue separada.
