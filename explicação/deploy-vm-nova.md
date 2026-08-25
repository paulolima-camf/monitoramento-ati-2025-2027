# Deploy na VM nova (Google Cloud) — procedimento

> **Estado**: escrito em 25/08/2026, **ainda não executado**. Nada do ciclo 2025-2027 está no ar.
>
> ⚠️ **Não execute nenhum passo daqui sem o Paulo confirmar na conversa.** Este documento existe
> para que no dia do "pode ir" não haja improviso — não é autorização para ir.

Decidido em 21/08: **VM nova no Google Cloud**, não Render e não a VM atual. As razões estão no
[`CLAUDE.md` da raiz](../../CLAUDE.md) — em resumo: o Render não tem MySQL gerenciado e o contrato
com as ATIs é MySQL; o dado tem CPF e salário de pessoa atingida e o GCP tem região em São Paulo;
e a VM atual roda o sistema antigo como root e não será atualizada, então dividir a máquina
juntaria o novo ao que já se decidiu não mexer.

---

## Antes de começar

| | |
|---|---|
| **Custo aprovado?** | E-mail enviado à gestão em 25/08. **Não crie a VM antes da resposta.** |
| **Domínio** | Decisão à parte, com três caminhos e uma recomendação — ver a seção **"O domínio"** logo abaixo. O DNS da `camf.org.br` fica na **A2 Hosting**, não no Google |
| **Acesso ao repositório** | O repo é **privado**. A VM precisa de uma *deploy key* (chave SSH só-leitura cadastrada no repositório) — não use a sua chave pessoal na máquina |
| **A carga inicial** | Gerada no seu Windows por `gerar_dump_producao` (passo 6). Ela tem hash de senha e dado pessoal: sobe por `scp`, carrega, e é apagada da VM |
| **Chave da VM antiga** | `credencial_db/chave_gcp.pem` é a chave **root da VM antiga**. Não reaproveite: a VM nova nasce com chave própria e sem login de root |

**O que este procedimento assume**: Ubuntu 24.04 LTS, MySQL 8 na própria VM (não Cloud SQL — o
volume é pequeno e o Cloud SQL dobraria o custo), gunicorn atrás do nginx, TLS pelo certbot.

Ao longo do texto, `SUBSTITUA` marca o que muda de instalação para instalação.

---

## O domínio

**Onde ele mora**: o DNS da `camf.org.br` está na **A2 Hosting** — os servidores autoritativos são
`ns1..ns4.a2hosting.com`. Não é no Google Cloud DNS. Então toda mudança de nome é feita no painel
da A2 (cPanel → **Zone Editor**), e não por `gcloud`.

**Como está hoje**: `monitoramentoati.camf.org.br` → `34.23.115.242`, que é a VM antiga.
TTL de 3 horas — importa para a janela de troca.

### As três opções

| | Como funciona | Veredito |
|---|---|---|
| **A · Subdomínio novo** `monitoramento2025.camf.org.br` | Um registro A novo apontando para o IP da VM nova. O antigo continua no ar, intocado | Funciona. Mais um nome para as ATIs decorarem |
| **B · Caminho** `monitoramentoati.camf.org.br/2026` | **DNS não faz isso.** Nome resolve para IP, e IP não tem caminho. Só um servidor web na frente pode dividir por `/2026` | ❌ **Não fazer** — ver abaixo |
| **C · Reaproveitar o nome** — apontar `monitoramentoati.camf.org.br` para a VM nova e deixar a antiga sem domínio | Editar o registro A que já existe. A VM antiga passa a ser acessada só por IP, via túnel SSH no DBeaver | ✅ **Recomendado** |

### Por que a B não

Para `/2026` cair na VM nova, alguém teria que receber a requisição em
`monitoramentoati.camf.org.br` e repassar. Esse alguém seria o **nginx da VM antiga** — a máquina
que a gente decidiu **não atualizar nunca mais**. Consequências:

- O sistema novo passa a **depender da máquina que não recebe patch**. Ela cair, ou ser invadida,
  derruba (ou compromete) o novo junto. É exatamente o acoplamento que a decisão de 21/08 evitou
  ao recusar dividir a mesma VM.
