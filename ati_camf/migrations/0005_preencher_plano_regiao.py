# -*- coding: utf-8 -*-
"""Preenche `plano.regiao` nas linhas que já existiam.

A coluna nasceu nula (migration 0004). Aqui ela é preenchida sem adivinhação, por duas regras, na
ordem:

1. **A ATI atende uma única região** (NACAB=R3, IBGP=R1, ADAI=R2) → é essa, sem ambiguidade. A
   fonte é `instituicao_regiao`, que é o vínculo com vigência, não texto.
2. **A ATI atende mais de uma** (só o Guaicuy, R4 e R5) → o código da região aparece entre
   parênteses no nome do plano: `Anexo I.1 - Guaicuy (R4) 2025-2027`. Casa `(R4)` com
   `regiao.codigo`.

Plano que não resolver por nenhuma das duas fica **nulo de propósito** — nulo é visivelmente
"falta preencher", e chute em coluna de região desloca orçamento e despesa para a região errada.
O `verificar_plano_regiao` lista o que ficou pendente.

REVERSÃO: volta tudo a nulo. Não há informação a perder — ela é derivável pelas duas regras acima.
"""
import re

from django.db import migrations

PADRAO_CODIGO = re.compile(r'\((R\d)\)')


def preencher(apps, schema_editor):
    plano = apps.get_model('ati_camf', 'plano')
    instituicao_regiao = apps.get_model('ati_camf', 'instituicao_regiao')
    regiao = apps.get_model('ati_camf', 'regiao')

    por_codigo = {r.codigo: r.id for r in regiao.objects.all()}

    for p in plano.objects.all():
        regioes = list(instituicao_regiao.objects
                       .filter(instituicao_id=p.instituicao_id, dt_fim__isnull=True)
                       .values_list('regiao_id', flat=True).distinct())

        if len(regioes) == 1:
            p.regiao_id = regioes[0]
        else:
            achado = PADRAO_CODIGO.search(p.nome or '')
            candidata = por_codigo.get(achado.group(1)) if achado else None
            # só aceita se a região do nome for de fato uma das que a instituição atende
            p.regiao_id = candidata if candidata in regioes else None

        p.save(update_fields=['regiao'])


def desfazer(apps, schema_editor):
    apps.get_model('ati_camf', 'plano').objects.update(regiao=None)


class Migration(migrations.Migration):

    dependencies = [('ati_camf', '0004_plano_regiao')]

    operations = [migrations.RunPython(preencher, desfazer)]
