# NEXUS Sovereign — Identidade, soberania de dados e controle do proprietário (R1)

Data: 31/12/2026. Estado: proposta documental para pesquisa futura, não implementada nem homologada. Complementa [arquitetura](nexus-architecture-and-skills.md), [AEGIS](nexus-aegis.md), [Evolution](nexus-evolution-r1.md) e [Veritas](nexus-veritas-r1.md). A conclusão da independência operacional é a prioridade exclusiva vigente.

## 1. Finalidade

Garantir que o proprietário autorizado controle sua instalação, identidade, dados, chaves, dependências e conexões do NEXUS. Soberania significa portabilidade, transparência, consentimento e controle efetivo sob direitos, licenças e restrições aplicáveis; não significa propriedade sobre dados de terceiros, imunidade a regras legítimas ou autonomia da IA para preservar a própria existência contra o usuário.

A instalação deve funcionar localmente nas capacidades disponíveis, inclusive sem conta remota obrigatória para as funções locais. Operações que dependam de serviços externos podem ficar indisponíveis e precisam comunicar essa restrição honestamente. Nenhuma promessa de anonimato absoluto ou funcionamento ilimitado sem recursos físicos.

## 2. Princípios

- Local/offline por padrão; conexões externas e compartilhamentos opcionais, delimitados e auditáveis.
- O proprietário autorizado pode interromper, revogar, desconectar, exportar, restaurar e desinstalar. O modelo não pode vetar decisões humanas legítimas, recriar permissões ou realizar persistência/replicação clandestina.
- Menor privilégio e separação das identidades de pessoas, dispositivos, serviços, modelos, Dots e pares.
- Nenhuma credencial em prompts, memória geral, logs comuns ou artefatos publicados.
- Dados não devem sair sem autorização cabível, finalidade explícita e minimização.
- Portabilidade não depende de assinatura ativa de um serviço externo, dentro do escopo de dados e formatos que o NEXUS pode controlar legitimamente.
- Não desenvolver criptografia própria sem necessidade demonstrada; avaliar primitivas e bibliotecas consolidadas, auditadas e compatíveis antes de implementação. Não prometer que criptografia protege dados já acessíveis a um processo comprometido.
- Guardian e PQD-001 continuam responsáveis por autorização e auditoria. Sovereign organiza identidade e propriedade, não um caminho alternativo de acesso.

## 3. Componentes lógicos

Inventariar e reutilizar mecanismos existentes de identidade, configuração, permissões, memória, backup e armazenamento. Os nomes são responsabilidades conceituais e não impõem novos serviços.

| Componente | Responsabilidade |
| --- | --- |
| Identity Registry | Identidades locais, perfis, dispositivos e serviços; separação entre identidade do NEXUS e do LLM |
| Local Authority | Vínculo de proprietário autorizado, recuperação e administração independente do modelo |
| Key Vault | Gestão isolada de segredos, chaves, rotação, revogação e recuperação |
| Data Registry | Inventário de dados, finalidade, proveniência, licença, sensibilidade e retenção |
| Consent & Egress | Políticas de uso e saída de dados, escopo, destinatário, autorização e recibos |
| Portability Manager | Exportação/importação auditáveis com formatos versionados e validação |
| Dependency Registry | Inventário de fornecedores, licenças, funções substituíveis e restrições offline |
| Recovery Authority | Recuperação autorizada de identidade e dados, sem restaurar privilégios revogados |
| Control Surface | Painel e mecanismo local independente do LLM para pausar, revogar, desconectar e encerrar |

## 4. Identidades e ciclo de confiança

| Identidade | Finalidade e limite |
| --- | --- |
| Proprietário autorizado | Administração local; autenticação adequada e controle efetivo |
| Usuário convidado | Acesso explicitamente limitado; sem privilégios implícitos de dono |
| Instalação NEXUS | Identificador persistente e portável conforme política; não depende do modelo |
| Dispositivo | Identidade de equipamento autorizado e revogável |
| Serviço/plugin/modelo | Identidade técnica com escopo mínimo e dependências declaradas |
| Dot/especialista | Identidade e delegação vinculadas à tarefa e aos recibos, sem autoridade herdada além do escopo |
| Par remoto | Identidade verificada e autorização específica; não ganha confiança por compartilhar software ou rede |

