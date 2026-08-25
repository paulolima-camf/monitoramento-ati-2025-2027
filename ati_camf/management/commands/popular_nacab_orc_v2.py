"""Popula o `ati_orc` da NACAB a partir das PLANILHAS OFICIAIS de 31/07/2026.

Substitui o `popular_nacab_orc` original (2026-08-12), que extraía por aproximação dos PDFs do
plano de 2025. As planilhas são fonte muito melhor: trazem o vínculo atividade↔meta declarado
explicitamente (resolvendo o placeholder `PENDENTE`), os códigos de atividade que a própria NACAB
usa (`MA04`, `MR01`, `MF00`, `MG00`), e o orçamento real mês a mês por rubrica — não rateio
uniforme.

FONTE (documentos-orcamento/NACAB/, entregues pelo usuário em 2026-08-12):
  Anexo I.1/
    202607_Planilha de atividades e metas do Anexo I.1.xlsx   → atividades + metas + vínculo
    202607_Planilha_Orçamentária_Anexo 1.1 (1).xlsx           → orçamento (rubrica + atividade)
  Remanescente do Acordo/
    202607_Planilha_Orçamentária_Remanescente (1).xlsx        → orçamento + atividades

O QUE MUDA EM RELAÇÃO AO QUE ESTAVA NO BANCO (decisão do usuário: "versão vigente, substitui
tudo"):
  - Anexo I.1:    R$ 20.857.956,44 → R$ 13.918.612,41
  - Remanescente: R$  6.563.412,34 → R$  1.963.610,49
  - Período: ago/2025-mai/2027 (22 meses) → mai/2026-mai/2027 (13 meses)
  - Atividades Anexo I.1: 17 inventadas (`1A`..`17A`) → 13 reais (`MA04`..`MG00`)
  - Atividades Remanescente: 16 inventadas (`1R`..`16R`) → 8 reais (`MR01`..`MG00`)
  - Vínculo atividade↔meta: todos `PENDENTE` → declarado pela planilha

LIMITAÇÕES CONHECIDAS (ler antes de mostrar pra alguém):
  (a) `classificacao_atividade` continua sendo APROXIMAÇÃO — a planilha traz "Atividade para
      realização da meta N", que não mapeia no catálogo da CAMF. Quem corrige isso é a própria
      NACAB, ao receber o dump. (`atividade_padrao` e `categoria_atividade`, que também eram
      aproximação aqui, deixaram de existir em 2026-08-14 — decisões P1/P2 da reunião de 13/08.)
  (b) O plano Remanescente NÃO tem planilha de atividades/metas equivalente à do Anexo I.1 —
      as 6 metas vêm do PDF anterior e as atividades `MR01..MR06` são inferidas da aba de
      orçamento por atividade. O vínculo MR0N→meta N é a hipótese óbvia (numeração casa), mas
      NÃO está declarado em documento. Marcado na observação de cada atividade.
  (c) `funcionario`/`funcionario_custo`/`planejamento_atividade` não são populados. A planilha
      tem aba de Cargos e de Rateio Salarial (62%/8%/30%), mas por CARGO, não por pessoa
      nomeada — e `rateio_planejado` exige FK de funcionário. Fica pra quando houver dado de RH
      nominal.
  (d) Metas do Anexo I.1: a planilha referencia metas 4..18 e uma "meta 19 Apoio e Gestão
      (CAMF)" que não existia no conjunto anterior. As metas 1,2,3,9,11,13,15 continuam vindo do
      PDF (nenhuma atividade aponta pra elas nesta revisão).

Idempotente: apaga o `ati_orc` da NACAB e repopula. NUNCA toca em outra instituição.
"""

from decimal import Decimal
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from ati_camf.management.commands._guarda_producao import (
    argumento_forcar, exigir_ambiente_de_desenvolvimento,
)

from ati_camf.models import (
    instituicao, plano, regiao, rubrica_padrao,
    classificacao_atividade, situacao_atividade,
)
from ati_orc.models import (
    meta, atividade, orcamento_atividade, orcamento_rubrica,
    planejamento_atividade, detalhe_atividade, detalhe_atividade_rubrica,
    indicador, indicador_atividade, produto, produto_atividade, rateio_planejado,
)

