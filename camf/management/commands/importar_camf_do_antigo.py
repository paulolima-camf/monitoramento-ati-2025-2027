# -*- coding: utf-8 -*-
"""Traz do sistema ANTIGO os usuários da equipe e as três tabelas que a CAMF preenche sobre si.

    auth_user                      a equipe da CAMF, COM A SENHA QUE ELES JÁ USAM
    ati_camf_funcionario_camf      quem é quem na CAMF
    camf_objetivo_camf             o catálogo de objetivos
    camf_objetivo_camf_relatorio   os relatos, um por objetivo/pessoa/data

São dados da própria CAMF, não de ATI — por isso não vêm no dump de nenhuma ATI e precisam ser
migrados à parte. O schema dessas três é IDÊNTICO ao do sistema antigo (só o `on_delete` mudou),
então a cópia é direta.

TUDO COM OS IDs ORIGINAIS, inclusive `auth_user`. A equipe usa URLs do admin com o id dentro
(`?funcionario_camf__id__exact=33`), e manter os números iguais nos dois sistemas evita que
qualquer link, planilha ou anotação antiga aponte para a pessoa errada.

AS SENHAS SÃO PRESERVADAS
-------------------------
O hash é copiado como está. Os dois sistemas são Django e usam `pbkdf2_sha256`, então **a equipe
entra no sistema novo com a mesma senha do antigo** — ninguém precisa redefinir nada, e não existe
senha compartilhada circulando.

O USUÁRIO DO PORTAL
-------------------
Login de ATI é qualquer usuário com vínculo em `usuario_instituicao` — as contas por pessoa
(`rodrigo.nacab`, `sarah.nacab`, ...) que a CAMF cria pelo admin. **Não existem no sistema antigo**,
porque o antigo não tem portal. Se o id de um deles colidir com o de alguém da equipe, ele é
remanejado para um id livre, mantendo senha, grupo e vínculo — nada de ATI usa id de usuário em
URL, então remanejar é inofensivo.

Contas criadas em desenvolvimento que não existem no sistema antigo e não são login de ATI
(`Camf`, `equipe.camf`) são REMOVIDAS: foram andaime, e os usuários reais as substituem.

Uso:
    python manage.py importar_camf_do_antigo --dry-run
    python manage.py importar_camf_do_antigo
    python manage.py importar_camf_do_antigo --superusuario paulo
"""

import os

import MySQLdb
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from ati_camf.models import funcionario_camf, usuario_instituicao
from camf.models import objetivo_camf, objetivo_camf_relatorio

BANCO_ANTIGO_PADRAO = "monitoramento_ati"


