# -*- coding: utf-8 -*-
"""Traz do sistema ANTIGO as três tabelas que a CAMF preenche sobre si mesma.

    ati_camf_funcionario_camf      quem é quem na CAMF
    camf_objetivo_camf             o catálogo de objetivos
    camf_objetivo_camf_relatorio   os relatos, um por objetivo/pessoa/data

São dados da própria CAMF, não de ATI — por isso não vêm no dump de nenhuma ATI e precisam ser
migrados à parte. No ciclo 2025-2027 o schema dessas três é IDÊNTICO ao do sistema antigo (só o
`on_delete` mudou, o que não afeta dado), então a cópia é direta.

OS IDs SÃO PRESERVADOS nas três tabelas. Não é capricho: a equipe usa URLs do admin com o id
dentro (`?funcionario_camf__id__exact=33`), e `objetivo_camf_relatorio` referencia as outras duas
por número.

O `auth_user` é a exceção — ver "O PROBLEMA DO usuario_id" abaixo.

DE ONDE LÊ
----------
Do banco antigo no MESMO servidor MySQL, por padrão `monitoramento_ati`. Se o banco antigo estiver
noutro lugar, use --host/--porta/--usuario. **Nunca aponte para a VM de produção sem autorização
explícita** — restaure o dump localmente e leia dali, que é o que o padrão faz.

O PROBLEMA DO usuario_id
------------------------
`funcionario_camf.usuario` aponta para `auth_user`, e os ids COLIDEM entre os dois sistemas: no
antigo 1/2/3 são admin/lucas.oliveira/barbara.cunha; no novo são Camf/equipe.camf/nacab. Copiar
preservando id sobrescreveria os usuários do sistema novo.

A solução: os usuários são casados por **username**. Quem não existe é criado com id novo, e o
`funcionario_camf.usuario_id` é remapeado. Os ids das três tabelas de negócio continuam intactos.

SENHA
-----
Vem de `SENHA_PADRAO_EQUIPE` no `.env` — nunca da linha de comando, para não ficar no histórico do
shell nem na lista de processos. Todo usuário importado recebe essa senha. **É senha inicial: cada
pessoa troca no primeiro acesso.**

Uso:
    python manage.py importar_camf_do_antigo --dry-run     # só conta, não grava
    python manage.py importar_camf_do_antigo
    python manage.py importar_camf_do_antigo --superusuario paulo
"""

import os

import MySQLdb
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.models import funcionario_camf
from camf.models import objetivo_camf, objetivo_camf_relatorio

BANCO_ANTIGO_PADRAO = "monitoramento_ati"