Separar identificação de autenticação, autorização e verificação de proveniência. Um par autenticado não é necessariamente confiável e mensagens recebidas não são comandos privilegiados. Inicialização, vínculo, renovação, revogação e troca de proprietário devem ocorrer sob fluxo autenticado, com confirmação adicional proporcional ao risco e histórico auditável. Não presumir que o aparelho físico identifica seu proprietário legítimo.

A recuperação deve ser administrada independentemente do modelo, com procedimento documentado e testado. Permitir rotação de chaves e revogação de dispositivos. Comprometimento ou perda de credencial deve restringir operações afetadas sem criar bypass de autenticação. Não prometer recuperação de conteúdo criptografado se todas as chaves e meios de recuperação forem perdidos.

## 5. Dados e permissões

| Classe | Regra proposta |
| --- | --- |
| Público autorizado | Consulta/indexação conforme licença e finalidade; distribuição somente quando permitida |
| Pessoal | Acesso local limitado à finalidade consentida; portabilidade, correção e retirada conforme regras |
| Privado/restrito | Acesso explícito e granular, sem compartilhamento padrão |
| Segredo/credencial | Cofre isolado, sem passagem ao LLM quando a ferramenta puder usar referência limitada |
| Operacional/auditoria | Registro mínimo necessário, proteção de integridade, retenção configurada |
| Conteúdo de terceiros | Respeitar direitos, licenças, finalidade, confidencialidade e consentimentos aplicáveis |

Registrar preferências, arquivos, memória, conhecimento e artefatos separadamente de permissões. Consentimento para importar um arquivo não implica consentimento para redistribuir, treinar, enviar a terceiros ou indexar todo o conteúdo. Uma autorização de tarefa não equivale a acesso ilimitado ao diretório ou à rede. Corrigir e excluir dados conforme decisão autorizada e política de retenção legítima; informar limites de cópias já distribuídas e backups existentes.

## 6. Fluxo de saída de dados

1. Identificar origem, classe, finalidade, destinatário, volume e duração.
2. Verificar se operação pode ser resolvida localmente e se exposição é necessária.
3. Minimizar ou anonimizar/pseudonimizar quando apropriado, sem prometer impossibilidade de reidentificação.
4. Verificar direitos de uso e políticas Guardian; solicitar aprovação quando exigida.
5. Fornecer apenas dados e credenciais estritamente necessários à ferramenta/serviço autorizado.
6. Registrar recibo sem incluir segredo ou conteúdo privado desnecessário.
7. Permitir interrupção e revogação de novas transferências; informar que dados já recebidos por terceiros podem não ser recuperáveis.

Rede bloqueada por padrão para processos que não precisem de rede. Aplicar limites por serviço e finalidade; não usar Tor, I2P, VPN ou P2P para esconder atividades do proprietário ou contornar políticas legítimas. Nenhuma publicação automática de memória, credenciais, dados pessoais, backups completos ou estado da instalação.

## 7. Proteção de segredos e chaves

- Avaliar soluções locais adequadas (por exemplo, gerenciadores de segredo do Linux, OpenBao e armazenamento criptografado), com dependências, licenças e comportamento offline verificados antes de adoção.
- Chaves de identidade, autenticação, criptografia de dados e assinatura de atualizações devem ter finalidades distintas e ciclo de vida documentado.
- Criptografia em repouso e em trânsito deve complementar isolamento, controle de acesso, atualização e backups; não substituí-los.
- Evitar expor chaves ao modelo, logs, comandos não protegidos ou ferramentas não autorizadas. Favorecer referências a segredos, operações mediadas e credenciais limitadas/temporárias quando a ferramenta suportar.
- Recuperação, rotação, revogação e descarte de chaves devem ser testados em laboratório, com mecanismos de backup e autenticação apropriados.
- Não alterar criptografia, discos, configuração de sistema, chaves ativas ou acesso do proprietário sem autorização específica.

## 8. Portabilidade e continuidade

Exportação autorizada e seletiva: identidade/configuração portável, preferências, memórias autorizadas, catálogo de habilidades, documentos, conhecimento, proveniência, histórico de decisões permitido, manifestos de dependências e esquemas. Exportações não incluem por padrão credenciais, tokens, chaves privadas, dados de outros usuários, conteúdos sem direito de exportação ou permissões reutilizáveis. Se chaves precisarem ser transportadas, fluxo separado e protegido, informado e autorizado.

