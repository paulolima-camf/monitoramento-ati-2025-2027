# -*- coding: utf-8 -*-
"""
Deixa o banco LOCAL exatamente igual ao que o dump da NACAB leva — nada a mais, nada a menos.

Pedido do usuário (14/08): *"crie uma seed no banco local apenas com os dados que vc vai mandar
para o dump do nacab, pode apagar os dados que estão no monitoramento_ati_2025_2027 porque aí eu
vejo o que vc vai enviar"*.

Depois de rodar, o banco fica com:

    CATÁLOGOS DA CAMF (os mesmos 17 que o dump leva)
      rubrica_padrao · cargo_padrao · cbo (2.694) · classificacao_rh · tipo_demissao
      classificacao_atividade · situacao_atividade · produto_padrao · indicador_padrao
      tipo_evento · classificacao_evento · tipo_documento_evento · tipo_ocorrencia_evento
      tipo_documento_conta_bancaria · categoria_espaco_participativo (13)
      classificacao_grupo_social · camf.comunidade (78)

    CADASTRO BASE DA NACAB (o que o dump leva filtrado)
      regiao (5) · instituicao (NACAB + Cáritas) · instituicao_regiao · plano (ids 4 e 5)

    VAZIO
      todo o ati_orc, todo o ati_acomp, e o resto do camf

O que NÃO é tocado: `auth_user`, grupos de permissão e o tema do admin — senão você perde o login.

⚠️ APAGA DADO. Só roda contra banco local (checa o host) e pede --confirmar. O `ati_orc` da NACAB
volta a qualquer momento com `manage.py popular_nacab_orc_v2`, que lê as planilhas oficiais e é
idempotente.

Uso:
    python manage.py seed_igual_ao_dump                 # só mostra o que faria
    python manage.py seed_igual_ao_dump --confirmar     # executa
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from ati_camf.management.commands._guarda_producao import (
    argumento_forcar, exigir_ambiente_de_desenvolvimento,
)

# Tabelas esvaziadas por completo, na ordem de dependência (filhas primeiro).
# São todas as de ati_orc e ati_acomp, mais o que o `camf` guarda de acompanhamento.
LIMPAR = [
    # --- ati_acomp (execução)
    "ati_acomp_espaco_participativo_participante",
    "ati_acomp_espaco_participativo_comunidade",
    "ati_acomp_espaco_participativo_atividade",
    "ati_acomp_espaco_participativo_profissional",
    "ati_acomp_espaco_participativo",
    "ati_acomp_participante",
    "ati_acomp_timesheet",
    "ati_acomp_lancamento",
    "ati_acomp_funcionario_pagamento_detalhe",
    "ati_acomp_funcionario_pagamento",
    "ati_acomp_funcionario_cargo",
    "ati_acomp_detalhe_atividade_comunidade",
    "ati_acomp_detalhe_atividade_grupo_social",
    "ati_acomp_conta_bancaria_documento",
    "ati_acomp_conta_bancaria_extrato",
    "ati_acomp_conta_bancaria",
    "ati_acomp_fornecedor",
    # --- camf (acompanhamento da CAMF)
    "camf_atividade_avaliacao",
    "camf_plano_avaliacao",
    "camf_avaliacao_desempenho_ati",
    "camf_evento_atividade",
    "camf_evento_comunidade",
    "camf_evento_documento",
    "camf_evento_instituicao",
    "camf_evento_ocorrencia",
    "camf_funcionario_camf_evento",
    "camf_funcionario_evento_documento",
    "camf_evento",
    "camf_registro_entrega",
    "camf_meta_regra_quantidade",
    "camf_meta_padrao_monitoramento_criterio",
    "camf_meta_padrao_monitoramento",
    "camf_criterio_qualidade_meta",
    "camf_objetivo_camf_relatorio",
    "camf_objetivo_camf",
    "camf_grupo_social_comunidade",
    "camf_grupo_social_classificacao_grupo_social",
    "camf_grupo_social",
    # --- ati_orc (planejado) — volta com popular_nacab_orc_v2
    "ati_orc_detalhe_atividade_rubrica",
    "ati_orc_detalhe_atividade",
    "ati_orc_orcamento_atividade",
    "ati_orc_orcamento_rubrica",
    "ati_orc_planejamento_atividade",
    "ati_orc_produto_atividade",
    "ati_orc_indicador_atividade",
    "ati_orc_produto",
    "ati_orc_indicador",
    "ati_orc_rateio_planejado",
    "ati_orc_funcionario_custo",
    "ati_orc_atividade",
    "ati_orc_meta",
    "ati_orc_funcionario",
    "ati_camf_plano_parcela",
    # --- ati_camf: cadastro da CAMF que NÃO é catálogo e não vai no dump
    "ati_camf_funcionario_camf",
    "ati_camf_instituicao_evento",
]

# Linhas removidas por filtro (não a tabela inteira) — o dump também as filtra assim.
FILTRAR = [
    ("ati_camf_plano", "instituicao_id <> {inst}",
     "planos de outras ATIs"),
    ("ati_camf_instituicao_regiao", "instituicao_id <> {inst}",
     "vínculos região↔ATI de outras"),
    ("camf_comunidade", "plano_id IS NOT NULL AND plano_id NOT IN "
                        "(SELECT id FROM ati_camf_plano WHERE instituicao_id = {inst})",
     "comunidades presas a plano de outra ATI"),
    ("ati_camf_instituicao",
     "id <> {inst} AND tipo NOT LIKE '%%Gestora%%'",
     "outras assessorias"),
]

# Catálogos que TÊM de sobrar com dado — conferido no fim.
CATALOGOS_ESPERADOS = [
    "ati_camf_rubrica_padrao", "ati_camf_cargo_padrao", "ati_camf_cbo",
    "ati_camf_classificacao_rh", "ati_camf_tipo_demissao",
    "ati_camf_classificacao_atividade", "ati_camf_situacao_atividade",
    "ati_camf_produto_padrao", "ati_camf_indicador_padrao",
    "ati_camf_tipo_evento", "ati_camf_classificacao_evento",
    "ati_camf_tipo_documento_evento", "ati_camf_tipo_ocorrencia_evento",
    "ati_camf_tipo_documento_conta_bancaria",
    "ati_camf_categoria_espaco_participativo",
    "ati_camf_classificacao_grupo_social", "camf_comunidade",
    "ati_camf_regiao", "ati_camf_instituicao", "ati_camf_plano",
]


class Command(BaseCommand):
    help = "Deixa o banco local idêntico ao conteúdo do dump da NACAB."

    def add_arguments(self, parser):
        argumento_forcar(parser)
        parser.add_argument("--ati", default="NACAB", help="ATI de destino do dump")
        parser.add_argument("--confirmar", action="store_true",
                            help="Executa de verdade. Sem isso, só mostra o que faria.")

    def handle(self, *args, **opts):
        exigir_ambiente_de_desenvolvimento(self, opts, 'apaga tudo que não estiver no dump da ATI escolhida')
        db = settings.DATABASES["default"]
        if db["HOST"] not in ("localhost", "127.0.0.1", ""):
            raise CommandError(f"Recusando: host '{db['HOST']}' não é local.")

        from ati_camf.models import instituicao as m_inst
        inst = m_inst.objects.filter(nome__icontains=opts["ati"]).first()
        if inst is None:
            raise CommandError(f"Instituição não encontrada: {opts['ati']}")

        with connection.cursor() as c:
            c.execute("SELECT DATABASE()")
            banco = c.fetchone()[0]

        self.stdout.write(f"Banco: {banco}  |  ATI de destino: {inst.nome} (id={inst.id})"
                          .encode("ascii", "replace").decode())
        self.stdout.write("")

        seco = not opts["confirmar"]
        if seco:
            self.stdout.write(self.style.WARNING(
                "MODO SECO — nada sera apagado. Rode com --confirmar para executar.\n"))

        total = 0
        with transaction.atomic(), connection.cursor() as c:
            c.execute("SET FOREIGN_KEY_CHECKS = 0")

            # 1) tabelas esvaziadas por completo
            self.stdout.write("--- Esvaziando (ati_orc, ati_acomp, camf de acompanhamento):")
            for t in LIMPAR:
                c.execute(f"SELECT COUNT(*) FROM `{t}`")
                n = c.fetchone()[0]
                if n:
                    self.stdout.write(f"  {n:>6}  {t}")
                    total += n
                    if not seco:
                        c.execute(f"DELETE FROM `{t}`")

            # 2) linhas removidas por filtro
            self.stdout.write("\n--- Filtrando (deixa so o que vai no dump):")
            for tabela, where, rotulo in FILTRAR:
                cond = where.format(inst=inst.id)
                c.execute(f"SELECT COUNT(*) FROM `{tabela}` WHERE {cond}")
                n = c.fetchone()[0]
                if n:
                    self.stdout.write(f"  {n:>6}  {tabela}  ({rotulo})"
                                      .encode("ascii", "replace").decode())
                    total += n
                    if not seco:
                        c.execute(f"DELETE FROM `{tabela}` WHERE {cond}")

            c.execute("SET FOREIGN_KEY_CHECKS = 1")

            if seco:
                self.stdout.write(self.style.WARNING(
                    f"\nMODO SECO: {total} linhas SERIAM apagadas. Nada foi feito."))
                transaction.set_rollback(True)
                return

        self.stdout.write(self.style.SUCCESS(f"\n{total} linhas apagadas."))
        self._conferir()

    # ------------------------------------------------------------------ conferência
    def _conferir(self):
        """Imprime o estado final — é o que o usuário vai olhar para saber o que será enviado."""
        with connection.cursor() as c:
            self.stdout.write("\n=== O QUE SOBROU (= o que vai no dump) ===")
            faltando = []
            for t in CATALOGOS_ESPERADOS:
                c.execute(f"SELECT COUNT(*) FROM `{t}`")
                n = c.fetchone()[0]
                self.stdout.write(f"  {n:>6}  {t}")
                if n == 0:
                    faltando.append(t)

            self.stdout.write("\n=== DEVE ESTAR VAZIO ===")
            sujas = []
            c.execute("SHOW TABLES")
            for (t,) in sorted(c.fetchall()):
                if not (t.startswith("ati_orc") or t.startswith("ati_acomp")):
                    continue
                c.execute(f"SELECT COUNT(*) FROM `{t}`")
                n = c.fetchone()[0]
                if n:
                    sujas.append((t, n))
            if sujas:
                for t, n in sujas:
                    self.stdout.write(self.style.ERROR(f"  {n:>6}  {t}  <- deveria estar vazia"))
            else:
                self.stdout.write("  ati_orc e ati_acomp: todas vazias  OK")

            # os IDs que a ATI vai referenciar
            self.stdout.write("\n=== IDs QUE VAO NO DUMP ===")
            c.execute("SELECT id, nome, tipo FROM ati_camf_instituicao ORDER BY id")
            for i, nome, tipo in c.fetchall():
                self.stdout.write(f"  instituicao  id={i}  {nome} ({tipo})"
                                  .encode("ascii", "replace").decode())
            c.execute("SELECT id, instituicao_id, nome FROM ati_camf_plano ORDER BY id")
            for i, ii, nome in c.fetchall():
                self.stdout.write(f"  plano        id={i}  inst={ii}  {nome}"
                                  .encode("ascii", "replace").decode())
            c.execute("SELECT COUNT(*) FROM ati_camf_regiao")
            self.stdout.write(f"  regiao       {c.fetchone()[0]} linhas (R1-R5)")

        if faltando:
            self.stdout.write(self.style.ERROR(
                f"\nATENCAO: catalogos vazios que deveriam ter dado: {faltando}"))
        else:
            self.stdout.write(self.style.SUCCESS(
                "\nBanco local agora reflete exatamente o conteudo do dump."))
        self.stdout.write(
            "Para recarregar o orcamento da NACAB: manage.py popular_nacab_orc_v2")
