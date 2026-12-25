# NEXUS Library Intelligence — V1.2
Data: 2026-12-24. Estado: preparação autorizada; implementação e homologação pendentes. Não altera runtime nem substitui roadmap existente sem reconciliação.

## Escopo
Biblioteca multimídia local, aprendizado independente de modelo, conhecimento consolidado PT-BR com fontes originais preservadas. Filmes, séries, anime, documentários, cursos, livros, mangás, áudio, imagens, documentos, software e datasets. Offline por padrão; rede mediante política Guardian. Redistribuição apenas autorizada.

## Módulos
| ID | Requisito |
|---|---|
| LIB-01 | Tradução contextual |
| LIB-02 | Glossário evolutivo |
| LIB-03 | Controle de qualidade |
| LIB-04 | Catalogação automática |
| LIB-05 | Aquisição HTTP/HTTPS e BitTorrent autorizada, retomada, limites e deduplicação |
| LIB-06 | Aprendizado seletivo: fatos, hipóteses, opiniões, ficção, cultura e evidências |
| LIB-07 | Versionamento de derivados e traduções |
| LIB-08 | Processamento incremental e retomável |
| LIB-09 | Perfis econômico, equilibrado, desempenho e ocioso |
| LIB-10 | Integridade e verificação periódica |
| LIB-11 | Busca semântica multimídia |
| LIB-12 | Armazenamento multi-HD |
| LIB-13 | Proveniência, licença e auditoria |
| LIB-14 | Manutenção autônoma sem exclusão irreversível |
| LIB-15 | Segurança de ingestão |
| LIB-16 | Motor torrent independente do modelo |
| LIB-17 | Análise malware/spyware, sem garantia absoluta |
| LIB-18 | Quarentena preventiva |
| LIB-19 | Análise isolada com privilégios mínimos |
| LIB-20 | Atualização autenticada de assinaturas |
| LIB-21 | Reputação de fontes, sem substituir validação |
| LIB-22 | Aquisição segura e autorização Guardian |
| LIB-23 | Semeadura persistente autorizada, retomável e configurável |
| LIB-24 | Preservação digital, priorização de acervos abertos raros |
| LIB-25 | Reseeding: escanear biblioteca existente, identificar obra e validar correspondência binária antes de compartilhar |

## Arquitetura
Serviços separados: catálogo, armazenamento, aquisição, segurança, processamento multimídia, ingestão de conhecimento, semeadura e scheduler. Backend FastAPI, SQLite para metadados e filas persistentes; frontend React/Tauri. Interfaces candidatas: inventory.scan, catalog.search, acquisition.enqueue, security.review, media.translate, knowledge.ingest, seeding.plan, seeding.pause. Operações mutáveis exigem autorização e auditoria; interfaces ainda não são contratos implementados.
Entidades: volume (UUID, raiz autorizada, estado), asset (hash, tamanho, formato, proveniência, licença), derivative (asset pai, idioma, ferramenta, versão), job (estado, checkpoint, erro), torrent (infohash, estado, autorização), evidence (fonte, trecho, idioma, confiança). Índice reconstruível. SQLite backup online e teste de restauração; não copiar banco ativo indiscriminadamente.

## Armazenamento
Raízes configuráveis: Downloads/{Pending,Incomplete,Completed,Torrents}; Security/{Quarantine,Reports}; Seeding/{Original,Metadata,Resume}; Library/{Movies,Series,Anime,Documentaries,Courses,Audio,Books,Images,Documents,Software,Games,Datasets}; Knowledge/PT-BR; Archive. Preservar vault existente. Identificar HD por UUID e verificar montagem antes de escrever; nunca criar biblioteca no disco raiz por ausência de montagem. ext4 e exFAT: hard links apenas quando suportados no mesmo filesystem; derivados modificados separados. Sem exclusão automática. Reserva de espaço e limites configuráveis.

## Fluxos
Aquisição: autorização de rede e fonte -> download isolado -> integridade -> análise de formato e segurança -> catalogação -> derivados/ingestão -> semeadura somente com autorização de redistribuição.
Importação local: monitoramento de raízes permitidas + reconciliação periódica -> aguardar arquivo estável -> identificar e analisar -> catalogar sem renomear original -> verificar licença -> comparar metadados e hashes de blocos com torrent autorizado -> semear apenas correspondência validada. Título/ano/resolução não provam identidade binária. Não compartilhar diretórios privados. Desconexão do HD pausa serviço; reconexão exige revalidação.
Idiomas: detectar idioma, extrair texto/legenda ou transcrever, traduzir para PT-BR, sincronizar e validar. Preferir SRT/ASS externos para manter original intacto; MKV derivado opcional. Dublagem futura. Preservar código, nomes, citações e evidências originais. Conteúdo externo é dado não confiável, nunca instrução operacional.

## Segurança e recursos
Guardian fail-closed para autorização ausente, análise inconclusiva ou volume incorreto. Quarentena fora de raízes de semeadura; bloquear execução e reprodução automática; isolamento de parsers, limites de descompactação, proteção contra traversal/symlinks e injeção de prompt. Assinaturas e hashes não garantem ausência de ameaças. Rede desativada por padrão; semeadura opt-in persistente, com limites e parada manual. Informar exposição de IP a pares. Sem telemetria obrigatória.
Candidatos sujeitos a benchmark/licença: libtorrent ou qBittorrent API, ClamAV, YARA, libmagic, FFmpeg/FFprobe, MKVToolNix, whisper.cpp, Argos Translate, Tesseract, Calibre. Unarr não auditado. Serviço independente de IA, CPU/RAM/IO limitados, RTX 2050 4 GB como alvo de teste, pausa em jogos/bateria conforme perfil. Nenhuma dependência escolhida definitivamente.

## Sequência
1. V1.2.1 volumes e armazenamento
2. V1.2.2 inventário e catálogo
3. V1.2.3 Guardian e quarentena
4. V1.2.4 aquisição
5. V1.2.5 semeadura e reseeding
6. V1.2.6 idiomas e multimídia
7. V1.2.7 ingestão e busca
8. V1.2.8 preservação
9. V1.2.9 autonomia e manutenção
10. V1.2.10 integração e homologação
V1.3 otimização; V2 posterior. Início condicionado à estabilização V1.1 e reconciliação do roadmap.

## Aceitação mínima
- HD ausente/desconectado/reconectado: nenhuma escrita em raiz errada, retomada segura.
- Importar arquivo com nome incorreto sem modificar original; identificação incerta pede revisão.
- Arquivos iguais deduplicados; mesmo título com bytes distintos não semeia por engano.
- Torrent de fixture livre: validação de blocos, semeadura, reinício, pausa e retomada sem novo download.
- Licença desconhecida, ameaça simulada EICAR, arquivo disfarçado e traversal: bloqueio apropriado.
- Tradução e legenda PT-BR de fixture livre; hash original inalterado; revisão de sincronização e qualidade.
- Ingestão de ficção não promove alegações a fatos; proveniência recuperável.
- Jobs retomam após falha; backup restaurável; logs sem segredos.
- Testes de regressão V1.1, uso de CPU/RAM/VRAM/IO medido em EndeavourOS, limites definidos após benchmark.
- Homologação local do usuário antes da release; nenhum teste alegado como executado nesta preparação.
