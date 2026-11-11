# -*- coding: utf-8 -*-
"""Popula `camf.meta_prazo` — o catálogo de datas de entrega previstas por meta.

FONTE (nada aqui foi inventado)
-------------------------------
Transcrito de `CATALOGO_DATAS_POR_GRUPO_` em `MONITORAMENTO_CATALOGO_DATAS.gs` (Google Apps Script
do João), lido em 30/09/2026. Mesmo padrão do `seed_monitoramento_catalogo`, que já transcreveu
outro `.gs` para constantes Python. As entradas comentadas no `.gs` (ex.: Meta 5 entregas 1–6, já
cumpridas) NÃO entram aqui, de propósito — só as ativas.

Cada entrada é (codigo_meta, n_entrega, data_prevista). `data_prevista=None` = prazo relativo
("sob demanda", "10 dias após o ciclo"): a entrega existe, mas sem data fixa.

O grupo do `.gs` (PADRAO / R1R2) casa com `meta_padrao_monitoramento.grupo_plano_trabalho`
('padrao' / 'r1r2'); o código casa com `meta_padrao_monitoramento.codigo`. Códigos sem
correspondência são reportados, não gravados em silêncio.

Idempotente: `update_or_create` por (meta_padrao, n_entrega). Rode quantas vezes quiser.

Uso:
    python manage.py seed_catalogo_datas
    python manage.py seed_catalogo_datas --dry-run
"""
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from camf.models import meta_padrao_monitoramento, meta_prazo


def d(iso):
    """'2026-06-30' -> date; '' ou None -> None (prazo relativo, sem data fixa)."""
    if not iso:
        return None
    a, m, dia = iso.split('-')
    return date(int(a), int(m), int(dia))


