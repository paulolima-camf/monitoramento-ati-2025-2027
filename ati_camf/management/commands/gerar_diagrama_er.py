# -*- coding: utf-8 -*-
"""Gera o diagrama ER do banco em Mermaid, direto dos models.

POR QUE NÃO EXPORTAR DO DBEAVER
-------------------------------
Dá para exportar de lá, e para uma olhada rápida funciona. Mas o layout automático de 77 tabelas
com ~100 chaves estrangeiras vira um novelo, e o PNG que sai envelhece: quando o schema muda,
ninguém lembra de reexportar. Este comando lê os models, então o diagrama é sempre o schema de
hoje — e o texto Mermaid vai para o git, com diff legível.

O QUE ELE DESENHA
-----------------
Por padrão, só o que a ATI preenche (`--escopo ati`): as 13 tabelas do portal mais os catálogos
que elas referenciam, desenhados como pontas. É o recorte útil para o contato técnico de uma ATI —
mandar as 77 só atrapalha.

    --escopo ati        as 13 que a ATI preenche + catálogos referenciados   (padrão)
    --escopo orc        tudo de ati_orc — o planejado
    --escopo acomp      tudo de ati_acomp — o executado
    --escopo tudo       os 4 apps

Uso:
    python manage.py gerar_diagrama_er --saida "c:\\...\\dumps\\NACAB"
    python manage.py gerar_diagrama_er --escopo orc --saida .
"""

from datetime import date
from pathlib import Path

from django.apps import apps as django_apps
from django.core.management.base import BaseCommand
from django.db import models as m

ESCOPOS = {
    "ati": "As tabelas que a sua ATI preenche",
    "orc": "ati_orc — o planejado",
    "acomp": "ati_acomp — o executado",
    "tudo": "O banco inteiro",
}


def _tipo(campo):
    """Tipo em linguagem de banco, não de Django — quem lê monta SQL."""
    if isinstance(campo, m.AutoField):
        return "int"
    if isinstance(campo, m.ForeignKey):
        return "int"
    if isinstance(campo, m.CharField):
        return f"varchar_{campo.max_length}"
    if isinstance(campo, m.DecimalField):
        return f"decimal_{campo.max_digits}_{campo.decimal_places}"
    if isinstance(campo, m.TextField):
        return "text"
    if isinstance(campo, m.BooleanField):
        return "boolean"
    if isinstance(campo, m.DateTimeField):
        return "datetime"
    if isinstance(campo, m.DateField):
        return "date"
    if isinstance(campo, (m.SmallIntegerField, m.IntegerField)):
        return "int"
    return campo.get_internal_type().lower()


class Command(BaseCommand):
    help = "Gera o diagrama ER do banco em Mermaid, a partir dos models."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino")
        parser.add_argument("--escopo", default="ati", choices=sorted(ESCOPOS))

    def _models_do_escopo(self, escopo):
        if escopo == "ati":
            from portal.tabelas import TABELAS
            return [t.model for t in TABELAS.values()]
        if escopo in ("orc", "acomp"):
            return list(django_apps.get_app_config(f"ati_{escopo}").get_models())
        return [mo for a in ("ati_camf", "ati_orc", "ati_acomp", "camf")
                for mo in django_apps.get_app_config(a).get_models()]

    def handle(self, *args, **opts):
        escopo = opts["escopo"]
        principais = self._models_do_escopo(escopo)
        nomes_principais = {mo._meta.db_table for mo in principais}

        # Catálogos referenciados entram como PONTA: só o nome, sem detalhar coluna. Eles já vêm
        # preenchidos no dump, então a ATI não precisa saber o que tem dentro.
        pontas, relacoes = {}, []
        for mo in principais:
            for f in mo._meta.get_fields():
                if not (f.many_to_one or f.one_to_one) or not hasattr(f, "attname"):
                    continue
                alvo = f.related_model._meta.db_table
                if alvo not in nomes_principais:
                    pontas[alvo] = f.related_model
                obrigatorio = not f.null
                # ||--o{  = um-para-muitos obrigatório;  |o--o{ = opcional
                seta = "||--o{" if obrigatorio else "|o--o{"
                relacoes.append(f"    {alvo} {seta} {mo._meta.db_table} : {f.name}")

        linhas = [
            "```mermaid",
            "erDiagram",
        ]
        for mo in principais:
            linhas.append(f"    {mo._meta.db_table} {{")
            for f in mo._meta.get_fields():
                if not hasattr(f, "attname") or f.many_to_many:
                    continue
                marca = "PK" if f.primary_key else ("FK" if f.is_relation else "")
                obrig = '"obrigatorio"' if not (f.null or f.primary_key) else ""
                partes = [_tipo(f), f.attname, marca, obrig]
                linhas.append("        " + " ".join(x for x in partes if x))
            linhas.append("    }")
        for tabela in sorted(pontas):
            linhas.append(f"    {tabela} {{")
            linhas.append("        int id PK")
            linhas.append("    }")
        linhas += sorted(set(relacoes))
        linhas.append("```")

        cabecalho = f"""# Diagrama ER — {ESCOPOS[escopo]}

> Monitoramento ATI · CAMF · ciclo 2025-2027 · gerado em {date.today():%d/%m/%Y}
>
> Gerado a partir dos models do sistema (`manage.py gerar_diagrama_er`), então reflete o schema
> exato do dump que acompanha este arquivo.

**Como ler**

- `PK` é a chave primária, `FK` a chave estrangeira.
- `||--o{{` liga um registro a vários e é **obrigatório**: a coluna não aceita nulo.
- `|o--o{{` é a mesma ligação, mas **opcional**.
- As caixas com só o `id` são **catálogos da CAMF** — vêm preenchidos no dump, você só referencia
  o número. Não precisa criar nem alterar nada neles.

**Como visualizar**: cole o bloco abaixo em <https://mermaid.live>, ou abra este arquivo no GitHub
ou em qualquer editor Markdown com suporte a Mermaid (VS Code, Obsidian, Typora).

"""
        destino = Path(opts["saida"])
        destino.mkdir(parents=True, exist_ok=True)
        arq = destino / f"diagrama_er_{escopo}_{date.today():%Y%m%d}.md"
        arq.write_text(cabecalho + "\n".join(linhas) + "\n", encoding="utf-8")

        self.stdout.write(self.style.SUCCESS(f"Diagrama gerado: {arq}"))
        self.stdout.write(f"  escopo:    {escopo} — {ESCOPOS[escopo]}")
        self.stdout.write(f"  tabelas:   {len(principais)} detalhadas + {len(pontas)} catálogos como ponta")
        self.stdout.write(f"  relações:  {len(set(relacoes))}")
