# v105 — auditoria do Local CI/CD (#63)

Base: `f55af39eefac9ead56015a5faf7a8b711c29cce0`; origem histórica: `6a804656efa68792d9cfea0aba29dfcb702d65e2`. Comparados 77 caminhos da PR histórica. O monitor atual usa descoberta local, sem acesso remoto, sem instalação automática; não restaurar o controlador histórico nem as unidades de acesso remoto ausentes sem revisão de autoridade.

R1: validar tabela de diário antes da leitura e das gravações, rejeitar views/estrutura divergente/triggers, validar identidade e data dos eventos, reautorizar a publicação das consultas. Monitor independente mantém a mesma definição SQL. Recuperados testes de API que faltavam, novos casos de regressão para esquema e revogação. Testes locais pendentes. Nenhuma permissão nova ou instalação habilitada. Não confundir validação de estrutura com autenticidade criptográfica dos eventos: evidências de instalação ainda precisam dos contratos de SHA e aprovação do controlador.

R2: rejeição de JSON ambíguo (chaves duplicadas, constantes não finitas e profundidade excessiva) em relatório e recibo; comparação estrita dos tipos do recibo; conferência da identidade do arquivo após leitura. Mantidos SHA explícitos, revisão do operador e contratos de artefato. Nove casos novos; testes locais pendentes. Não constitui atestado de origem criptográfico nem certificação da execução real.

R2 executada: 62/63 PASS, EXIT_CODE 1; JSON com 2000 níveis aceito pelo runtime Python 3.12.16. R3 aplica limite explícito de 32 níveis antes de decodificar, contabiliza objetos/listas e ignora delimitadores escapados dentro de strings; rejeita também overflow numérico para infinito. Sete novos casos de fronteira. Reteste pendente.

R3: 70/70 PASS, 0.79s, EXIT_CODE 0. R4: exigir política APPROVAL_REQUIRED para validação, inclusive após consumo do grant; revalidar revogação e prazo após consulta systemd, rejeitar propriedades duplicadas. Seis casos novos (2 grant, 4 conclusão); execução systemd simulada. Preservada unidade transitória e cleanup do grupo. O sandbox nativo e cancelamento real ainda requerem ensaio.

R4: 67/67 PASS, 1.40s, EXIT_CODE 0. R5: estender exigência de política APPROVAL_REQUIRED à instalação e bootstrap; revalidar durante execução, permitir rollback do ponteiro sem reiniciar serviços quando política revogada, inclusive sem mudança de época. Seis casos novos. Testes locais pendentes, nenhuma instalação real.

R5: 113/113 PASS. R6: 2183 backend/Local CI e 100 frontend PASS; 34 skips opt-in; sandbox nativo e gráfico PASS; 4 warnings. R7: substituir fork por spawn no worker de descoberta remota manual, separar transporte importável, revalidar política de aprovação e prazo após recebimento. Quatro novos casos; sem acesso remoto nos testes. A descoberta remota explícita já existe na base, mas monitor agendado permanece offline e instalação automática continua bloqueada. Não confundir os dois caminhos. Reteste pendente.