- O certificado TLS ficaria na VM antiga, e o tráfego faria **São Paulo → Virgínia → São Paulo**
  (a VM antiga está em `us-east1`), a cada requisição.
- O Django precisaria de `FORCE_SCRIPT_NAME='/2026'`, com `STATIC_URL` e `MEDIA_URL` prefixados —
  e todo caminho absoluto em template teria que ser revisado. Trabalho real, para piorar a
  arquitetura.

Dá para fazer sem a VM antiga, colocando um balanceador do GCP na frente dos dois com regra por
caminho. Aí não há acoplamento — mas é um componente pago a mais, para resolver um problema que a
opção C resolve com uma linha no painel.

### Por que a C

O nome que as ATIs, a Josi e o Carlos já conhecem continua valendo, e não há nada novo para
comunicar. E tem um ganho de segurança que vale por si:

> Fechando 80 e 443 na VM antiga, **um Django sem manutenção deixa de estar exposto à internet**.
> Hoje ele está — com `Allow HTTP traffic` e `Allow HTTPS traffic` ligados, numa máquina cujo
> sistema não será mais atualizado.

O acesso ao banco antigo continua igual ao de hoje: **túnel SSH pelo DBeaver**, que usa a porta 22
e não depende de domínio nenhum.

**Antes de decidir pela C, confirme que ninguém usa o Django antigo.** Não vale confiar na
memória — o log diz:

```bash
# na VM antiga, requisições reais dos últimos 30 dias (fora robô e monitor)
sudo zgrep -h "" /var/log/nginx/access.log* \
  | grep -vE "bot|crawl|spider|health|uptime" \
  | awk '{print $4}' | cut -d: -f1 | tr -d '[' | sort | uniq -c | tail -30
```

Se aparecer movimento humano, pare e descubra de quem é antes de trocar.

### Passo a passo da troca (opção C)

Como o TTL é de 3 horas, uma troca feita sem preparo deixa o nome oscilando entre as duas máquinas
por até 3 horas. Faça em duas etapas:

**Um dia antes** — cPanel da A2 Hosting → **Zone Editor** → domínio `camf.org.br` → **Manage**:
localize o registro **A** de `monitoramentoati`, clique em **Edit** e **só baixe o TTL para
`300`**. Não mexa no IP ainda. Espere as 3 horas do TTL antigo passarem.

**No dia** — com a VM nova pronta até o passo 8 (o site respondendo por IP, ainda sem
certificado):

1. Zone Editor → **Edit** no registro A de `monitoramentoati` → troque o IP para o da VM nova.
2. Espere ~5 minutos e confira: `nslookup monitoramentoati.camf.org.br` tem que devolver o IP
   novo. (No Windows, `ipconfig /flushdns` limpa o cache local.)
3. **Só então** rode o certbot na VM nova (passo 9) — ele valida o domínio acessando `http://` no
   IP que o DNS aponta. Antes disso ele falha, e falhar demais bate no limite de emissão do Let's
   Encrypt.
4. Na VM antiga: desligue a renovação, que agora falharia para sempre, e feche as portas web:
   ```bash
   sudo systemctl disable --now certbot.timer     # na VM antiga
   ```
   E no console do GCP, na VM antiga: **desmarque** `Allow HTTP traffic` e
   `Allow HTTPS traffic`.
5. Volte o TTL para `3600` no cPanel.

**Se der errado**: é reversível em 5 minutos — Zone Editor, aponte o A de volta para
`34.23.115.242`, e religue os dois firewalls da VM antiga. Foi justamente para isso que o TTL
ficou em 300.

> Se preferir a opção A (subdomínio novo), o caminho é o mesmo, só que em vez de **Edit** você usa
> **+ A Record**: *Name* `monitoramento2025`, *TTL* `3600`, *Record Type* `A`, *Address* o IP da
> VM nova. Nada precisa ser desligado na VM antiga — e nada de segurança melhora nela também.

Onde quer que a escolha caia, o nome escolhido tem que aparecer em **três lugares**:
`ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` no `.env` (passo 4), e `server_name` no nginx (passo 9).

---

## 1 · Criar a VM

