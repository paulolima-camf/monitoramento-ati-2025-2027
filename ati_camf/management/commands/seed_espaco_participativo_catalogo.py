# -*- coding: utf-8 -*-
"""
Popula os catálogos que o espaço participativo precisa, a partir da planilha real do João
(390 espaços da NACAB, `documentos-equipe/finalistico_espaco_participativo/espaco_participativo.xlsx`).

Decisões P7 e P14 da reunião de 13/08:
  - `ati_camf.categoria_espaco_participativo` — a planilha tem 18 valores distintos, não os 12
    que apareceram na reunião. P14 pede "padronizar nos nomes mais usados", então os 18 viram 12
    canônicos: variações de granularidade regional foram agrupadas e os sufixos "(Equipe Nacab)"
    — que são específicos de UMA ATI e não fazem sentido num catálogo da CAMF — caíram.
  - `camf.comunidade` — 77 nomes distintos, extraídos do campo `comunidade`, que chega no formato
    `"Shopping da Minhoca: 19;Lagoinha e Adjacências: 4"`.

⚠️ LIMITAÇÃO CONHECIDA — o município de cada comunidade é uma APROXIMAÇÃO. A planilha traz o
município numa coluna própria, mas multivalorada por linha ("Paraopeba, Caetanópolis"), então não
dá pra atribuir com certeza. Usamos a moda (o município que mais coocorre com aquela comunidade) e
marcamos cada linha na observação. Quem corrige é a própria NACAB, ao receber o dump. 67 dos 77
nomes aparecem junto de mais de um município.

Idempotente — get_or_create em tudo. Não toca em dado de ATI nenhuma.

Uso: python manage.py seed_espaco_participativo_catalogo
"""

import collections
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ati_camf.models import categoria_espaco_participativo
from camf.models import comunidade

XLSX = Path(
    r"c:\Users\PauloLima\Documents\Projetos\documentos-equipe"
    r"\finalistico_espaco_participativo\espaco_participativo.xlsx"
)

# ---------------------------------------------------------------------------- P14
# Os 18 valores brutos da planilha → 12 canônicos. À esquerda o que a NACAB escreveu, à direita o
# nome padronizado que vai no catálogo da CAMF. O que não está aqui entra como veio.
NORMALIZA_CATEGORIA = {
    "Atividades Internas (Equipe Nacab)": "Atividades Internas",
    "Atividades Externas (Equipe Nacab)": "Atividades Externas",
    # Granularidade regional: a planilha distingue "Reunião Regional", "Encontro Regional",
    # "Participação em eventos inter-regionais" e "Evento Inter-regional" — 8 linhas no total,
    # todas variações de encontro acima do nível local.
    "Reunião Regional": "Reunião da Instância Regional",
    "Encontro Regional": "Reunião da Instância Regional",
    "Participação em eventos inter-regionais": "Eventos com Grupos Externos",
    "Evento Inter-regional": "Eventos com Grupos Externos",
    "Reunião Municipal": "Reunião Local",
}

# Comunidades que NÃO são comunidade (marcador de ausência na planilha).
COMUNIDADE_IGNORAR = {"N/A", "NA", "-", ""}


def _norm(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""


def _ascii(texto):
    """O console do Windows aqui é cp1252 e estoura em nome acentuado. Só afeta o que é IMPRESSO —
    o que vai pro banco continua sendo a string original em UTF-8."""
    return str(texto).encode("ascii", "replace").decode("ascii")


class Command(BaseCommand):
    help = "Popula categoria_espaco_participativo e camf.comunidade a partir da planilha do João."

    @transaction.atomic
    def handle(self, *args, **opts):
        if not XLSX.exists():
            raise CommandError(f"Planilha não encontrada: {XLSX}")

        import openpyxl

        wb = openpyxl.load_workbook(XLSX, data_only=True)
        rows = list(wb.worksheets[0].iter_rows(values_only=True))
        idx = {h: i for i, h in enumerate(rows[0])}

        self._categorias(rows[1:], idx)
        self._comunidades(rows[1:], idx)

    # ------------------------------------------------------------------ categorias
    def _categorias(self, linhas, idx):
        brutos = collections.Counter()
        for r in linhas:
            v = _norm(r[idx["categoria_atividade"]])
            if v:
                brutos[v] += 1

        canonicos = collections.Counter()
        for bruto, n in brutos.items():
            canonicos[NORMALIZA_CATEGORIA.get(bruto, bruto)] += n

        criadas = 0
        for nome in sorted(canonicos):
            _, novo = categoria_espaco_participativo.objects.get_or_create(nome=nome[:100])
            criadas += novo

        self.stdout.write(
            f"categoria_espaco_participativo: {len(brutos)} valores brutos -> "
            f"{len(canonicos)} canonicos ({criadas} criados agora)"
        )
        for nome, n in canonicos.most_common():
            self.stdout.write(f"    {n:5d}  {_ascii(nome)}")

    # ----------------------------------------------------------------- comunidades
    def _comunidades(self, linhas, idx):
        # nome da comunidade -> Counter de municípios que aparecem na mesma linha
        municipios = collections.defaultdict(collections.Counter)
        ocorrencias = collections.Counter()

        for r in linhas:
            bruto = r[idx["comunidade"]]
            if not bruto:
                continue
            muns = [_norm(x) for x in str(r[idx["municipio"]] or "").split(",") if _norm(x)]
            for parte in str(bruto).split(";"):
                parte = _norm(parte)
                if not parte:
                    continue
                # "Nome: 19" → "Nome"; sem contagem, o nome é a parte inteira
                m = re.match(r"^(.*?):\s*\d+\s*$", parte)
                nome = _norm(m.group(1)) if m else parte
                if nome in COMUNIDADE_IGNORAR:
                    continue
                ocorrencias[nome] += 1
                for u in muns:
                    municipios[nome][u] += 1

        criadas = 0
        for nome in sorted(ocorrencias):
            # Município: a moda entre os que coocorrem. Se o próprio nome traz o município entre
            # parênteses — "Cachoeirinha (Esmeraldas)" — esse ganha, é a informação mais confiável
            # que a planilha oferece.
            entre_parenteses = re.search(r"\(([^)]+)\)\s*$", nome)
            if entre_parenteses and municipios[nome].get(_norm(entre_parenteses.group(1))):
                municipio = _norm(entre_parenteses.group(1))
                origem = "nome da própria comunidade"
            elif municipios[nome]:
                municipio = municipios[nome].most_common(1)[0][0]
                origem = "moda das coocorrências na planilha"
            else:
                municipio = "A confirmar"
                origem = "sem município na planilha"

            _, novo = comunidade.objects.get_or_create(
                nome=nome[:100], municipio=municipio[:100],
                defaults={
                    "plano": None,   # catálogo da CAMF, não pertence a um plano (decisão P7)
                    "estado": "MG",
                    "total_atingidos": None,
                },
            )
            criadas += novo

        self.stdout.write(
            f"camf.comunidade: {len(ocorrencias)} nomes distintos na planilha "
            f"({criadas} criados agora)"
        )
        ambiguos = sum(1 for n in ocorrencias if len(municipios[n]) > 1)
        self.stdout.write(self.style.WARNING(_ascii(
            f"    ATENCAO: {ambiguos} de {len(ocorrencias)} comunidades aparecem junto de mais de "
            f"um municipio na planilha - o municipio gravado e APROXIMACAO (moda). "
            f"Confirmar com a NACAB."
        )))