BASE = Path(r"c:\Users\PauloLima\Documents\Projetos\documentos-orcamento\NACAB")
XLS_ATV_A11 = BASE / "20260731_Plano_Anexo 1.1" / "202607_Planilha de atividades e metas do Anexo I.1.xlsx"
XLS_ORC_A11 = BASE / "20260731_Plano_Anexo 1.1" / "202607_Planilha_Orçamentária_Anexo 1.1 (1).xlsx"
XLS_ORC_REM = BASE / "20260731_Plano_Remanescente do Acordo" / "202607_Planilha_Orçamentária_Remanescente (1).xlsx"

# Mapa grupo de rubrica da planilha (nível 1) → rubrica_padrao do catálogo da CAMF.
# A planilha da NACAB usa uma taxonomia própria de 10 grupos; o catálogo da CAMF tem 23 rubricas.
# Este mapa é o de-para. Onde não há equivalente exato, cai em "Outros" (18).
MAPA_RUBRICA = {
    "PESSOAL": "Proventos bruto",
    "SERVIÇO DE TERCEIROS": "Serviços Terceirizados",
    "CONSULTORIAS": "Consultorias",
    "MATERIAL DE CONSUMO E EXPEDIENTE": "Material de Consumo e Expediente",
    "MATERIAL PERMANENTE / INVESTIMENTOS": "Material permanente / Investimentos",
    "TRANSPORTE": "Transporte",
    "ALIMENTAÇÃO": "Alimentação",
    "VIAGENS": "Viagens",
    "TARIFAS E TAXAS": "Outros",
    "LOGÍSTICA EG": "Espaços Participativos",
}

# Sub-rubricas de PESSOAL têm rubrica_padrao própria no catálogo — mais preciso que jogar tudo
# em "Proventos bruto".
MAPA_RUBRICA_PESSOAL = {
    "Salários": "Proventos bruto",
    "Encargos": "Encargos sociais - empregado e patronal",
    "Benefícios": "Benefícios a empregados",
    "Provisões": "Provisão temporária ( 1/3 férias e 13º)",
}

# Metas do plano Remanescente (do PDF — não há planilha de metas equivalente à do Anexo I.1).
METAS_REMANESCENTE = {
    "1": "Material didático informativo (impresso/digital) sobre temas do Acordo Remanescente",
    "2": "Participação de ao menos 50% dos membros da Instância Regional em reuniões",
    "3": "24 reuniões/ano com atores externos conforme demanda das Comissões Locais",
    "4": "Prestação de contas físico-financeira trimestral (4 apresentações presenciais)",
    "5": "Envolvimento mínimo de 270 pessoas atingidas da R3 em debates/devolutivas",
    "6": "Envolvimento/apoio a PCTs em projetos dos Anexos I.3/I.4, com 100% das demandas",
}

# Atividades do Remanescente — a aba de orçamento por atividade lista os IDs, mas não a descrição.
# Descrições derivadas do plano; vínculo MR0N→meta N é hipótese (ver limitação (b)).
# NOTA (2026-08-12): o sufixo "(Remanescente)"/"(Anexo I.1)" em MF00/MG00 era necessário porque
# `atividade.descricao` tinha `unique=True` GLOBAL, redundante com o unique_together
# (plano, descricao). A migration 0006 removeu esse unique global — o sufixo foi mantido mesmo
# assim, porque distinguir "Gestão do Anexo I.1" de "Gestão do Remanescente" na listagem do admin
# é útil de qualquer forma. Não é mais uma limitação técnica, é escolha de legibilidade.
ATIVIDADES_REMANESCENTE = {
    "MF00": ("Suporte às atividades finalísticas (Remanescente)", None),
    "MG00": ("Gestão (Remanescente)", None),
    "MR01": ("Produzir e divulgar material informativo sobre o Acordo Remanescente", "1"),
    "MR02": ("Apoiar operacionalmente a Instância Regional (Rede R3)", "2"),
    "MR03": ("Realizar reuniões com atores externos conforme demanda das Comissões Locais", "3"),
    "MR04": ("Prestação de contas físico-financeira trimestral", "4"),
    "MR05": ("Envolver pessoas atingidas da R3 em debates e devolutivas", "5"),
    "MR06": ("Apoiar PCTs em projetos dos Anexos I.3 e I.4", "6"),
}


