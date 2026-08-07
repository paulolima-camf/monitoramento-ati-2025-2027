# Como rodar e subir o projeto (sem precisar do Claude Code)

Guia rápido pro dia a dia: subir o site local pra testar, e mandar as mudanças pro GitHub.
Comandos em **PowerShell** (o terminal padrão do Windows). Sempre execute a partir da pasta do
projeto:

```powershell
cd C:\Users\PauloLima\Documents\Projetos\monitoramento-ati-2025-2027
```

## 1. Ativar o ambiente virtual (venv)

O projeto usa um "ambiente virtual" Python (`venv/`) — isolado do resto do computador, com só
as bibliotecas que o projeto precisa.

```powershell
.\venv\Scripts\Activate.ps1
```

Se aparecer um erro tipo *"não é possível ser carregado porque a execução de scripts foi
desabilitada"*, rode isso uma vez (autoriza só a sessão atual do terminal, não muda nada
permanente) e tente ativar de novo:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Quando ativado, o começo da linha do terminal muda pra mostrar `(venv)`. A partir daí, o comando
`python` já é o do ambiente virtual certo.

**Alternativa que sempre funciona, sem ativar nada** (se a ativação der problema): em vez de
`python algumacoisa`, chame direto `.\venv\Scripts\python.exe algumacoisa` em todos os comandos
abaixo.

## 2. Rodar o site localmente

```powershell
python manage.py runserver
```

Deixa essa janela do terminal aberta rodando. Abra o navegador em:

```
http://127.0.0.1:8000/admin/
```

Login: usuário `Camf`, senha combinada (a que você já usa).

Pra **parar** o servidor: clique na janela do terminal e aperte `Ctrl+C`.

## 3. Se você mudou algum `models.py` (avançado — só quando adicionar/alterar tabela)

Toda vez que um `models.py` muda (novo campo, nova tabela), o banco de dados precisa ser
atualizado com dois comandos, nessa ordem:

```powershell
python manage.py makemigrations
python manage.py migrate
```

O primeiro gera um arquivo de "migration" (registra o que mudou); o segundo aplica de fato no
banco. Se não sabe se precisa disso, rode `python manage.py makemigrations` — se não tiver nada
pra fazer, ele avisa `No changes detected`.

## 4. Mandar as mudanças pro GitHub

Depois de mexer em algum arquivo (models, admin, o que for), sempre nessa ordem:

```powershell
git status
```

Isso mostra o que mudou. Confira se faz sentido (não deve aparecer nada tipo `.env` ou arquivo
`.sql` — se aparecer, **não** siga adiante, me chame).

```powershell
git add -A
git commit -m "descreva rapidamente o que você mudou"
git push
```

- `git add -A` — marca tudo que mudou pra ser enviado.
- `git commit` — salva um "ponto" no histórico, com uma mensagem curta explicando o que fez.
- `git push` — manda esse ponto pro GitHub (`https://github.com/paulolima-camf/monitoramento-ati-2025-2027`).

## Cuidados importantes

- **Nunca** force nada (`git push --force`, `git reset --hard` etc.) sem ter certeza absoluta do
  que está fazendo — pode apagar trabalho seu ou de outra pessoa sem volta.
- **Nunca** deixe o `git add`/`git commit` incluir `.env`, arquivos `.sql`/`.sql.gz`, ou qualquer
  coisa da pasta `documentos-equipe/` — o `.gitignore` já bloqueia isso automaticamente, mas
  sempre vale conferir o `git status` antes de commitar.
- Se o `git push` der erro dizendo que tem mudanças no GitHub que você não tem localmente, rode
  `git pull` primeiro (busca essas mudanças) antes de tentar `git push` de novo.
- Em caso de dúvida ou erro que você não entende, é melhor parar e perguntar (pra mim ou numa
  sessão do Claude Code) do que tentar comandos ao acaso — principalmente qualquer coisa
  envolvendo a palavra "force" ou "reset".
