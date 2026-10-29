# Nota da Pesquisa de Satisfação por MÊS do trimestre (pedido do João, 29/10/2026, como no mockup
# do Consolidado). A tabela estava vazia (o sistema ainda não foi liberado), então troca a chave
# de trimestre por mês sem precisar migrar dados.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ati_camf', '0006_delete_tipo_documento_conta_bancaria'),
        ('camf', '0041_nota_pesquisa_satisfacao'),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name='nota_pesquisa_satisfacao',
            unique_together=set(),
        ),
        migrations.RemoveField(
            model_name='nota_pesquisa_satisfacao',
            name='trimestre_label',
        ),
        migrations.AddField(
            model_name='nota_pesquisa_satisfacao',
            name='mes',
            field=models.CharField(db_comment='"AAAA-MM", um mês do trimestre — o mês da aba da planilha da pesquisa. O trimestre sai do calendário do grupo da região.', default='', max_length=7, verbose_name='Mês'),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='nota_pesquisa_satisfacao',
            name='respostas_validas',
            field=models.PositiveIntegerField(blank=True, db_comment='Só informativo, para a memória de cálculo do Consolidado.', null=True, verbose_name='Respostas válidas'),
        ),
        migrations.AlterField(
            model_name='nota_pesquisa_satisfacao',
            name='nota',
            field=models.DecimalField(blank=True, db_comment='Vazia = mês sem respostas: fica fora da média do trimestre.', decimal_places=2, max_digits=4, null=True, verbose_name='Nota da Pesquisa de Satisfação (0 a 10)'),
        ),
        migrations.AlterModelOptions(
            name='nota_pesquisa_satisfacao',
            options={'managed': True, 'ordering': ['regiao', 'mes', 'tipo_plano'], 'verbose_name': 'Monitoramento - Nota da Pesquisa de Satisfação', 'verbose_name_plural': 'Monitoramento - Notas da Pesquisa de Satisfação'},
        ),
        migrations.AlterUniqueTogether(
            name='nota_pesquisa_satisfacao',
            unique_together={('regiao', 'tipo_plano', 'mes')},
        ),
    ]