```bash
# do seu Windows, com gcloud CLI autenticado na conta da CAMF
gcloud compute instances create monitoramento-ati-2025 \
  --project=SUBSTITUA-PROJETO \
  --zone=southamerica-east1-a \
  --machine-type=e2-small \
  --image-family=ubuntu-2404-lts-amd64 \
  --image-project=ubuntu-os-cloud \
  --boot-disk-size=20GB \
  --boot-disk-type=pd-balanced \
  --tags=http-server,https-server \
  --metadata=enable-oslogin=TRUE
```

**Por que `e2-small` (2 vCPU compartilhada, 2 GB)**: as 4 ATIs são um punhado de pessoas e o banco
inteiro cabe em poucas dezenas de MB. O aperto é o MySQL 8, que gosta de memória — por isso o swap
no passo 2. Se o `mysqld` começar a ser morto por falta de memória (veja `dmesg | grep -i oom`),
suba para `e2-medium`; é troca de tipo de máquina com a VM desligada, não reinstalação.

**`enable-oslogin`** faz o acesso SSH usar a identidade Google de cada pessoa, em vez de uma chave
solta no disco. É o que evita repetir o problema da `chave_gcp.pem`.

**Por que 20 GB e não mais**: o Ubuntu ocupa ~3 GB, o venv ~400 MB, e o banco inteiro é ridículo
de pequeno — a carga inicial completa tem 1,2 MB, e com índices o MySQL não passa de algumas
dezenas de MB. Os backups locais são 14 arquivos de ~2 MB. É a mesma medida da VM antiga, que roda
desde março/2025 sem apertar.

A única coisa que cresce de verdade é **`arquivos/`** (o `MEDIA_ROOT`): comprovante, extrato
bancário e **foto de lista de presença**, que sai de celular com 2–5 MB cada. Se a CAMF passar a
registrar muito evento com foto, é aí que o disco enche.

Disco no GCP **cresce sem desligar a máquina, e nunca encolhe** — então começar pequeno é a opção
sem arrependimento. Se um dia o `df -h` passar de 70%:

```bash
gcloud compute disks resize monitoramento-ati-2025 --size=40GB --zone=southamerica-east1-a
# na VM, sem reiniciar:
sudo growpart /dev/sda 1 && sudo resize2fs /dev/sda1
```

Ficar de olho no `df -h` é um item da rotina mensal (passo 12).

IP estático (senão ele muda a cada reinício e o DNS aponta para o vazio):

```bash
gcloud compute addresses create monitoramento-ati-2025-ip --region=southamerica-east1
# anote o IP e associe à instância; depois crie o registro A no DNS da camf.org.br
```

Firewall — só 80 e 443 abertos ao mundo. **O MySQL não fica exposto**: ele escuta só em
`127.0.0.1` (passo 4), então não existe regra de firewall para 3306. Se um dia precisar acessar o
banco pelo DBeaver, use **túnel SSH**, como já se faz com a VM antiga.

---

## 2 · Preparar o sistema

```bash
sudo apt update && sudo apt upgrade -y

# swap: o MySQL 8 em 2 GB de RAM aperta, e sem swap o kernel mata o mysqld
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# atualização de segurança automática — este é o ponto fraco da escolha pela VM
sudo apt install -y unattended-upgrades
sudo dpkg-reconfigure --priority=low unattended-upgrades

sudo apt install -y python3-venv python3-dev build-essential pkg-config \
                    default-libmysqlclient-dev nginx git
```

`default-libmysqlclient-dev`, `python3-dev`, `build-essential` e `pkg-config` são para o
`mysqlclient` compilar. Sem eles o `pip install -r requirements.txt` quebra no meio, com um erro
que não diz o que falta.

Usuário de serviço, sem shell de login e sem sudo — o sistema não roda como root:

```bash
sudo adduser --system --group --home /opt/monitoramento --shell /usr/sbin/nologin monitoramento
```

---

## 3 · MySQL 8

```bash
sudo apt install -y mysql-server
sudo mysql_secure_installation      # senha de root, remove usuário anônimo e banco de teste
```

Garanta que ele **não escuta na rede**:

```bash
grep -n bind-address /etc/mysql/mysql.conf.d/mysqld.cnf   # tem que ser 127.0.0.1
```

