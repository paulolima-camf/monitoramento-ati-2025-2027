"""Meta 10 do grupo padrão (NACAB R3, Guaicuy R4/R5) — decisão do Paulo, 11/11/2026: tem
vencimentos (30/11/2025, 31/03/2026, 30/10/2026), mas depois de concluída continua podendo ser
preenchida sob demanda. Ganha a entrega 4 SEM data, o mesmo mecanismo da meta 8 ("mista"), e com
isso entra no destaque "Sob Demanda" do relatório mensal — só depois do mês da última entrega
datada (`catalogo_datas.sob_demanda_no_mes`). A meta 10 da R1/R2 é outra meta e não muda."""
from django.db import migrations


def aplicar(apps, schema_editor):
    meta_padrao_monitoramento = apps.get_model('camf', 'meta_padrao_monitoramento')
    meta_prazo = apps.get_model('camf', 'meta_prazo')
    meta = meta_padrao_monitoramento.objects.filter(codigo='10', grupo_plano_trabalho='padrao').first()
    if meta is None:  # banco sem catálogo (ex.: testes) — o seed já traz a entrega 4
        return
    meta_prazo.objects.get_or_create(meta_padrao_monitoramento=meta, n_entrega=4,
                                     defaults={'data_prevista': None})


def reverter(apps, schema_editor):
    meta_prazo = apps.get_model('camf', 'meta_prazo')
    meta_prazo.objects.filter(meta_padrao_monitoramento__codigo='10',
                              meta_padrao_monitoramento__grupo_plano_trabalho='padrao',
                              n_entrega=4, data_prevista__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('camf', '0044_campo_em_edicao'),
    ]

    operations = [
        migrations.RunPython(aplicar, reverter),
    ]
