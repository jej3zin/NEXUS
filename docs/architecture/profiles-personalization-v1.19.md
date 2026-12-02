# Perfis e personalização do Foundation v1.19.0

## Sessões do Foundation no Linux

Encerre o NEXUS atual antes de trocar de sessão. Com o ambiente virtual do backend
e o executável Tauri de release já preparados, execute na raiz do repositório:

```sh
python3 scripts/start-profile.py trabalho --mode balanced
```

O iniciador reserva a porta local 8765, inicia a API, verifica a saúde com o token
do perfil e abre o desktop. Fechar o desktop encerra a API. Se a porta estiver
ocupada, o iniciador encerra antes de abrir a janela. O nome aceita até 40
letras minúsculas ASCII, algarismos, hífens e sublinhados.

Cada sessão nomeada tem diretórios XDG próprios sob
`${XDG_DATA_HOME:-$HOME/.local/share}/nexus-profiles`. O token da API, o banco,
as memórias, a parada do Guardian e o armazenamento WebKit ficam nesse perfil.
A inicialização tradicional continua usando o perfil original. A troca de sessão
reinicia os processos e as aprovações. Perfis da mesma conta do Linux compartilham
o acesso do usuário ao sistema de arquivos, dispositivos e serviço Ollama.

| Modo | Efeito |
| --- | --- |
| balanced | Mantém os limites usuais do chat e persiste os dados da sessão. |
| economy | Limita a resposta do chat a 512 tokens e usa duas threads de CPU no Ollama. |
| performance | Solicita contexto de 4096 tokens no chat sem roteamento explícito. |
| offline | O Guardian nega a permissão de transporte externo. O Ollama local continua disponível. |
| private | Usa diretórios temporários novos e bloqueia o transporte externo pelo Guardian. |
| development | Habilita logs de diagnóstico do servidor mantendo as regras de permissão. |

O modo privado remove os diretórios da sessão ao fechar normalmente. Um desligamento
abrupto do sistema pode deixar dados no disco. Arquivos exportados pelo usuário e
serviços externos ao processo, incluindo Ollama, têm retenção própria.

## Estúdio de Identidade

O Perfil do Armário organiza aparência e voz dentro da sessão atual. A opção
Padrão preserva preferências anteriores. Há espaço para oito perfis adicionais e
vinte aparências por perfil. Trocar de Armário mantém a conversa e o banco ativos.

O avatar inicial é a esfera espectral roxa. Ana e Arthur oferecem figuras
estilizadas com voz padrão e controles de estatura, musculatura, busto, quadris,
rosto, cabelo, vestuário e acessório. O apelido e a voz podem ser escolhidos
independentemente. Editar ou importar muda a prévia. Aplicar ativa a escolha.
O JSON de transferência admite apenas a versão e os campos de aparência reconhecidos.
Restaurar o padrão mantém as combinações salvas.

## Movimento e áudio

Configurações → Acessibilidade controla escala e animações. O movimento reduzido
do sistema continua sendo respeitado. No Estúdio de Identidade, o controle de volume
afeta os efeitos de interação do chat, notificações e conclusões. Zero silencia os
efeitos. Os canais de voz mantêm seus controles próprios. A leitura de uma mensagem e
a voz das notificações usam a voz nativa da aparência ativa.

Cada categoria admite um WAV local após confirmação de direito de uso. A importação
aceita PCM mono de 16 bits, entre 8 e 48 kHz e até dois segundos, com cabeçalho PCM
padrão. O app armazena o som localmente. A prévia exige ação explícita. Restaurar
uma categoria recupera seu efeito original.