Banco e usuário da aplicação. **Senha nova, gerada agora** — nunca a do ambiente local, e nunca
a do sistema antigo, que segue válida na VM antiga de propósito:

```bash
sudo mysql
```
```sql
CREATE DATABASE monitoramento_ati_2025_2027
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE USER 'monitoramento_ati'@'localhost' IDENTIFIED BY 'SUBSTITUA-SENHA-FORTE';
GRANT ALL PRIVILEGES ON monitoramento_ati_2025_2027.* TO 'monitoramento_ati'@'localhost';
FLUSH PRIVILEGES;
```

> O `GRANT` é **só nesse banco**, de propósito. O usuário da aplicação não cria nem apaga banco —
> foi justamente essa restrição que impediu o ensaio automático no Windows, e ela está certa.

---

## 4 · Código

```bash
sudo -u monitoramento git clone git@github.com:paulolima-camf/monitoramento-ati-2025-2027.git \
     /opt/monitoramento/app
cd /opt/monitoramento/app
sudo -u monitoramento python3 -m venv venv
sudo -u monitoramento ./venv/bin/pip install --upgrade pip
sudo -u monitoramento ./venv/bin/pip install -r requirements.txt
```

O `.env` — **nenhum segredo tem padrão no código**, então sem este arquivo o Django levanta
`ImproperlyConfigured` explicando o que falta, em vez de subir com chave embutida:

```bash
sudo -u monitoramento cp .env.example .env
sudo -u monitoramento nano .env
sudo chmod 600 .env
```

```ini
SECRET_KEY=            # gere: python3 -c "import secrets; print(secrets.token_urlsafe(50))"
DEBUG=False
ALLOWED_HOSTS=monitoramentoati.camf.org.br
CSRF_TRUSTED_ORIGINS=https://monitoramentoati.camf.org.br
USAR_HTTPS=False       # vira True só no passo 9, depois que o certificado existir
DB_NAME=monitoramento_ati_2025_2027
DB_USER=monitoramento_ati
DB_PASSWORD=           # a do passo 3
DB_HOST=localhost
DB_PORT=3306           # 3306 aqui; 3307 é só a porta do ambiente local do Paulo
SENHA_PADRAO_EQUIPE=   # deixe vazio: `importar_camf_do_antigo` NÃO roda na VM (ver passo 6)
```

> **Deixe `USAR_HTTPS=False` até o certificado existir.** Com ele ligado antes do passo 9, o
> Django redireciona tudo para `https://`, que ainda não responde — e você fica sem conseguir
> testar nada.

---

## 5 · Estrutura do banco

```bash
sudo -u monitoramento ./venv/bin/python manage.py migrate
sudo -u monitoramento ./venv/bin/python manage.py collectstatic --noinput
```

O `migrate` cria as 77 tabelas a partir das 4 migrations consolidadas (uma `0001_initial` por
app). Confira antes de seguir:

```bash
sudo mysql -e "SELECT COUNT(*) FROM information_schema.tables
               WHERE table_schema='monitoramento_ati_2025_2027';"
```

---

## 6 · Carga inicial — só o que é da CAMF

**No seu Windows**, com o banco local em pé:

```powershell
python manage.py gerar_dump_producao --saida "C:\Users\PauloLima\Documents\dumps\PRODUCAO"
```

O comando gera `carga_inicial_producao_<data>.sql` e recusa gerar se houver dado em qualquer
tabela de `ati_orc` ou `ati_acomp` — o planejado e o executado são das ATIs, e elas mandam. Hoje
saem **28 tabelas, 7.652 linhas**: catálogos (o CBO com 2.694), o cadastro base (5 instituições,
8 planos, as regiões), o domínio da CAMF (24 funcionários, 9 objetivos, 4.688 relatos) e
`auth_user` com as 28 contas.

**Os ids vão iguais aos do banco local, de propósito.** A equipe usa URL do admin com o id dentro
(`?funcionario_camf__id__exact=33`); link antigo apontando para a pessoa errada é o tipo de erro
que ninguém percebe.

**As senhas também.** O hash é copiado como está — os dois sistemas são Django e usam
`pbkdf2_sha256`, então a equipe entra com a senha que já usa. Por isso o
`importar_camf_do_antigo` **não roda na VM**: ele lê do banco antigo, que não é alcançável de lá.
Ele já rodou aqui, e o resultado é o que sobe.

