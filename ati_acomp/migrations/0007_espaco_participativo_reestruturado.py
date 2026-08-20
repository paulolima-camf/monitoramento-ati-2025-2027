# Reestruturação do espaço participativo — decisões P7 a P14 da reunião de 13/08, implementadas
# em 2026-08-14. Escrita à mão porque o autodetector do Django pede um default interativo pros
# campos não-nulos novos (dt_inicio/dt_fim); a tabela está VAZIA no banco local (0 linhas
# conferidas antes de rodar), então não há linha pra preencher e um default fake só sujaria o
# schema.
#
# O que muda:
#   - `dt_hora` (um instante) → `dt_inicio` + `dt_fim`, ambos com data E hora (P9)
#   - sai a FK única `comunidade`; entra a tabela espaco_participativo_comunidade com nº de
#     pessoas por comunidade (P7)
#   - entram `municipio`, `encaminhamentos`, `demandas`, `origem_demanda`, todos texto (P10)
#   - entram espaco_participativo_atividade (M:N de atividades secundárias, P8) e
#     espaco_participativo_profissional (função + quantidade, P11)
#   - `atividade` continua obrigatória e passa a ser explicitamente a atividade PRINCIPAL (P12)

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('ati_acomp', '0006_timesheet_sem_produto_padrao'),
        ('ati_orc', '0007_atividade_sem_anexo_categoria_padrao'),
        ('camf', '0006_comunidade_catalogo_reutilizavel'),
    ]

    operations = [
        # ---------------------------------------------------------------- P9: dt_hora → início/fim
        migrations.RemoveField(
            model_name='espaco_participativo',
            name='dt_hora',
        ),
        migrations.AddField(
            model_name='espaco_participativo',
            name='dt_inicio',
            field=models.DateTimeField(verbose_name='Início (data e hora)'),
        ),
        migrations.AddField(
            model_name='espaco_participativo',
            name='dt_fim',
            field=models.DateTimeField(verbose_name='Fim (data e hora)'),
        ),

        # ---------------------------------------------------------- P7: comunidade vira tabela
        migrations.RemoveField(
            model_name='espaco_participativo',
            name='comunidade',
        ),

        # ----------------------------------------------------------------- P10: campos de texto
        migrations.AddField(
            model_name='espaco_participativo',
            name='municipio',
            field=models.CharField(
                blank=True, null=True, max_length=200, verbose_name='Município',
                db_comment='Texto livre — a planilha traz múltiplos municípios na mesma célula ("Paraopeba, Caetanópolis"). Preenchido em 73% das linhas.',
            ),
        ),
        migrations.AddField(
            model_name='espaco_participativo',
            name='encaminhamentos',
            field=models.TextField(
                blank=True, null=True, verbose_name='Encaminhamentos',
                db_comment='O que ficou decidido. A Bárbara distinguiu explicitamente de "pauta" na reunião de 13/08. Preenchido em 89% das linhas da planilha.',
            ),
        ),
        migrations.AddField(
            model_name='espaco_participativo',
            name='demandas',
            field=models.TextField(
                blank=True, null=True, verbose_name='Demandas',
                db_comment='Demanda específica levantada no espaço. 91% preenchido.',
            ),
        ),
        migrations.AddField(
            model_name='espaco_participativo',
            name='origem_demanda',
            field=models.TextField(
                blank=True, null=True, verbose_name='Origem da demanda',
                db_comment='Texto por ora (P10). Ex.: "Demanda de Atingidos", "Demanda de Outros Atores". 100% preenchido — vira catálogo depois, se os valores se mostrarem estáveis.',
            ),
        ),

        # ------------------------------------------------- P12: atividade é a PRINCIPAL, obrigatória
        migrations.AlterField(
            model_name='espaco_participativo',
            name='atividade',
            field=models.ForeignKey(
                db_comment='Obrigatória desde 2026-08-14 (decisão P12). É a atividade PRINCIPAL do espaço — as secundárias ficam em espaco_participativo_atividade. A meta sai daqui por atividade→meta; não existe FK direta pra meta, de propósito (duplicaria e poderia divergir).',
                on_delete=django.db.models.deletion.PROTECT,
                to='ati_orc.atividade', verbose_name='Atividade principal',
            ),
        ),
        migrations.AlterModelOptions(
            name='espaco_participativo',
            options={'ordering': ['-dt_inicio'], 'verbose_name': 'Espaço participativo', 'verbose_name_plural': 'Espaços participativos'},
        ),

        # ------------------------------------------------------------------- as três tabelas novas
        migrations.CreateModel(
            name='espaco_participativo_comunidade',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('num_pessoas', models.IntegerField(
                    verbose_name='Número de pessoas',
                    db_comment='Quantas pessoas desta comunidade participaram deste espaço.',
                )),
                ('dt_criacao', models.DateTimeField(auto_now_add=True)),
                ('dt_atualizacao', models.DateTimeField(auto_now=True)),
                ('comunidade', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='camf.comunidade', verbose_name='Comunidade')),
                ('espaco_participativo', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='ati_acomp.espaco_participativo', verbose_name='Espaço participativo')),
            ],
            options={
                'verbose_name': 'Espaço participativo - Comunidade',
                'verbose_name_plural': 'Espaços participativos - Comunidades',
                'ordering': ['espaco_participativo', 'comunidade'],
                'unique_together': {('espaco_participativo', 'comunidade')},
            },
        ),
        migrations.CreateModel(
            name='espaco_participativo_atividade',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('dt_criacao', models.DateTimeField(auto_now_add=True)),
                ('dt_atualizacao', models.DateTimeField(auto_now=True)),
                ('atividade', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='ati_orc.atividade', verbose_name='Atividade')),
                ('espaco_participativo', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='ati_acomp.espaco_participativo', verbose_name='Espaço participativo')),
            ],
            options={
                'verbose_name': 'Espaço participativo - Atividade',
                'verbose_name_plural': 'Espaços participativos - Atividades',
                'ordering': ['espaco_participativo', 'atividade'],
                'unique_together': {('espaco_participativo', 'atividade')},
            },
        ),
        migrations.CreateModel(
            name='espaco_participativo_profissional',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('funcao', models.CharField(max_length=100, verbose_name='Função')),
                ('quantidade', models.IntegerField(verbose_name='Quantidade')),
                ('dt_criacao', models.DateTimeField(auto_now_add=True)),
                ('dt_atualizacao', models.DateTimeField(auto_now=True)),
                ('espaco_participativo', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='ati_acomp.espaco_participativo', verbose_name='Espaço participativo')),
            ],
            options={
                'verbose_name': 'Espaço participativo - Profissional',
                'verbose_name_plural': 'Espaços participativos - Profissionais',
                'ordering': ['espaco_participativo', 'funcao'],
                'unique_together': {('espaco_participativo', 'funcao')},
            },
        ),
    ]