class Command(BaseCommand):
    help = "Importa a equipe da CAMF (com as senhas atuais) e os relatos do sistema antigo."

    def add_arguments(self, parser):
        parser.add_argument("--banco", default=BANCO_ANTIGO_PADRAO)
        parser.add_argument("--host", default=None)
        parser.add_argument("--porta", default=None, type=int)
        parser.add_argument("--usuario", default=None)
        parser.add_argument("--superusuario", default="paulo",
                            help="Username a criar como superusuário (padrão: paulo)")
        parser.add_argument("--dry-run", action="store_true")

    def _conectar_origem(self, opts):
        db = settings.DATABASES["default"]
        try:
            return MySQLdb.connect(
                host=opts["host"] or db["HOST"] or "localhost",
                port=opts["porta"] or int(db["PORT"]),
                user=opts["usuario"] or db["USER"],
                passwd=db["PASSWORD"], db=opts["banco"], charset="utf8mb4",
            )
        except MySQLdb.Error as e:
            raise CommandError(
                f"Não consegui abrir o banco de origem '{opts['banco']}': {e}\n"
                f"Restaure o dump do sistema antigo localmente, ou informe --host/--porta/--usuario."
            )

    # ------------------------------------------------------------------ leitura
    def _ler_origem(self, opts):
        con = self._conectar_origem(opts)
        c = con.cursor()
        c.execute("SELECT id, username, password, first_name, last_name, email, "
                  "is_superuser, is_staff, is_active, date_joined, last_login "
                  "FROM auth_user ORDER BY id")
        usuarios = c.fetchall()
        c.execute("SELECT id, nome, usuario_id FROM ati_camf_funcionario_camf ORDER BY id")
        funcionarios = c.fetchall()
        c.execute("SELECT id, numero, nome, descricao FROM camf_objetivo_camf ORDER BY id")
        objetivos = c.fetchall()
        c.execute("SELECT id, objetivo_camf_id, funcionario_camf_id, dt_relatorio, relato "
                  "FROM camf_objetivo_camf_relatorio ORDER BY id")
        relatos = c.fetchall()
        con.close()
        return usuarios, funcionarios, objetivos, relatos

    # ------------------------------------------------------------------ handle
    def handle(self, *args, **opts):
        usuarios, funcionarios, objetivos, relatos = self._ler_origem(opts)

        self.stdout.write(f"Origem: {opts['banco']}")
        self.stdout.write(f"  auth_user                  {len(usuarios):>5}  (com as senhas atuais)")
        self.stdout.write(f"  funcionario_camf           {len(funcionarios):>5}")
        self.stdout.write(f"  objetivo_camf              {len(objetivos):>5}")
        self.stdout.write(f"  objetivo_camf_relatorio    {len(relatos):>5}")

        nomes_antigos = {u[1] for u in usuarios}
        portais = self._logins_de_ati()
        descartaveis = [u for u in User.objects.exclude(username__in=nomes_antigos)
                        if u.username not in portais and u.username != opts["superusuario"]]

        self.stdout.write("\nNo destino:")
        self.stdout.write(f"  logins de ATI a preservar:  {sorted(portais) or 'nenhum'}")
        self.stdout.write(f"  contas de teste a remover:  {[u.username for u in descartaveis] or 'nenhuma'}")

        if opts["dry_run"]:
            self.stdout.write(self.style.WARNING("\n--dry-run: nada foi gravado."))
            self._avisar_superusuarios(usuarios)
            return

        with transaction.atomic():
            guardados = self._guardar_logins_de_ati(portais)
            self._limpar(nomes_antigos, descartaveis, {opts["superusuario"]})
            self._importar_usuarios(usuarios)
            self._restaurar_logins_de_ati(guardados)
            n_f = self._importar_funcionarios(funcionarios)
            n_o = self._importar_objetivos(objetivos)
            n_r = self._importar_relatos(relatos)
            self._garantir_superusuario(opts["superusuario"])

        self.stdout.write(self.style.SUCCESS(
            f"\nImportado: {len(usuarios)} usuários (senhas preservadas), {n_f} funcionários CAMF, "
            f"{n_o} objetivos, {n_r} relatos."))
        self._avisar_superusuarios(usuarios)

    # ------------------------------------------------------------------ partes
    def _logins_de_ati(self):
        """Login de ATI = usuário com vínculo em `usuario_instituicao`. É o do portal, e não tem
        equivalente no sistema antigo."""
        return {v.usuario.username for v in usuario_instituicao.objects.select_related("usuario")}

    def _guardar_logins_de_ati(self, nomes):
        """Guarda senha, grupos e instituições antes de liberar o id. O id não importa para eles —
        nada de ATI referencia usuário por número."""
        guardados = []
        for u in User.objects.filter(username__in=nomes):
            guardados.append({
                "username": u.username, "password": u.password, "email": u.email,
                "first_name": u.first_name, "last_name": u.last_name,
                "is_staff": u.is_staff, "is_active": u.is_active,
                "grupos": list(u.groups.values_list("id", flat=True)),
                "instituicoes": list(
                    usuario_instituicao.objects.filter(usuario=u).values_list("instituicao_id", flat=True)),
            })
        usuario_instituicao.objects.filter(usuario__username__in=nomes).delete()
        User.objects.filter(username__in=nomes).delete()
        return guardados

    def _limpar(self, nomes_antigos, descartaveis, preservados):
        """Ordem obrigatória: relato -> funcionario_camf -> usuário (as FKs são PROTECT).

        Só apaga usuário que a importação vai RECRIAR (mesmo username no sistema antigo) ou que é
        andaime de desenvolvimento. Conta criada aqui e que não é nenhum dos dois — o `paulo`, por
        exemplo — fica de pé, inclusive com a senha que a pessoa já tiver trocado."""
        objetivo_camf_relatorio.objects.all().delete()
        funcionario_camf.objects.all().delete()
        objetivo_camf.objects.all().delete()
        for u in descartaveis:
            u.delete()
        User.objects.filter(username__in=nomes_antigos).exclude(
            username__in=preservados).delete()

    def _importar_usuarios(self, linhas):
        """IDs e HASHES de senha preservados — a equipe entra com a senha que já usa."""
        User.objects.bulk_create([
            User(id=i, username=un, password=senha, first_name=n or "", last_name=s or "",
                 email=e or "", is_superuser=bool(sup), is_staff=bool(st), is_active=bool(a),
                 date_joined=dj, last_login=ll)
            for i, un, senha, n, s, e, sup, st, a, dj, ll in linhas
        ], batch_size=200)
        self.stdout.write(f"  usuários: {len(linhas)} criados com id e senha originais")

    def _restaurar_logins_de_ati(self, guardados):
        for g in guardados:
            u = User.objects.create(
                username=g["username"], password=g["password"], email=g["email"],
                first_name=g["first_name"], last_name=g["last_name"],
                is_staff=g["is_staff"], is_active=g["is_active"])
            if g["grupos"]:
                u.groups.set(g["grupos"])
            for inst_id in g["instituicoes"]:
                usuario_instituicao.objects.create(usuario=u, instituicao_id=inst_id)
            self.stdout.write(f"  login de ATI '{g['username']}' recriado no id {u.id} "
                              f"(senha, grupo e instituição mantidos)")

    def _importar_funcionarios(self, linhas):
        funcionario_camf.objects.bulk_create([
            funcionario_camf(id=i, nome=n, usuario_id=uid) for i, n, uid in linhas
        ], batch_size=200)
        return len(linhas)

    def _importar_objetivos(self, linhas):
        objetivo_camf.objects.bulk_create([
            objetivo_camf(id=i, numero=num, nome=n, descricao=d) for i, num, n, d in linhas
        ], batch_size=200)
        return len(linhas)

    def _importar_relatos(self, linhas):
        objetivo_camf_relatorio.objects.bulk_create([
            objetivo_camf_relatorio(id=i, objetivo_camf_id=o, funcionario_camf_id=f,
                                    dt_relatorio=dt, relato=r)
            for i, o, f, dt, r in linhas
        ], batch_size=500)
        return len(linhas)

    def _garantir_superusuario(self, username):
        """Único usuário que NÃO vem do sistema antigo. Senha de `SENHA_PADRAO_EQUIPE`, para trocar
        no primeiro acesso."""
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"  superusuário '{username}': já existia")
            return
        senha = os.environ.get("SENHA_PADRAO_EQUIPE", "").strip()
        if not senha:
            raise CommandError(
                f"Para criar o superusuário '{username}' defina SENHA_PADRAO_EQUIPE no .env — "
                f"senha não é aceita por linha de comando de propósito."
            )
        u = User.objects.create_superuser(username=username, email="", password=senha)
        self.stdout.write(f"  superusuário '{username}': criado no id {u.id} "
                          f"(senha de SENHA_PADRAO_EQUIPE — troque no primeiro acesso)")

    def _avisar_superusuarios(self, usuarios):
        sups = [un for _i, un, _p, _n, _s, _e, sup, _st, _a, _dj, _ll in usuarios if sup]
        if sups:
            self.stderr.write(self.style.WARNING(
                f"\n⚠️  Superusuários vindos do sistema antigo: {', '.join(sups)}\n"
                f"   Eles mantêm a senha que já tinham. Revise quem ainda deve ter esse nível — "
                f"quem saiu da CAMF não deveria.\n"))
