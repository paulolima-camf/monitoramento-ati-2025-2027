# -*- coding: utf-8 -*-
"""Importa espaços participativos da planilha consolidada do finalístico (João) para o schema novo.

É o comando que a CAMF roda quando a ATI manda o arquivo no formato combinado na reunião de 13/08.
Normaliza os três campos que chegam como string agregada (decisões P7, P11, P13):

    comunidade        "Shopping da Minhoca: 19;Lagoinha e Adjacências: 4"
                      -> espaco_participativo_comunidade (uma linha por comunidade + nº pessoas)
    equipe_executora  "Facilitador: 2;Relatoria: 1;Acompanhamento técnico: 1"
                      -> espaco_participativo_profissional (função + quantidade)
    id_participantes  "15378;15359;14184"
                      -> participante + espaco_participativo_participante

⚠️ POR QUE ELE AINDA NÃO RODOU CONTRA A PLANILHA ATUAL (2026-08-14)

`atividade` é obrigatória no espaço participativo (decisão P12). A planilha que temos hoje traz
`atividade_plano` preenchido em 71 das 390 linhas (18%), como TEXTO LIVRE — e os valores são do
plano do ciclo ANTERIOR. Então: o comando está pronto e testado na normalização, mas **espera a
planilha no formato novo**, com `codigo_atividade` preenchido com o código real da atividade
(MA04, MR01, ...).

DE ONDE VEM A LÓGICA (30/09/2026)

A normalização e a gravação (uma linha lógica -> pai + filhas) moram em `portal/espaco_servico.py`
desde a Frente A do finalístico, porque a mesma regra agora serve à ATI no portal. Este comando é
um dos dois consumidores do serviço; o outro é a tela do portal. Aqui ficou só o que é do comando:
ler a planilha, o relatório e o portão de vínculo (P12).

Uso:
    python manage.py importar_espaco_participativo --arquivo <caminho.xlsx> --instituicao NACAB --dry-run
"""

import collections
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ati_camf.models import categoria_espaco_participativo, instituicao
from camf.models import comunidade
from portal import espaco_servico as servico


def _ascii(t):
    """Console do Windows é cp1252 — só afeta a impressão, não o que vai pro banco."""
    return str(t).encode('ascii', 'replace').decode('ascii')


class Command(BaseCommand):
    help = 'Importa espaços participativos da planilha do finalístico para o schema novo.'

    def add_arguments(self, parser):
        parser.add_argument('--arquivo', required=True, help='Caminho do .xlsx')
        parser.add_argument('--instituicao', required=True, help='Nome (ou parte) da instituição da ATI')
        parser.add_argument('--dry-run', action='store_true', help='Só relata, não grava')

    def handle(self, *args, **opts):
        caminho = Path(opts['arquivo'])
        if not caminho.exists():
            raise CommandError(f'Arquivo não encontrado: {caminho}')

        import openpyxl

        inst = instituicao.objects.filter(nome__icontains=opts['instituicao']).first()
        if inst is None:
            raise CommandError(f"Instituição não encontrada: {opts['instituicao']}")

        rows = list(openpyxl.load_workbook(caminho, data_only=True).worksheets[0].iter_rows(values_only=True))
        idx = {h: i for i, h in enumerate(rows[0])}
        linhas = [{h: r[i] for h, i in idx.items()} for r in rows[1:]]

        # ---------------------------------------------------------- vínculo (08/10/2026)
        # Deixou de ser um gate obrigatório (decisão P12, 14/08) — a planilha nova do João não traz
        # mais código de atividade confiável, só texto livre. `atividade` nasce pendente (None) e
        # é vinculada depois, na tela de Revisão da CAMF (automático ou manual). Este comando só
        # relata quantas linhas provavelmente vão precisar de vínculo manual, não bloqueia nada.
        com_atividade = sum(1 for l in linhas if servico._norm(l.get('atividade_bruta')))
        self.stdout.write(f'Linhas na planilha: {len(linhas)}')
        self.stdout.write(f'Linhas com texto de atividade preenchido: {com_atividade} '
                          f'(as demais nascem pendentes de vínculo)')

        self._relatorio(linhas)

        if opts['dry_run']:
            self.stdout.write(self.style.WARNING('\n--dry-run: nada foi gravado.'))
            return

        registros, erros_total = [], []
        for n, l in enumerate(linhas, start=1):
            registro, erros = servico.preparar(l, inst)
            if registro is not None:
                registros.append(registro)
            else:
                erros_total.append((n, erros))
        if erros_total:
            for n, erros in erros_total[:10]:
                self.stdout.write(self.style.WARNING(f'  Linha {n}: {"; ".join(erros)}'))
            raise CommandError(f'{len(erros_total)} linha(s) com erro — nada foi gravado '
                               f'(tudo ou nada). Corrija a planilha e rode de novo.')
        servico.criar_muitos(inst, registros)
        pendentes = sum(1 for r in registros if r.atividade_bruta or r.plano_bruto)
        self.stdout.write(self.style.SUCCESS(
            f'\n{len(registros)} espacos participativos importados '
            f'({pendentes} pendentes de vinculo — revisar em /portal/revisao-espaco/).'))

    # ------------------------------------------------------------------ relatório
    def _relatorio(self, linhas):
        cats, coms, funcs, parts = collections.Counter(), set(), collections.Counter(), set()
        for l in linhas:
            if l.get('categoria_atividade') is not None:
                cats[servico.normalizar_categoria(l.get('categoria_atividade'))] += 1
            coms.update(n for n, _ in servico.pares(l.get('comunidade')))
            funcs.update(n for n, _ in servico.pares(l.get('equipe_executora')))
            parts.update(servico._ids(l.get('id_participantes')))

        self.stdout.write(
            f'\nNormalizacao: {len(cats)} categorias, {len(coms)} comunidades, '
            f'{len(funcs)} funcoes de equipe, {len(parts)} participantes distintos')

        faltando_cat = [c for c in cats if c and not categoria_espaco_participativo.objects.filter(nome=c).exists()]
        faltando_com = [c for c in coms if not comunidade.objects.filter(nome=c).exists()]
        for rotulo, faltando in (('categoria', faltando_cat), ('comunidade', faltando_com)):
            if faltando:
                self.stdout.write(self.style.WARNING(
                    f'  {len(faltando)} {rotulo}(s) fora do catalogo — rode '
                    f'seed_espaco_participativo_catalogo antes: {_ascii(faltando[:5])}'))