```bash
# do Windows
scp carga_inicial_producao_20260825.sql USUARIO@IP:/tmp/

# na VM
sudo mysql monitoramento_ati_2025_2027 < /tmp/carga_inicial_producao_20260825.sql
shred -u /tmp/carga_inicial_producao_20260825.sql
```

> O `shred` não é exagero: o arquivo tem 4.688 relatos, CPF e hash de senha. Ele não pode ficar em
> `/tmp` esperando alguém achar.

O arquivo é **seguro de rodar duas vezes**: todo `INSERT` é `IGNORE` e não há `DROP` nenhum. A
contrapartida é que rodar de novo também **não atualiza** linha que já exista.

---

## 7 · Grupos, permissões e o superusuário

`auth_group`, `auth_permission` e `django_content_type` **não vêm na carga**, de propósito: elas
são criadas pelo `migrate` com a numeração daquele banco, e mandar as de cá por cima é a receita
para uma pessoa terminar com a permissão de outra.

```bash
cd /opt/monitoramento/app
sudo -u monitoramento ./venv/bin/python manage.py seed_grupos_permissoes
```

Isso cria os grupos **CAMF** (tudo) e **ATI** (add/change/view, sem delete, só nas tabelas que uma
ATI preenche). Agora religue as pessoas **pelo nome do grupo**, não por id:

```bash
sudo -u monitoramento ./venv/bin/python manage.py shell -c "
from django.contrib.auth.models import Group
from ati_camf.models import usuario_instituicao
g = Group.objects.get(name='ATI')
for v in usuario_instituicao.objects.select_related('usuario'):
    g.user_set.add(v.usuario)
print('no grupo ATI:', g.user_set.count())
"
```

Seu superusuário — a conta `paulo` **não existe no sistema antigo**, então não vem na carga:

```bash
sudo -u monitoramento ./venv/bin/python manage.py createsuperuser --username paulo
```

---

## 8 · gunicorn como serviço

Socket em `/run/`, não em TCP: o nginx é o único que fala com ele, e assim não há porta de
aplicação escutando em lugar nenhum.

`/etc/systemd/system/monitoramento.socket`:
```ini
[Unit]
Description=Socket do gunicorn do Monitoramento ATI 2025-2027

[Socket]
ListenStream=/run/monitoramento.sock
SocketUser=www-data

[Install]
WantedBy=sockets.target
```

`/etc/systemd/system/monitoramento.service`:
```ini
[Unit]
Description=Monitoramento ATI 2025-2027 (gunicorn)
Requires=monitoramento.socket
After=network.target mysql.service

[Service]
User=monitoramento
Group=monitoramento
WorkingDirectory=/opt/monitoramento/app
ExecStart=/opt/monitoramento/app/venv/bin/gunicorn \
          --workers 3 \
          --timeout 120 \
          --bind unix:/run/monitoramento.sock \
          ati.wsgi:application
ExecReload=/bin/kill -s HUP $MAINPID
Restart=on-failure
RestartSec=5

# o processo só escreve onde precisa
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/opt/monitoramento/app/arquivos /opt/monitoramento/app/static

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now monitoramento.socket monitoramento.service
sudo systemctl status monitoramento.service
```

> **`--timeout 120`** e não o padrão de 30: o upload de planilha grande e a geração de PDF/DOCX
> passam de 30 segundos com folga, e o gunicorn mata o worker no meio sem explicar por quê.

---

## 9 · nginx e certificado

`/etc/nginx/sites-available/monitoramento`:
```nginx
server {
    listen 80;
    server_name monitoramentoati.camf.org.br;   # SUBSTITUA

    client_max_body_size 25M;   # upload de .xlsx e de script SQL

    location /static/ { alias /opt/monitoramento/app/static/; }
    location /arquivos/ { alias /opt/monitoramento/app/arquivos/; }

    location / {
        include proxy_params;
        proxy_pass http://unix:/run/monitoramento.sock;
        # o Django confia neste cabeçalho (SECURE_PROXY_SSL_HEADER) — o nginx o DEFINE aqui,
        # sobrescrevendo o que o cliente mandar. É o que torna seguro confiar nele.
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/monitoramento /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d monitoramentoati.camf.org.br
```