def _norm(v):
    return str(v).strip() if v is not None else ""


def _dec(v):
    if not isinstance(v, (int, float)):
        return None
    return Decimal(str(round(float(v), 2)))


class Command(BaseCommand):
    help = "Popula ati_orc da NACAB a partir das planilhas oficiais de 31/07/2026 (substitui popular_nacab_orc)."

    def add_arguments(self, parser):
        argumento_forcar(parser)
        parser.add_argument("--dry-run", action="store_true",
                            help="Mostra o que faria, sem gravar nada.")

    def handle(self, *args, **opts):
        exigir_ambiente_de_desenvolvimento(self, opts, 'recarrega o ati_orc da NACAB, apagando o que já existe')
        try:
            import openpyxl  # noqa
        except ImportError:
            raise CommandError("openpyxl não instalado: venv\\Scripts\\python.exe -m pip install openpyxl")

        for f in (XLS_ATV_A11, XLS_ORC_A11, XLS_ORC_REM):
            if not f.exists():
                raise CommandError(f"Planilha não encontrada: {f}")

        self.dry = opts["dry_run"]
        if self.dry:
            self.stdout.write(self.style.WARNING("*** DRY-RUN — nada será gravado ***\n"))

        with transaction.atomic():
            inst = instituicao.objects.get(nome__iexact="NACAB")
            self._limpar(inst)
            p_a11 = self._plano(inst, "Anexo I.1 - NACAB (R3) 2025-2027", "anexo_i1",
                                Decimal("13918612.41"))
            p_rem = self._plano(inst, "Remanescente Acordo - NACAB (R3) 2025-2027",
                                "participacao_informada", Decimal("1963610.49"))
            self._anexo_i1(p_a11)
            self._remanescente(p_rem)
            self._resumo(p_a11, p_rem)
            if self.dry:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("\n*** DRY-RUN — rollback feito ***"))

    # ------------------------------------------------------------------ limpeza
    def _limpar(self, inst):
        """Apaga só o ati_orc da NACAB. Ordem respeita as FKs (PROTECT)."""
        planos = plano.objects.filter(instituicao=inst)
        ats = atividade.objects.filter(plano__in=planos)
        n = {
            "orcamento_atividade": orcamento_atividade.objects.filter(atividade__in=ats).count(),
            "orcamento_rubrica": orcamento_rubrica.objects.filter(plano__in=planos).count(),
            "atividade": ats.count(),
            "meta": meta.objects.filter(plano__in=planos).count(),
        }
        detalhe_atividade_rubrica.objects.filter(detalhe_atividade__atividade__in=ats).delete()
        detalhe_atividade.objects.filter(atividade__in=ats).delete()
        indicador_atividade.objects.filter(atividade__in=ats).delete()
        produto_atividade.objects.filter(atividade__in=ats).delete()
        planejamento_atividade.objects.filter(atividade__in=ats).delete()
        orcamento_atividade.objects.filter(atividade__in=ats).delete()
        orcamento_rubrica.objects.filter(plano__in=planos).delete()
        rateio_planejado.objects.filter(plano__in=planos).delete()
        ats.delete()
        # `indicador`/`produto` são catálogos por plano_padrao, não têm FK pra `plano` —
        # não entram na limpeza (e o Carlos confirmou em 2026-08-08 que não são usados).
        meta.objects.filter(plano__in=planos).delete()
        self.stdout.write("Limpeza (NACAB): " + ", ".join(f"{k}={v}" for k, v in n.items()))

    def _plano(self, inst, nome, tipo, valor):
        obj, _ = plano.objects.update_or_create(
            instituicao=inst, nome=nome,
            defaults=dict(tipo_plano=tipo, valor_contratado=valor),
        )
        self.stdout.write(f"Plano: {nome} = R$ {valor:,.2f}")
        return obj

    # ------------------------------------------------------------------ helpers
    # Fim / Apoio / Gestão pelo código da atividade. Antes isto era `classificacao_atividade=2`
    # (Apoio) fixo em TODAS, com o booleano `indica_gestao` marcando MF00/MG00 à parte — ou seja,
    # o campo bom não distinguia nada e o redundante era o único com sinal. Com o booleano
    # removido, a classificação passa a carregar a informação, que é o lugar dela.
    #
    #   MG00  Gestão                              -> 3 Gestão
    #   MF00  Suporte às atividades finalísticas  -> 4 Apoio e fim
    #   MA*/MR*  as finalísticas                  -> 1 Fim
    #
    # "Apoio e fim" (4) passou a existir em `classificacao_atividade` na migration 0003 de
    # `ati_camf`, alinhado com `classificacao_rh`. Antes dela, MF00 era classificada como
    # "Apoio" (2) por falta de valor melhor — ver explicação/auditoria-campos-redundantes.md.
    CLASSIFICACAO_POR_CODIGO = {"MG00": 3, "MF00": 4}

    def _classificacao(self, cod):
        return classificacao_atividade.objects.get(pk=self.CLASSIFICACAO_POR_CODIGO.get(cod, 1))

    def _defaults_atividade(self):
        # atividade_padrao/categoria_atividade saíram do schema em 2026-08-14 (decisões P1/P2).
        # A `meta` — que a planilha oficial traz preenchida — passa a ser a única classificação.
        return dict(
            situacao_atividade=situacao_atividade.objects.get(pk=1),   # Planejada
            regiao=regiao.objects.get(codigo="R3"),
        )

    def _rubrica_para(self, nivel_1, nivel_2):
        if nivel_1.upper() == "PESSOAL":
            nome = MAPA_RUBRICA_PESSOAL.get(nivel_2, "Proventos bruto")
        else:
            nome = MAPA_RUBRICA.get(nivel_1.upper(), "Outros")
        return rubrica_padrao.objects.get(nome=nome)

    def _meses(self, ws, linha_hdr=2, col_ini=2, n=13):
        """Lê o cabeçalho de meses (datas na linha 3 da planilha)."""
        rows = list(ws.iter_rows(values_only=True))
        hdr = rows[linha_hdr]
        out = []
        for c in hdr[col_ini:col_ini + n]:
            if hasattr(c, "year"):
                out.append((c.year, c.month))
        return out

    # ------------------------------------------------------------------ Anexo I.1
    def _anexo_i1(self, pl):
        import openpyxl
        wb = openpyxl.load_workbook(XLS_ATV_A11, data_only=True)
        rows = list(wb.worksheets[0].iter_rows(values_only=True))

        metas, atividades = {}, {}
        for r in rows[1:]:
            cod_atv = _norm(r[1])
            if not cod_atv:
                continue
            bruto = _norm(r[6])                      # "4" ou "19 Apoio e Gestão A-I.1 (CAMF)"
            cod_meta = bruto.split()[0] if bruto else None
            desc_meta = _norm(r[7])
            if desc_meta in ("", "NA"):
                desc_meta = bruto if len(bruto) > 3 else f"Meta {cod_meta}"
            if cod_meta and cod_meta not in metas:
                metas[cod_meta] = desc_meta[:300]
            atividades[cod_atv] = dict(
                descricao=_norm(r[2])[:300], meta=cod_meta,
                produto=_norm(r[5]), datas=_norm(r[8]), sintetico=_norm(r[3]),
            )

        objs_meta = {}
        for cod, desc in sorted(metas.items(), key=lambda kv: (len(kv[0]), kv[0])):
            objs_meta[cod] = meta.objects.create(
                plano=pl, codigo_local=cod[:10], descricao=desc,
                observacao="Fonte: 202607_Planilha de atividades e metas do Anexo I.1.xlsx (31/07/2026).",
            )
        self.stdout.write(f"  Anexo I.1: {len(objs_meta)} metas")

        d = self._defaults_atividade()
        objs_atv = {}
        for cod, info in sorted(atividades.items()):
            m = objs_meta.get(info["meta"])
            if m is None:
                self.stdout.write(self.style.WARNING(f"    ! {cod} sem meta — pulada"))
                continue
            # Sufixo por legibilidade no admin — MF00/MG00 se repetem entre os dois planos.
            # (Não é mais restrição do banco: a migration 0006 tirou o unique global.)
            desc = info["descricao"]
            if cod in ("MF00", "MG00"):
                desc = f"{desc} (Anexo I.1)"
            objs_atv[cod] = atividade.objects.create(
                plano=pl, meta=m, codigo=cod,
                dt_inicio=date(2026, 5, 1), dt_fim=date(2027, 5, 31),
                descricao=desc[:300],
                classificacao_atividade=self._classificacao(cod),
                observacao=(f"Fonte: planilha oficial 31/07/2026. Sintético: {info['sintetico']}. "
                            f"Produto: {info['produto']}. Datas previstas: {info['datas']}. "
                            f"ATENÇÃO: `classificacao_atividade` é aproximação — a planilha traz "
                            f"apenas 'Atividade para realização da meta N'. O vínculo com a meta, "
                            f"esse sim, é documental."),
                **d,
            )
        self.stdout.write(f"  Anexo I.1: {len(objs_atv)} atividades")

        wb2 = openpyxl.load_workbook(XLS_ORC_A11, data_only=True)
        self._orcamento_rubrica(wb2["Anexo 1.1"], pl)
        self._orcamento_atividade(wb2["Atividades Anexo 1.1"], objs_atv)

    # ------------------------------------------------------------------ Remanescente
    def _remanescente(self, pl):
        import openpyxl
        objs_meta = {}
        for cod, desc in METAS_REMANESCENTE.items():
            objs_meta[cod] = meta.objects.create(
                plano=pl, codigo_local=cod, descricao=desc,
                observacao="Fonte: plano Remanescente do Acordo (PDF). Não há planilha de metas equivalente à do Anexo I.1.",
            )
        self.stdout.write(f"  Remanescente: {len(objs_meta)} metas")

        d = self._defaults_atividade()
        objs_atv = {}
        for cod, (desc, cod_meta) in ATIVIDADES_REMANESCENTE.items():
            if cod_meta:
                m = objs_meta[cod_meta]
                obs_meta = (f"Vínculo com a meta {cod_meta} é HIPÓTESE (a numeração casa), não "
                            f"declarado em documento — confirmar com a NACAB.")
            else:
                m = objs_meta["4"]  # gestão/suporte → prestação de contas
                obs_meta = ("Atividade de gestão/suporte, sem meta finalística declarada — "
                            "vinculada provisoriamente à meta 4. Confirmar com a NACAB.")
            objs_atv[cod] = atividade.objects.create(
                plano=pl, meta=m, codigo=cod,
                dt_inicio=date(2026, 5, 1), dt_fim=date(2027, 5, 31),
                descricao=desc[:300],
                classificacao_atividade=self._classificacao(cod),
                observacao=f"Fonte: planilha orçamentária Remanescente 31/07/2026. {obs_meta}",
                **d,
            )
        self.stdout.write(f"  Remanescente: {len(objs_atv)} atividades")

        wb = openpyxl.load_workbook(XLS_ORC_REM, data_only=True)
        self._orcamento_rubrica(wb["remanescente"], pl)
        self._orcamento_atividade(wb["Atividades Remanescentes"], objs_atv)

    # ------------------------------------------------------------------ orçamento
    def _orcamento_rubrica(self, ws, pl):
        """Lê a aba de orçamento por rubrica. Grava só as SUB-rubricas (nível 3, ex. '2.10'),
        não os totais de grupo — senão o valor entraria duas vezes."""
        meses = self._meses(ws)
        rows = list(ws.iter_rows(values_only=True))
        grupo_atual, n, total = "", 0, Decimal("0")
        for r in rows:
            cod, lab = _norm(r[0]), _norm(r[1])
            if not cod or not lab:
                continue
            if cod.isdigit():                      # linha de grupo (1, 2, 3...) — só guarda
                grupo_atual = lab
                continue
            if "." not in cod:
                continue
            rub = self._rubrica_para(grupo_atual, lab)
            for i, (ano, mes) in enumerate(meses):
                v = _dec(r[2 + i])
                if v is None or v == 0:
                    continue
                orcamento_rubrica.objects.create(
                    plano=pl, ano=ano, mes=mes,
                    nivel_1=grupo_atual[:150], nivel_2=lab[:150],
                    nivel_3=f"{cod} {lab}"[:150],
                    rubrica_padrao=rub, valor=v,
                    valor_nao_alocado_atividades=Decimal("0"),
                    observacao="Fonte: planilha orçamentária oficial 31/07/2026.",
                )
                n += 1
                total += v
        self.stdout.write(f"    orcamento_rubrica: {n} linhas, R$ {total:,.2f}")

    def _orcamento_atividade(self, ws, objs_atv):
        """Aba 'Atividades ...' — uma linha por atividade, uma coluna por mês."""
        meses = self._meses(ws, linha_hdr=0, col_ini=1, n=13)
        rows = list(ws.iter_rows(values_only=True))
        rub_generica = rubrica_padrao.objects.get(nome="Outros")
        n, total, faltando = 0, Decimal("0"), []
        for r in rows[1:]:
            cod = _norm(r[0])
            if not cod or cod.upper() == "TOTAL":
                continue
            atv = objs_atv.get(cod)
            if atv is None:
                faltando.append(cod)
                continue
            for i, (ano, mes) in enumerate(meses):
                v = _dec(r[1 + i])
                if v is None or v == 0:
                    continue
                orcamento_atividade.objects.create(
                    atividade=atv, rubrica_padrao=rub_generica, ano=ano, mes=mes, valor=v,
                    observacao="Fonte: planilha orçamentária oficial 31/07/2026, aba de atividades. "
                               "Rubrica 'Outros' porque a planilha dá o total por atividade/mês, "
                               "sem quebra por rubrica.",
                )
                n += 1
                total += v
        self.stdout.write(f"    orcamento_atividade: {n} linhas, R$ {total:,.2f}")
        if faltando:
            self.stdout.write(self.style.WARNING(f"    ! sem atividade cadastrada: {faltando}"))

    # ------------------------------------------------------------------ resumo
    def _resumo(self, p_a11, p_rem):
        self.stdout.write("\n" + "=" * 68)
        for pl in (p_a11, p_rem):
            ats = atividade.objects.filter(plano=pl)
            somas = {
                "metas": meta.objects.filter(plano=pl).count(),
                "atividades": ats.count(),
                "orc_rubrica": orcamento_rubrica.objects.filter(plano=pl).count(),
                "orc_atividade": orcamento_atividade.objects.filter(atividade__in=ats).count(),
            }
            tot_r = sum((o.valor for o in orcamento_rubrica.objects.filter(plano=pl)), Decimal("0"))
            tot_a = sum((o.valor for o in orcamento_atividade.objects.filter(atividade__in=ats)), Decimal("0"))
            self.stdout.write(f"\n{pl.nome}")
            self.stdout.write(f"  contratado         R$ {pl.valor_contratado:>16,.2f}")
            self.stdout.write(f"  soma rubricas      R$ {tot_r:>16,.2f}  ({somas['orc_rubrica']} linhas)")
            self.stdout.write(f"  soma atividades    R$ {tot_a:>16,.2f}  ({somas['orc_atividade']} linhas)")
            self.stdout.write(f"  metas={somas['metas']}  atividades={somas['atividades']}")
            d = abs(tot_r - pl.valor_contratado)
            flag = self.style.SUCCESS("OK") if d < Decimal("1.00") else self.style.WARNING(f"DIVERGE R$ {d:,.2f}")
            self.stdout.write(f"  conferência rubrica x contratado: {flag}")
        pend = atividade.objects.filter(plano__in=[p_a11, p_rem], meta__codigo_local="PENDENTE").count()
        self.stdout.write("\n" + ("=" * 68))
        self.stdout.write(self.style.SUCCESS(f"Atividades com meta PENDENTE: {pend} (era 33)"))
