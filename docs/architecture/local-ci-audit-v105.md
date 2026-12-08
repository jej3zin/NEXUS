# v105 — auditoria do Local CI/CD (#63)

Base: `f55af39eefac9ead56015a5faf7a8b711c29cce0`; origem histórica: `6a804656efa68792d9cfea0aba29dfcb702d65e2`. Comparados 77 caminhos da PR histórica. O monitor atual usa descoberta local, sem acesso remoto, sem instalação automática; não restaurar o controlador histórico nem as unidades de acesso remoto ausentes sem revisão de autoridade.

R1: validar tabela de diário antes da leitura e das gravações, rejeitar views/estrutura divergente/triggers, validar identidade e data dos eventos, reautorizar a publicação das consultas. Monitor independente mantém a mesma definição SQL. Recuperados testes de API que faltavam, novos casos de regressão para esquema e revogação. Testes locais pendentes. Nenhuma permissão nova ou instalação habilitada. Não confundir validação de estrutura com autenticidade criptográfica dos eventos: evidências de instalação ainda precisam dos contratos de SHA e aprovação do controlador.
