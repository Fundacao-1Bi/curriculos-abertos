# Host de produção

A produção migrou para o plano Lightsail de 4 GB. Consulte [o guia do Lightsail](LIGHTSAIL.md) para provisionamento, alertas, restauração e troca de DNS.

O servidor usa Amazon Linux 2023, Docker Engine com Compose v2, Python 3, AWS CLI, OpenSSL e systemd. A administração passa pelo AWS Systems Manager. A entrada pública usa as portas 80 e 443 do Caddy. PostgreSQL e Next.js escutam no loopback do host. O banco, o worker e a aplicação compartilham a rede privada do Compose.

## Implantação

Recupere o arquivo do commit e o pacote da edição do bucket privado e valide seus SHA-256 antes de extraí-los. Use diretórios novos por revisão. O pacote da edição contém `data/bundles/latest.json`, o manifesto indicado pelo ponteiro e as partes referenciadas. O arquivo de código inclui o `Dockerfile`, a configuração e os scripts deste diretório.

```sh
sudo bash "$code/infra/production/host-deploy.sh" \
  "$code" "$catalog" "$git_sha" \
  curriculos-abertos.fundacao1bi.com.br "$bucket"
```

A aplicação e o worker devem responder à verificação local de prontidão com a edição solicitada. A partir de outra máquina, consulte `https://curriculos-abertos.fundacao1bi.com.br/api/ready` e exercite a busca, a ficha de aprendizagem e o MCP. Os recibos do host ficam em `/opt/curriculos/shared/jobs`. O processo conserva os diretórios de versões e as imagens existentes.

Para retornar a uma versão previamente entregue, use o mesmo comando com o arquivo de código, a edição e o commit correspondentes. Confira a compatibilidade das migrações aplicadas antes de voltar o executável. Se uma migração impedir o retorno, recupere o estado anterior em um ambiente separado usando o snapshot do volume.

## Backup

O timer `curriculos-backup.timer` dispara todos os dias às 05h15 UTC com até dez minutos de variação. Uma execução copia o dump PostgreSQL, os arquivos da edição e o armazenamento do worker para um prefixo privado próprio em `s3://BUCKET/backups/production/`. O arquivo `SHA256SUMS` identifica uma execução que releu todos os objetos. Configure a expiração desse prefixo na política de ciclo de vida do bucket. O procedimento de restauração exige recuperar também a imagem ou o código da revisão indicada em `release.env`. Os snapshots do volume devem incluir `/opt/curriculos/shared`, os volumes Docker e a configuração privada.

```sh
sudo systemctl start curriculos-backup.service
sudo systemctl status curriculos-backup.timer
sudo journalctl -u curriculos-backup.service -n 40 --no-pager
```

Ao preparar uma restauração em outro servidor, baixe os objetos e execute `sha256sum -c SHA256SUMS` no diretório de destino. `database.dump` usa o formato custom do PostgreSQL. Recupere o conteúdo de `storage.tgz` no volume de armazenamento do worker e o de `data.tgz` na raiz da edição em um ambiente isolado. O resultado deve servir o ID registrado em `ready.json`.