O certbot instala o timer de renovação sozinho. Confirme: `systemctl list-timers | grep certbot`.

**Só agora** ligue o HTTPS no Django:

```bash
sudo -u monitoramento sed -i 's/^USAR_HTTPS=False/USAR_HTTPS=True/' /opt/monitoramento/app/.env
sudo systemctl restart monitoramento
```

`client_max_body_size 25M` importa: o padrão do nginx é 1 MB, e um `.xlsx` de orçamento passa
disso. O erro que aparece é um 413 do nginx, que não parece com um erro do sistema — a pessoa
acha que o arquivo está errado.

---

## 10 · Backup

Backup no mesmo disco morre junto com o disco. São **duas** coisas, e as duas importam:

**(a) `mysqldump` diário, com cópia fora da máquina.** Crie o bucket antes:

```bash
gcloud storage buckets create gs://camf-backup-monitoramento-2025 \
  --location=southamerica-east1 --uniform-bucket-level-access
```

`/usr/local/sbin/backup-monitoramento.sh`:
```bash
#!/usr/bin/env bash
set -euo pipefail
DESTINO=/var/backups/monitoramento
BUCKET=gs://camf-backup-monitoramento-2025
ARQ="$DESTINO/monitoramento_$(date +%Y%m%d_%H%M).sql.gz"

mkdir -p "$DESTINO"
mysqldump --defaults-file=/root/.my.cnf --single-transaction --quick \
          monitoramento_ati_2025_2027 | gzip > "$ARQ"

gcloud storage cp "$ARQ" "$BUCKET/"          # cópia fora da máquina
find "$DESTINO" -name '*.sql.gz' -mtime +14 -delete   # 14 dias no disco local
```

A senha vai em `/root/.my.cnf` (modo `600`), **não na linha de comando** — argumento de processo é
visível para qualquer usuário da máquina por `ps`:

```ini
[client]
user=monitoramento_ati
password=SUBSTITUA-SENHA-FORTE
```

```bash
sudo chmod 700 /usr/local/sbin/backup-monitoramento.sh
sudo chmod 600 /root/.my.cnf
echo '15 3 * * * root /usr/local/sbin/backup-monitoramento.sh' | \
  sudo tee /etc/cron.d/backup-monitoramento
```

**(b) Snapshot do disco pelo GCP**, que pega a máquina inteira e não só o banco:

```bash
gcloud compute resource-policies create snapshot-schedule diario-monitoramento \
  --region=southamerica-east1 --max-retention-days=30 \
  --daily-schedule --start-time=06:00 --storage-location=southamerica-east1
gcloud compute disks add-resource-policies monitoramento-ati-2025 \
  --resource-policies=diario-monitoramento --zone=southamerica-east1-a
```

> ⚠️ **Backup que nunca foi restaurado não é backup.** Antes de considerar o deploy pronto,
> restaure um `.sql.gz` num banco descartável na própria VM e confira as contagens. Está no
> checklist do passo 11.

---

## 11 · Checklist de aceite

Nada disso é opcional — é o que separa "subiu" de "está funcionando".

| # | Verificação | Como |
|---|---|---|
| 1 | Sem alerta de segurança | `manage.py check --deploy` — **só pode sobrar o `security.W019`**, ver a nota abaixo |
| 2 | 77 tabelas | `SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='monitoramento_ati_2025_2027'` |
| 3 | Carga conferida | `auth_user` 28 · `ati_camf_funcionario_camf` 24 · `camf_objetivo_camf_relatorio` 4688 · `ati_camf_cbo` 2694 · `ati_camf_plano` 8 |
| 4 | **Nada de ATI** | `ati_orc_meta`, `ati_orc_atividade`, `ati_acomp_lancamento` — todas em **0** |
| 5 | Senha antiga funciona | alguém da equipe entra no admin com a senha que já usava |
| 6 | Portal da ATI | `rodrigo.nacab` entra, **vê a NACAB e só ela** |
| 7 | Exemplo redondo | baixar o `.xlsx` de `meta` pelo portal e reenviar sem editar — tem que gravar, com id em **2000001** |
| 8 | HTTPS de verdade | `http://` redireciona para `https://`; o cadeado aparece; `curl -sI https://... \| grep -i strict-transport` responde |
| 9 | Estático | o portal aparece **com estilo** — se vier sem CSS, faltou `collectstatic` ou o `alias` do nginx está errado |
| 10 | Reinício | `sudo reboot`; depois do boot o site responde sozinho, sem ninguém subir nada à mão |
| 11 | **Restauração testada** | pegar o `.sql.gz` da noite, restaurar num banco descartável na VM, conferir as contagens do item 3 |
| 12 | Log limpo | `journalctl -u monitoramento -n 100` sem traceback |