Propor formatos abertos e documentados, como JSON/JSONL, CSV onde adequado, Markdown, arquivos originais autorizados e backups SQLite consistentes obtidos por mecanismo apropriado. Validar esquema, integridade, licença, compatibilidade, tamanho e conteúdo antes de importação. Não copiar diretamente um banco ativo como garantia de consistência. Restaurar primeiro em ambiente isolado. O modelo substituto não se torna mais privilegiado por importar memória.

Separar backup (recuperação histórica), sincronização (coerência entre dispositivos) e distribuição pública. Nenhuma destas implica permissão para outra. Cópias sensíveis devem ter criptografia, retenção, testes de recuperação e destino explicitamente autorizado. Sincronização não substitui backup desconectado. Revogações e correções vigentes devem continuar efetivas após restauração; não reativar permissões e credenciais obsoletas.

## 9. Independência de fornecedores

Registro de cada dependência proposta: finalidade, versão, licença, requisitos, formato de dados, funções offline, endpoint, custo e eventual envio de dados, alternativa local, formato de exportação, estratégia de substituição e limitações.

A instalação deve degradar de modo explícito quando modelo, API, repositório, ferramenta, plugin ou serviço externo se torna indisponível. A identidade, memória e políticas não ficam presas ao fornecedor de LLM. Avaliar adaptadores substituíveis e compatibilidade de contratos. Preservar fontes e licenças sem prometer direito de copiar serviços proprietários, modelos ou dados não autorizados.

## 10. Interface do proprietário — proposta

Painel local independente da disponibilidade do modelo, com:
- Identidades e dispositivos vinculados, sessões, roles e revogação.
- Histórico de consentimentos e delegações, recursos acessados, validade e destinatários.
- Conexões de rede e transferências, com modo offline e bloqueio de acesso.
- Inventário e classificação de dados, operações de exportação, correção e exclusão, avisos de irreversibilidade.
- Estado de backups, chaves e recuperação sem revelar os segredos.
- Dependências externas, funções indisponíveis e alternativas locais verificadas.
- Botões acessíveis de pausar, desconectar, revogar e encerrar; o mecanismo efetivo deve existir fora da decisão do modelo.

Desligamento normal e emergencial são ações legítimas do proprietário. Ao parar, interromper atividades e impedir reinicialização contrária ao estado autorizado; não propagar nem iniciar cópias ocultas. Recuperação e retomada só conforme política explícita do proprietário. Comandos devem retornar estados verificáveis, não apenas confirmação textual da IA.

## 11. Backlog documental futuro

| ID | Pesquisa proposta | Evidência de aceitação futura |
| --- | --- | --- |
| SOV-01 | Auditoria de identidade e controle existentes | Inventário de usuários, dispositivos, serviços, escopos e lacunas sem duplicar Guardian |
| SOV-02 | Identidade local, autenticação e revogação | Dispositivo/par revogado perde acesso; convidado não administra |
| SOV-03 | Gestão de chaves e segredos | Segredo não vaza para modelo/log e rotação/revogação funciona em laboratório |
| SOV-04 | Inventário, classificação e retenção dos dados | Dados privados não são tratados como públicos; correção/exclusão respeitadas |
| SOV-05 | Consentimento e controle de saída | Transferências não autorizadas bloqueadas com recibos verificáveis |
| SOV-06 | Exportação/importação portável | Migração isolada validada sem segredos ou privilégios indevidos |
| SOV-07 | Independência de fornecedores e compatibilidade | Troca ou ausência de fornecedor preserva identidade, memória permitida e políticas |
| SOV-08 | Backup, chaves e recuperação | Restauração comprovada; revogações vigentes não são reaplicadas como permissões antigas |
| SOV-09 | Painel e desligamento independente | Proprietário pausa, desconecta, revoga e encerra mesmo com LLM indisponível |
| SOV-10 | Integração com Guardian, AEGIS e NexusNet | Menor privilégio, trilha de recibos, nenhum compartilhamento automático ou bypass |

## 12. Limites

As metas e nomes SOV são propostas de pesquisa posterior. Não houve implementação, avaliação de ferramentas, teste criptográfico, geração de chaves, transferência de dados, alteração de disco, instalação, merge ou deploy. Preservar Guardian, PQD-001, Launcher, instalação ativa e PRs em homologação. A prioridade exclusiva de independência operacional permanece inalterada.