# (codigo_meta, n_entrega, data_prevista)
CATALOGO = {
    'padrao': [
        ('1', 1, '2025-08-30'),
        ('2', 1, '2025-12-31'), ('2', 2, '2026-04-30'),
        ('3', 1, '2025-12-31'), ('3', 2, '2026-04-30'),
        ('4', 1, '2025-12-31'), ('4', 2, '2026-06-30'), ('4', 3, '2026-12-31'), ('4', 4, '2027-05-30'),
        # Meta 5 — mensal; entregas 1–6 já cumpridas (comentadas no .gs). Ativas: 7–12.
        ('5', 7, '2026-04-30'), ('5', 8, '2026-05-31'), ('5', 9, '2026-06-30'),
        ('5', 10, '2026-07-31'), ('5', 11, '2026-08-31'), ('5', 12, '2026-09-30'),
        ('6', 1, '2025-08-30'), ('6', 2, '2026-06-30'), ('6', 3, '2026-12-31'),
        # Meta 7 — 2 entregas já realizadas, faltam 3 processos decisórios, próximo é 2 onda de projetos .
        ('7', 1, ''), ('7', 2, ''), ('7', 3, ''), ('7', 4, ''), ('7', 5, ''),
        ('8', 1, '2025-11-30'), ('8', 2, ''),
        ('9', 1, '2025-09-15'), ('9', 2, '2026-02-15'),
        # Meta 10 — entrega 4 sem data (Paulo, 11/11/2026): depois de concluída, segue sob demanda.
        ('10', 1, '2025-11-30'), ('10', 2, '2026-03-31'), ('10', 3, '2026-10-30'), ('10', 4, ''),
        ('11', 1, ''),
        ('12', 1, ''),
        ('13', 1, '2025-08-30'),
        ('14', 1, '2026-11-30'),
        ('15', 1, '2025-11-30'),
        ('16', 1, ''), ('16', 2, ''), ('16', 3, ''), ('16', 4, ''),
        ('17', 1, ''),
        ('18', 1, '2026-02-27'), ('18', 2, '2026-05-30'), ('18', 3, '2026-08-29'),
        ('18', 4, '2026-11-29'), ('18', 5, '2027-02-27'), ('18', 6, '2027-06-01'),
        ('PI-1', 1, '2025-12-29'), ('PI-1', 2, '2026-03-31'), ('PI-1', 3, '2026-06-30'),
        ('PI-1', 4, '2026-09-30'), ('PI-1', 5, '2026-12-29'), ('PI-1', 6, '2027-03-31'), ('PI-1', 7, '2027-05-29'),
        ('PI-2', 1, '2025-12-29'), ('PI-2', 2, '2026-03-31'), ('PI-2', 3, '2026-06-30'),
        ('PI-2', 4, '2026-09-30'), ('PI-2', 5, '2026-12-29'), ('PI-2', 6, '2027-03-31'), ('PI-2', 7, '2027-05-29'),
        # PI-3 — mensal; entrega 1 sem data.
        ('PI-3', 1, ''), ('PI-3', 2, '2026-01-31'), ('PI-3', 3, '2026-02-28'), ('PI-3', 4, '2026-03-31'),
        ('PI-3', 5, '2026-04-30'), ('PI-3', 6, '2026-05-31'), ('PI-3', 7, '2026-06-30'),
        ('PI-3', 8, '2026-07-31'), ('PI-3', 9, '2026-08-31'), ('PI-3', 10, '2026-09-30'),
        ('PI-4', 1, '2026-02-27'), ('PI-4', 2, '2026-05-30'), ('PI-4', 3, '2026-08-29'),
        ('PI-4', 4, '2026-11-29'), ('PI-4', 5, '2027-02-27'), ('PI-4', 6, '2027-06-01'),
        ('PI-5', 1, '2025-12-29'), ('PI-5', 2, '2026-03-31'), ('PI-5', 3, '2026-06-30'),
        ('PI-5', 4, '2026-09-30'), ('PI-5', 5, '2026-12-29'), ('PI-5', 6, '2027-03-31'), ('PI-5', 7, '2027-05-29'),
        ('PI-6', 1, '2025-12-29'), ('PI-6', 2, '2026-06-30'), ('PI-6', 3, '2026-12-29'), ('PI-6', 4, '2027-04-30'),
    ],
    'r1r2': [
        ('1', 1, '2026-08-31'), ('1', 2, '2026-12-30'),
        ('2', 1, '2026-08-31'), ('2', 2, '2026-12-30'),
        ('3', 1, '2026-06-30'), ('3', 2, '2026-12-31'), ('3', 3, '2027-05-30'),
        # Meta 4 — mensal, a partir de maio/2026.
        ('4', 1, '2026-05-31'), ('4', 2, '2026-06-30'), ('4', 3, '2026-07-31'),
        ('4', 4, '2026-08-31'), ('4', 5, '2026-09-30'), ('4', 6, '2026-10-31'),
        ('5', 1, '2026-07-31'), ('5', 2, '2026-12-31'),
        ('6', 1, '2026-06-30'), ('6', 2, '2026-12-31'),
        ('7', 1, ''),
        ('8', 1, ''),
        ('9', 1, '2026-09-30'), ('9', 2, '2027-04-30'),
        ('10', 1, '2026-07-31'), ('10', 2, '2026-10-30'),
        ('11', 1, '2026-08-31'),
        ('12', 1, ''),
        ('13', 1, ''),
        ('14', 1, ''),
        ('15', 1, '2026-09-29'), ('15', 2, '2026-12-30'), ('15', 3, '2027-04-01'),
        ('15', 4, '2027-06-29'), ('15', 5, '2027-09-29'), ('15', 6, '2027-11-29'),
        ('16', 1, '2026-11-30'),
        ('PI-1', 1, '2026-06-30'), ('PI-1', 2, '2026-09-30'), ('PI-1', 3, '2026-12-29'),
        ('PI-1', 4, '2027-03-31'), ('PI-1', 5, '2027-06-30'),
        ('PI-2', 1, '2026-06-30'), ('PI-2', 2, '2026-09-30'), ('PI-2', 3, '2026-12-29'),
        ('PI-2', 4, '2027-03-31'), ('PI-2', 5, '2027-06-30'),
        # PI-3 — mensal, a partir de maio/2026.
        ('PI-3', 1, '2026-05-31'), ('PI-3', 2, '2026-06-30'), ('PI-3', 3, '2026-07-31'),
        ('PI-3', 4, '2026-08-31'), ('PI-3', 5, '2026-09-30'), ('PI-3', 6, '2026-10-31'),
        ('PI-4', 1, '2026-09-29'), ('PI-4', 2, '2026-12-30'), ('PI-4', 3, '2027-04-01'),
        ('PI-4', 4, '2027-06-29'), ('PI-4', 5, '2027-09-29'), ('PI-4', 6, '2027-11-29'),
        ('PI-5', 1, '2026-06-30'), ('PI-5', 2, '2026-09-30'), ('PI-5', 3, '2026-12-29'),
        ('PI-5', 4, '2027-03-31'), ('PI-5', 5, '2027-06-30'),
        ('PI-6', 1, '2026-06-30'), ('PI-6', 2, '2026-12-29'), ('PI-6', 3, '2027-06-30'),
    ],
}


class Command(BaseCommand):
    help = 'Popula meta_prazo (catálogo de datas de entrega) a partir do GAS. Idempotente.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Mostra o que faria e não grava.')

    def handle(self, *args, **opts):
        # {(grupo, codigo) -> meta_padrao} para casar sem uma consulta por linha.
        indice = {(m.grupo_plano_trabalho, m.codigo): m
                  for m in meta_padrao_monitoramento.objects.all()}

        criados = atualizados = 0
        sem_correspondencia = []
        try:
            with transaction.atomic():
                for grupo, entradas in CATALOGO.items():
                    for codigo, n_entrega, iso in entradas:
                        meta = indice.get((grupo, codigo))
                        if meta is None:
                            sem_correspondencia.append(f'{grupo}/{codigo}')
                            continue
                        _, criado = meta_prazo.objects.update_or_create(
                            meta_padrao_monitoramento=meta, n_entrega=n_entrega,
                            defaults={'data_prevista': d(iso)})
                        criados += criado
                        atualizados += (not criado)
                if opts['dry_run']:
                    transaction.set_rollback(True)
        except Exception as e:
            raise

        if sem_correspondencia:
            self.stdout.write(self.style.WARNING(
                'Sem meta padrão correspondente (não gravadas): ' + ', '.join(sem_correspondencia)))
        total = meta_prazo.objects.count()
        prefixo = '[dry-run] ' if opts['dry_run'] else ''
        self.stdout.write(self.style.SUCCESS(
            f'{prefixo}{criados} criadas, {atualizados} atualizadas. '
            f'Total no banco: {"(não gravado)" if opts["dry_run"] else total}.'))
