# Achados 1 e 2 da auditoria de campos de 25/08/2026 (explicação/auditoria-campos-redundantes.md).
#
# 1) `classificacao_indicador` era um `IntegerField` com o significado escrito só num comentário
#    de banco — `0 - processo 1 - resultado` — e duplicado em `ati_camf.indicador_padrao` e
#    `ati_orc.indicador`. Sem `choices`, sem catálogo: nada impedia gravar `7`, e quem abrisse a
#    tabela via uma coluna de inteiros sem significado. Vira catálogo, como os outros.
#
# 2) `evento.indica_cancelado` era um booleano rotulado "Cancelada / Arquivada" — dois estados
#    diferentes no mesmo campo. Vira o catálogo `situacao_evento` (na migration 0002 do app
#    `camf`, que depende desta).
#
# ORDEM IMPORTA AQUI. `ati_camf_indicador_padrao` tem 3 linhas com os valores antigos (0, 0, 1).
# Por isso a sequência é: criar os catálogos -> popular -> remapear os inteiros -> só então
# transformar a coluna em chave estrangeira. Fazer o `AlterField` antes deixaria um `0` apontando
# para um id que não existe.

import django.db.models.deletion
from django.db import migrations, models

CLASSIFICACAO_INDICADOR = [(1, 'Processo'), (2, 'Resultado')]

# Prevista/Realizada descrevem o que o booleano não dizia; Cancelada e Arquivada eram o mesmo `1`.
SITUACAO_EVENTO = [(1, 'Prevista'), (2, 'Realizada'), (3, 'Cancelada'), (4, 'Arquivada')]

# valor inteiro antigo -> id do catálogo novo
DE_PARA = {0: 1, 1: 2}


def popular_e_remapear(apps, schema_editor):
    ClassificacaoIndicador = apps.get_model('ati_camf', 'classificacao_indicador')
    SituacaoEvento = apps.get_model('ati_camf', 'situacao_evento')
    for pk, nome in CLASSIFICACAO_INDICADOR:
        ClassificacaoIndicador.objects.update_or_create(id=pk, defaults={'nome': nome})
    for pk, nome in SITUACAO_EVENTO:
        SituacaoEvento.objects.update_or_create(id=pk, defaults={'nome': nome})

    # A coluna ainda é inteiro aqui — por isso o UPDATE é em SQL, e não pelo ORM.
    #
    # UM `CASE` SÓ, de propósito. Com dois UPDATEs em sequência (0->1, depois 1->2) as linhas que
    # eram 0 virariam 1 no primeiro e 2 no segundo: todo mundo terminaria como "Resultado".
    # O `ELSE` cobre qualquer valor fora do de/para — o `7` que nada impedia de existir — que
    # senão viraria uma FK apontando para um id inexistente.
    with schema_editor.connection.cursor() as c:
        c.execute(_case_sql(DE_PARA, padrao=1))


def _case_sql(mapa, padrao):
    quando = ' '.join(f'WHEN {de} THEN {para}' for de, para in mapa.items())
    return ('UPDATE ati_camf_indicador_padrao SET classificacao_indicador = '
            f'CASE classificacao_indicador {quando} ELSE {padrao} END')


def desremapear(apps, schema_editor):
    """Volta os ids para os inteiros antigos, para o `migrate` reverso não deixar lixo."""
    inverso = {v: k for k, v in DE_PARA.items()}
    with schema_editor.connection.cursor() as c:
        c.execute(_case_sql(inverso, padrao=0))


class Migration(migrations.Migration):

    dependencies = [
        ('ati_camf', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='classificacao_indicador',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('nome', models.CharField(max_length=50, unique=True, verbose_name='Nome')),
                ('dt_criacao', models.DateTimeField(auto_now_add=True)),
                ('dt_atualizacao', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Indicadores - Classificação',
                'verbose_name_plural': 'Indicadores - Classificações',
                'ordering': ['id'],
                'managed': True,
            },
        ),
        migrations.CreateModel(
            name='situacao_evento',
            fields=[
                ('id', models.AutoField(primary_key=True, serialize=False)),
                ('nome', models.CharField(max_length=50, unique=True, verbose_name='Nome')),
                ('dt_criacao', models.DateTimeField(auto_now_add=True)),
                ('dt_atualizacao', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Eventos - Situação',
                'verbose_name_plural': 'Eventos - Situações',
                'ordering': ['id'],
                'managed': True,
            },
        ),
        migrations.RunPython(popular_e_remapear, desremapear),
        migrations.AlterField(
            model_name='indicador_padrao',
            name='classificacao_indicador',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                    to='ati_camf.classificacao_indicador',
                                    verbose_name='Classificação'),
        ),
    ]