class Command(BaseCommand):
    help = "Importa funcionario_camf, objetivo_camf e objetivo_camf_relatorio do sistema antigo."

    def add_arguments(self, parser):
        parser.add_argument("--banco", default=BANCO_ANTIGO_PADRAO,
                            help=f"Banco de origem (padrão: {BANCO_ANTIGO_PADRAO})")
        parser.add_argument("--host", default=None, help="Padrão: o mesmo host do banco novo")
        parser.add_argument("--porta", default=None, type=int)
        parser.add_argument("--usuario", default=None)
        parser.add_argument("--superusuario", default="paulo",
                            help="Username que deve existir como superusuário (padrão: paulo)")
        parser.add_argument("--dry-run", action="store_true", help="Só conta, não grava nada")

    # ------------------------------------------------------------------ origem
    def _conectar_origem(self, opts):
        db = settings.DATABASES["default"]
        try:
            return MySQLdb.connect(
                host=opts["host"] or db["HOST"] or "localhost",
                port=opts["porta"] or int(db["PORT"]),
                user=opts["usuario"] or db["USER"],
                passwd=db["PASSWORD"],
                db=opts["banco"],
                charset="utf8mb4",
            )
        except MySQLdb.Error as e:
            raise CommandError(
                f"Não consegui abrir o banco de origem '{opts['banco']}': {e}\n"
                f"Restaure o dump do sistema antigo localmente, ou informe --host/--porta/--usuario."
            )

    def handle(self, *args, **opts):
        seco = opts["dry_run"]
        senha = os.environ.get("SENHA_PADRAO_EQUIPE", "").strip()
        if not senha and not seco:
            raise CommandError(
                "SENHA_PADRAO_EQUIPE não definida. Acrescente ao .env (ou ao ambiente do servidor) "
                "a senha inicial da equipe — ela não é aceita por linha de comando de propósito."
            )

        origem = self._conectar_origem(opts)
        cur = origem.cursor()

        cur.execute("SELECT id, username, first_name, last_name, email, "
                    "is_superuser, is_staff, is_active FROM auth_user ORDER BY id")
        usuarios_antigos = cur.fetchall()
        cur.execute("SELECT id, nome, usuario_id FROM ati_camf_funcionario_camf ORDER BY id")
        funcionarios = cur.fetchall()
        cur.execute("SELECT id, numero, nome, descricao FROM camf_objetivo_camf ORDER BY id")
        objetivos = cur.fetchall()
        cur.execute("SELECT id, objetivo_camf_id, funcionario_camf_id, dt_relatorio, relato "
                    "FROM camf_objetivo_camf_relatorio ORDER BY id")
        relatos = cur.fetchall()
        origem.close()

        self.stdout.write(f"Origem: {opts['banco']}")
        self.stdout.write(f"  auth_user                  {len(usuarios_antigos):>5}")
        self.stdout.write(f"  funcionario_camf           {len(funcionarios):>5}")
        self.stdout.write(f"  objetivo_camf              {len(objetivos):>5}")
        self.stdout.write(f"  objetivo_camf_relatorio    {len(relatos):>5}")

        if seco:
            self.stdout.write(self.style.WARNING("\n--dry-run: nada foi gravado."))
            self._resumo_superusuarios(usuarios_antigos)
            return

        with transaction.atomic():
            mapa_usuario = self._importar_usuarios(usuarios_antigos, senha)
            self._garantir_superusuario(opts["superusuario"], senha)
            n_func = self._importar_funcionarios(funcionarios, mapa_usuario)
            n_obj = self._importar_objetivos(objetivos)
            n_rel = self._importar_relatos(relatos)

        self.stdout.write(self.style.SUCCESS(
            f"\nImportado: {len(mapa_usuario)} usuários, {n_func} funcionários CAMF, "
            f"{n_obj} objetivos, {n_rel} relatos."))
        self._resumo_superusuarios(usuarios_antigos)

    # ------------------------------------------------------------------ partes
    def _importar_usuarios(self, antigos, senha):
        """Casa por username. Devolve {id_antigo: objeto User no banco novo}."""
        mapa = {}
        criados = atualizados = 0
        for id_antigo, username, nome, sobrenome, email, sup, staff, ativo in antigos:
            u, novo = User.objects.get_or_create(
                username=username,
                defaults={"first_name": nome or "", "last_name": sobrenome or "",
                          "email": email or "", "is_superuser": bool(sup),
                          "is_staff": bool(staff), "is_active": bool(ativo)},
            )
            if not novo:
                # Já existia: preserva o que o sistema novo definiu, só completa o que falta.
                u.first_name = u.first_name or (nome or "")
                u.last_name = u.last_name or (sobrenome or "")
                u.email = u.email or (email or "")
                atualizados += 1
            else:
                criados += 1
            u.set_password(senha)
            u.save()
            mapa[id_antigo] = u
        self.stdout.write(f"  usuários: {criados} criados, {atualizados} já existiam "
                          f"(senha padronizada em todos)")
        return mapa

    def _garantir_superusuario(self, username, senha):
        u, novo = User.objects.get_or_create(
            username=username,
            defaults={"is_superuser": True, "is_staff": True, "is_active": True},
        )
        u.is_superuser = u.is_staff = u.is_active = True
        u.set_password(senha)
        u.save()
        self.stdout.write(f"  superusuário '{username}': {'criado' if novo else 'atualizado'}")

    def _importar_funcionarios(self, linhas, mapa_usuario):
        """IDs preservados — a equipe usa URLs do admin com o id dentro."""
        n = 0
        for id_, nome, usuario_id_antigo in linhas:
            u = mapa_usuario.get(usuario_id_antigo)
            if u is None:
                raise CommandError(
                    f"funcionario_camf id={id_} ({nome}) aponta para o usuário {usuario_id_antigo}, "
                    f"que não existe no auth_user de origem. Importação abortada."
                )
            funcionario_camf.objects.update_or_create(
                id=id_, defaults={"nome": nome, "usuario": u})
            n += 1
        return n

    def _importar_objetivos(self, linhas):
        n = 0
        for id_, numero, nome, descricao in linhas:
            objetivo_camf.objects.update_or_create(
                id=id_, defaults={"numero": numero, "nome": nome, "descricao": descricao})
            n += 1
        return n

    def _importar_relatos(self, linhas):
        """Em lote: são milhares. `bulk_create` com ignore_conflicts torna reexecutável."""
        existentes = set(objetivo_camf_relatorio.objects.values_list("id", flat=True))
        novos = [
            objetivo_camf_relatorio(
                id=id_, objetivo_camf_id=obj_id, funcionario_camf_id=func_id,
                dt_relatorio=dt, relato=relato)
            for id_, obj_id, func_id, dt, relato in linhas if id_ not in existentes
        ]
        objetivo_camf_relatorio.objects.bulk_create(novos, batch_size=500,
                                                    ignore_conflicts=True)
        if existentes:
            self.stdout.write(f"  relatos: {len(novos)} novos, {len(existentes)} já estavam")
        return len(novos)

    def _resumo_superusuarios(self, antigos):
        """Superusuário com senha padronizada é risco — mostrar sempre, para revisão."""
        sups = [un for _i, un, _n, _s, _e, s, _st, _a in antigos if s]
        if sups:
            self.stderr.write(self.style.WARNING(
                f"\n⚠️  SUPERUSUÁRIOS vindos do sistema antigo: {', '.join(sups)}\n"
                f"   Todos ficam com a senha padrão. Revise quem ainda deve ter esse nível — "
                f"gente que saiu da CAMF não deveria.\n"))
