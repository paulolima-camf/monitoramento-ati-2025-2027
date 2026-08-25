# Achado 4 da auditoria de 25/08/2026 (explicação/auditoria-campos-redundantes.md).
#
# `classificacao_atividade` e `classificacao_rh` descrevem o MESMO eixo — o que a atividade ou a
# pessoa faz — com granularidades diferentes:
#
#     classificacao_atividade (3)      classificacao_rh (5)
#     1 Fim                            1 Fim
#     2 Apoio                          2 Apoio
#     3 Gestão                         3 Gestão
#     —                                4 Apoio e fim
#     —                                5 Apoio e Gestão
#
# Isso apareceu na prática na conversa com a NACAB em 24/08: a atividade `MF00` é "Suporte às
# atividades finalísticas", que é exatamente **Apoio e fim** — valor que existia só do lado do RH.
# Sem ele, `MF00` tinha que ser classificada como "Apoio", que é aproximação.
#
# Esta migration acrescenta os dois valores que faltavam, com os MESMOS ids do catálogo de RH,
# para que os dois possam ser lidos lado a lado sem tabela de conversão.
#
# O que NÃO é feito aqui, de propósito: unificar os dois catálogos num só. Isso seria migration
# com remapeamento e depende de a CAMF confirmar que é mesmo o mesmo eixo — pergunta para a Josi,
# registrada no documento da auditoria.

from django.db import migrations

NOVOS = [(4, 'Apoio e fim'), (5, 'Apoio e Gestão')]


def acrescentar(apps, schema_editor):
    ClassificacaoAtividade = apps.get_model('ati_camf', 'classificacao_atividade')
    for pk, nome in NOVOS:
        ClassificacaoAtividade.objects.update_or_create(id=pk, defaults={'nome': nome})


def remover(apps, schema_editor):
    """Só remove o que ninguém estiver usando — `on_delete=PROTECT` recusaria de qualquer forma,
    mas aqui a reversão termina limpa em vez de estourar."""
    ClassificacaoAtividade = apps.get_model('ati_camf', 'classificacao_atividade')
    Atividade = apps.get_model('ati_orc', 'atividade')
    for pk, _ in NOVOS:
        if not Atividade.objects.filter(classificacao_atividade_id=pk).exists():
            ClassificacaoAtividade.objects.filter(id=pk).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('ati_camf', '0002_classificacao_indicador_situacao_evento_and_more'),
        ('ati_orc', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(acrescentar, remover),
    ]
