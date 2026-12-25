# R4.37b — Identidade das assinaturas (25/12/2026)

PR #147, parent 5d663d7790c4d6406e8f811b5b93fde0b5fd5a9a. Sem merge, ativação, instalação ou mudança de política.

## Evidência anterior recebida
R4.36a: 21 testes PASS. R4.36b: candidato benigno suspicious, cancelado interrupted, admissão liberada. R4.37a no Arch: ClamAV 1.5.5, main 63, daily 28221 (24/12/2026), bytecode 339; sigtool --info informou Verification OK para os três CVDs. O teste anterior não vinculava essa auditoria aos bytes efetivamente analisados.

## Implementação
- Novo candidato explícito execute_signature_candidate e entrypoint interno Guardian run_signature_candidate_scan. O caminho antigo de qualificação continua disponível como baseline; execute padrão continua desativado.
- Captura apenas main/daily/bytecode CVD e seus três arquivos de assinatura destacada versionados, sem symlinks, sem I/O em FIFO, com orçamento total de 256 MiB, assinatura destacada até 1 MiB, captura até 30 s e cancelamento cooperativo. Cada cópia é selada com memfd, hash individual e digest SHA-256 de manifesto ordenado (nome, tamanho, hash).
- Verificação sigtool --info de cada CVD em serviço isolado limitado, exigindo código zero, Verification OK, correspondência de versão e datas identificáveis. Política provisória daily <= 7 dias, tolerância futura <= 5 minutos; relógio do host precisa estar correto. Não exige main/bytecode recentes, mas rejeita datas futuras. CLD, ausência/ambiguidade de arquivos ou assinatura ausente bloqueiam a nova rota.
- Segundo serviço monta os mesmos seis descritores somente leitura, sem bind do diretório vivo. Certificados continuam provenientes de /etc/clamav/certs do host somente leitura. As duas unidades ficam sob a mesma admissão, com marcadores individuais e verificação de limpeza.
- Evidência inclui versões e digest do manifesto dos seis arquivos; não persiste seis hashes individuais. A identidade de assinatura é atribuída somente após verificação. Nenhum CLEAN, nenhum release.
- Cada serviço tem limite de 120 s independente. Não há ainda limite único de 120 s para o pipeline inteiro; captura pode somar até 30 s, mais margens de launcher/limpeza.

## Evidência de desenvolvimento
Python /usr/bin/python3: 6 testes de assinatura + 14 executor + 7 admissão = 27 PASS, com memfds reais e verificação de execução simulada. Não foi executado ClamAV real neste ambiente. Referência de formato sigtool: https://docs.clamav.net/manual/Development/libclamav.html

## Pendências
Homologar no PC o bind de /proc/PID/fd/FD entre controller e serviço (políticas de proc/namespace podem bloquear), comportamento real de sigtool 1.5.5 para assinatura destacada, carregamento das cópias e deteção/benigno/cancelamento. Certificados, binários do host, confiabilidade do relógio, atualização concorrente e cobertura de arquivos ainda exigem revisão; não alegar atestado completo. Não relaxar verificação se a hospedagem do memfd não funcionar. Não alterar configuração, não ativar nem integrar à master.
