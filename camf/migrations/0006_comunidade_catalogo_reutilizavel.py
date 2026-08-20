# Decisão P7 (reunião de 13/08, implementada em 2026-08-14): `comunidade` passa a ser um catálogo
# único e reutilizável da CAMF, em vez de um cadastro pendurado num plano específico.
#
# Duas mudanças, nesta ordem:
#   1. `plano` vira opcional — a mesma comunidade aparece no Anexo I.1, na Participação Informada
#      e agora também nos espaços participativos. Exigir um plano forçaria duplicar a linha.
#   2. A chave única vai de (plano, nome) para (nome, municipio). Obrigatório fazer junto: com
#      `plano` nulável, (plano, nome) deixaria de proteger — no MySQL dois NULL são distintos, e a
#      mesma comunidade sem plano poderia entrar infinitas vezes.
#
# A ordem importa: o unique_together antigo precisa cair ANTES do AlterField, senão o índice
# composto continua exigindo plano NOT NULL.

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('camf', '0005_remove_evento_atividade_padrao'),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name='comunidade',
            unique_together=set(),
        ),
        migrations.AlterField(
            model_name='comunidade',
            name='plano',
            field=models.ForeignKey(
                blank=True, null=True,
                db_comment='Passou a ser OPCIONAL em 2026-08-14 (decisão P7): comunidade é catálogo da CAMF, não pertence a um plano só — a mesma comunidade aparece no Anexo I.1 e na Participação Informada, e agora também nos espaços participativos. Continua preenchível pra quem quiser rastrear a origem do cadastro.',
                on_delete=django.db.models.deletion.PROTECT,
                to='ati_camf.plano', verbose_name='Plano',
            ),
        ),
        migrations.AlterUniqueTogether(
            name='comunidade',
            unique_together={('nome', 'municipio')},
        ),
        migrations.AlterModelOptions(
            name='comunidade',
            options={'ordering': ['municipio', 'nome'], 'verbose_name': 'Comunidade', 'verbose_name_plural': 'Comunidades'},
        ),
    ]