> **Sobre o `security.W019`**: o `X_FRAME_OPTIONS` está em `SAMEORIGIN`, não em `DENY` — veio do
> sistema antigo ([`ati/settings.py:102`](../ati/settings.py#L102)). Trocar para `DENY` é mais seguro,
> mas pode quebrar algum widget do admin que usa iframe. **Teste o admin inteiro depois de
> trocar**; se nada quebrar, deixe `DENY`. Não troque no dia do deploy.

---

## 12 · Depois que estiver no ar

**Atualizar o sistema** (código novo):
```bash
cd /opt/monitoramento/app
sudo -u monitoramento git pull
sudo -u monitoramento ./venv/bin/pip install -r requirements.txt
sudo -u monitoramento ./venv/bin/python manage.py migrate
sudo -u monitoramento ./venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart monitoramento
```

> **Sempre rode o backup à mão antes de um `migrate`** que mexa em tabela com dado:
> `sudo /usr/local/sbin/backup-monitoramento.sh`. Migration não tem desfazer confiável.

**Manutenção do sistema operacional** — este é o **maior risco da escolha pela VM**, e a razão de
o Render ter sido considerado. VM sem quem faça patch vira problema de segurança em silêncio.
O `unattended-upgrades` cuida do grosso, mas:

| Quando | O quê |
|---|---|
| Mensal | `sudo apt update && sudo apt upgrade`, e reiniciar se `/var/run/reboot-required` existir |
| Mensal | conferir que o backup do dia anterior chegou no bucket |
| Trimestral | restaurar um backup de verdade (item 11 do checklist) |
| Anual | conferir a versão do Ubuntu — 24.04 LTS tem suporte até 2029 |

**Combine agora quem faz isso.** Se ficar "para quando der", não é feito.

---

## O que NÃO fazer

- **Não rode `seed_demo`, `seed_igual_ao_dump`, `limpar_seed_demo` ou `popular_nacab_orc_v2` na
  VM.** São comandos de desenvolvimento e apagam dado. Eles têm uma trava por `DEBUG`
  ([`_guarda_producao.py`](../ati_camf/management/commands/_guarda_producao.py)), mas trava é rede
  de segurança, não permissão.
- **Não rode `importar_camf_do_antigo` na VM.** Ele lê do banco antigo, que não é alcançável de
  lá — e o resultado dele já vem pronto na carga do passo 6.
- **Não exponha o MySQL.** Para o DBeaver, túnel SSH.
- **Não reaproveite a senha do banco local nem a do sistema antigo.** A do sistema antigo
  continua válida na VM antiga de propósito, e é exatamente por isso que não pode ser a nova.
- **Não copie a `chave_gcp.pem`** para a máquina nova. Ela é a chave root da VM antiga.
- **Não mexa na VM antiga.** Ela roda o sistema do ciclo anterior e não será atualizada.

---

## O que ficou por fazer antes de o sistema ser útil

Não bloqueia o deploy, mas bloqueia o uso:

1. **Cadastrar as contas bancárias** — não existe nenhuma `conta_bancaria`, e sem ela nenhuma ATI
   envia lançamento. É cadastro da CAMF, pelo admin.
2. **Criar as contas de portal de Guaicuy, IBGP e ADAI** — hoje só a NACAB tem
   (`rodrigo.nacab`, `sarah.nacab`). Sem vínculo em `usuario_instituicao`, a ATI não entra.
3. **Testar o colar-do-Excel no navegador** — é o único ponto do portal sem teste automatizado,
   e por decisão do Paulo fica para depois do deploy.
