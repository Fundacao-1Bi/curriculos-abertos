# Produção no Lightsail

O host usa Amazon Linux 2023 x86-64, o plano IPv4 `medium_3_0` (2 vCPUs, 4 GB de RAM e SSD de 80 GB) e um IPv4 estático. Docker Compose executa Next.js, PostgreSQL, worker e Caddy. O firewall público expõe HTTP e HTTPS. O Systems Manager administra a máquina e fornece credenciais temporárias à rotina de backup.

## Preparação de um host novo

Use [o template da máquina](lightsail-host.yaml) ou crie a instância com o mesmo bundle e um IPv4 estático. Use [o template da identidade](lightsail-identity.yaml) no mesmo `us-east-1` e crie uma ativação híbrida SSM de uso único para o papel retornado. Registre o agente pelo acesso SSH temporário com os dados dessa ativação, remova a abertura SSH quando o nó aparecer como `Online` e confirme a identidade AWS na sessão root. O arquivo `/root/.aws/config` define `region = us-east-1` no perfil padrão.

Execute [o bootstrap](lightsail-bootstrap.sh) como root para instalar Docker, Compose e buildx e reservar 2 GiB de swap. Use o [publicador](publish.py) com o identificador `mi-…` do host para instalar a revisão e sua edição. O comando lê o pacote privado no S3 com a identidade do nó.

## Restauração e troca de DNS

1. Prepare a versão na máquina nova com a revisão que gerou o backup. Para preservar sessões, transfira a configuração privada e o estado TLS do Caddy por um canal criptografado. Instale a configuração com permissão `0600`.
2. Execute `host-cutover-source.sh freeze` na EC2. O proxy aceita leituras e devolve 503 para escritas enquanto os jobs aguardam conclusão e o backup final é gravado no S3. O script imprime a localização do backup conferido.
3. Baixe os seis arquivos desse prefixo para uma pasta privada no Lightsail e execute `host-restore.sh BACKUP_DIR IP_PRIVADO_DO_DESTINO` como root. A restauração confere hashes, restaura em um banco separado e verifica a edição. Em caso de erro, mantenha o DNS na EC2 e execute `host-cutover-source.sh thaw` lá.
4. Teste HTTPS, busca, API, MCP e exportações diretamente no novo IPv4 com o host de produção preservado. Desative `curriculos-dns.timer` na EC2 antes de trocar o DNS. Alterar `PublicTargetIPv4` no [stack original](stack.yaml) muda o registro A existente. Confira o change set antes de aplicar.
5. Repita o [verificador](smoke.py) pelo DNS público e execute `systemctl start curriculos-backup.service` no Lightsail. Após propagar, pare a EC2 para suspender a cobrança de computação e conserve o volume de rollback. O serviço e os dados gravados depois da troca residem no Lightsail. Para voltar à EC2, transfira esses dados antes de reabrir suas escritas.

## Alarmes

Instale `lightsail-metrics.sh` em `/usr/local/sbin/curriculos-lightsail-metrics` e as duas unidades `curriculos-metrics` em `/etc/systemd/system/`. Em `/etc/curriculos-metrics.env`, defina `INSTANCE_NAME`, `AWS_DEFAULT_REGION` e, quando necessário, `AWS_SHARED_CREDENTIALS_FILE`. Ative `curriculos-metrics.timer`, execute o serviço uma vez e confira as cinco séries no namespace `CurriculosAbertos/Production`.

Implante [o template dos alarmes](lightsail-alerts.yaml) com o nome real da instância e o ARN do SNS de produção. O SNS envia alertas pelo e-mail inscrito e pela integração de Slack existente. O alarme de prontidão cobre falha do app, do banco, do worker ou da coleta. O alarme de reserva avisa quando a capacidade de burst do Lightsail chega a 10%. A CPU avisa em 80%, a RAM em 80% e o disco em 85% após as janelas configuradas no template.

## Sugestões de correção no Slack

A ativação enfileira cada nova sugestão na mesma transação que a salva no
PostgreSQL. O timer consulta as pendências elegíveis 30 segundos após cada
execução. A mensagem
inclui categoria, protocolo e link do painel. A descrição e os links
informados no formulário ficam no portal. Sugestões anteriores à ativação
continuam disponíveis no painel.

Implante `lightsail-contribution-slack.yaml` com o papel híbrido do Lightsail
e o ARN da função de Slack de produção. No host ativo, aplique
`contribution-slack.sql` com `psql -v ON_ERROR_STOP=1` no banco do Compose
`curriculos-production`. O SQL usa o mesmo lock das migrações da aplicação.
Instale
`contribution-slack.py` em `/usr/local/sbin/curriculos-contribution-slack`
e as duas unidades `curriculos-contribution-slack` em `/etc/systemd/system/`.
Defina `AWS_DEFAULT_REGION`, `CONTRIBUTION_SLACK_RELAY` (ARN da função) e
`CONTRIBUTION_SLACK_ADMIN_URL` (URL HTTPS de `/admin`) em
`/etc/curriculos-contribution-slack.env`. Execute `systemctl daemon-reload`
e `systemctl enable --now curriculos-contribution-slack.timer`.

Use `journalctl -u curriculos-contribution-slack.service` para conferir os
protocolos confirmados e diagnosticar tentativas. O banco conserva pendências
até o relay confirmar a aceitação pelo Slack. Se um envio falhar, os demais
continuam e o protocolo é reagendado com um intervalo que dobra a partir de
30 segundos, limitado a 30 minutos. Em uma atualização, reaplique
`contribution-slack.sql` antes de substituir o script de envio. Uma
interrupção entre a confirmação e a gravação local pode repetir o aviso com o
mesmo protocolo.
Durante uma migração de host, pare o timer na origem antes do backup final e
ative-o no destino após restaurar o banco e assumir as escritas.
