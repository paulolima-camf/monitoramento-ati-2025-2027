"""
Gera o arquivo de exemplo (CSV, XLSX ou SQL) de cada tabela, a partir de `Tabela.exemplo_valores`
(portal/tabelas.py) — o mesmo texto é usado tanto pro preview na tela de upload quanto pro
download. Os valores de texto e número são ilustrativos — o objetivo é mostrar o FORMATO
esperado, não ser um dado real pronto pra usar sem editar.

Os **IDs, não**: `id` sai no bloco de milhão da ATI logada, e as FKs apontam para registros que
existem de verdade no banco dela. Antes eram números inventados (`9000001`, `1`), e o efeito era
que 9 das 13 tabelas não voltavam a subir quando a ATI baixava o exemplo e reenviava — as FKs
davam erro, e a ausência da coluna `id` fazia o registro nascer fora do bloco sem avisar ninguém.

Coluna que **não aparece** em `exemplo_valores` ganha um valor plausível derivado do tipo do
campo (decimal → `0.00`, inteiro → `0`, texto → vazio). Isso existe por causa de
`funcionario_custo`, que tem ~40 colunas de folha obrigatórias: listar todas à mão no registro só
geraria ruído, e deixá-las em branco produziria um exemplo que não roda. Coluna presente no
dicionário **com valor `None`** continua virando `NULL` de propósito (é o caso de
`funcionario.dt_demissao`) — a diferença entre "ausente" e "explicitamente nulo" é intencional.
"""

import csv
import io

from django.db import models as djm

from ati_camf.blocos import faixa as faixa_do_bloco


def _inst_unica(insts):
    """A instituição do usuário, quando ele enxerga exatamente uma. `None` para quem é da CAMF e
    vê todas — aí não há um bloco a usar."""
    if insts is None:
        return None
    return insts.first() if insts.count() == 1 else None


def _id_de_exemplo(model, insts):
    """O próximo id LIVRE dentro do bloco de milhão da ATI logada — 2000001 para a NACAB, ou o
    seguinte ao maior que ela já tem naquela tabela.

    O exemplo PRECISA trazer `id`. Sem ele o upload entra por auto-increment, o registro nasce
    fora do bloco da ATI, e nada acusa — dos dois defeitos, é o que falhava em silêncio.
    Procurar o próximo livre, em vez de devolver sempre o início do bloco, evita o outro extremo:
    baixar o exemplo depois de já ter carregado dado e receber "id duplicado".
    """
    limites = faixa_do_bloco(_inst_unica(insts))
    if limites is None:
        return 1
    inicio, fim = limites
    usado = (model.objects.filter(pk__gte=inicio, pk__lte=fim)
             .order_by('-pk').values_list('pk', flat=True).first())
    return usado + 1 if usado is not None else inicio


def _fk_de_exemplo(tabela, campo, insts):
    """Um id que EXISTE de verdade para a FK, em vez de um número inventado.

    O exemplo antigo usava `9000001` fixo, que não existe em banco nenhum: baixar e reenviar dava
    "meta (id=9000001) não existe". Agora, quando a tabela alvo é da própria ATI, pega o primeiro
    registro dela; quando é catálogo da CAMF, pega o primeiro do catálogo. Só cai no id do bloco
    quando a ATI ainda não criou nada — e aí o número está certo de qualquer forma, porque é o que
    ela vai usar quando criar.
    """
    resolver = tabela.fk_restritas.get(campo.name)
    if resolver is not None and insts is not None:
        alvo = resolver(insts).first()
        if alvo is not None:
            return alvo.pk
    alvo = campo.related_model.objects.first()
    if alvo is not None:
        return alvo.pk
    # Nada existe ainda nem no catálogo: devolve o id que a ATI vai usar quando criar o registro
    # pai — o começo do bloco DELA na tabela alvo, não na tabela que está sendo exportada.
    return _id_de_exemplo(campo.related_model, insts)


def fks_sem_opcao(tabela, insts):
    """Nomes das FKs obrigatórias que hoje não têm nenhum registro disponível para esta ATI.

    Enquanto a lista não estiver vazia, nenhum envio dessa tabela passa — e o motivo costuma
    estar fora do alcance da ATI (`conta_bancaria` é cadastrada pela CAMF). A tela de envio usa
    isso para avisar antes, em vez de deixar a pessoa descobrir pelo erro de validação.
    """
    faltando = []
    for campo in tabela.model._meta.fields:
        if not campo.is_relation or campo.null or campo.name == 'instituicao':
            continue
        resolver = tabela.fk_restritas.get(campo.name)
        qs = resolver(insts) if resolver and insts is not None else campo.related_model.objects.all()
        if not qs.exists():
            faltando.append(campo.name)
    return faltando


def _precisa_aspas(campo):
    if campo is None or campo.is_relation:
        return False
    return isinstance(campo, (djm.CharField, djm.TextField, djm.DateField, djm.DateTimeField))


def _mapa_campos(tabela):
    return {f.attname: f for f in tabela.model._meta.get_fields() if hasattr(f, 'attname')}


def _valor_derivado(campo):
    """Placeholder plausível pra coluna que o registro não menciona (ver docstring do módulo)."""
    if campo is None:
        return ''
    if campo.null:
        return None
    # FK obrigatória precisa de um número, senão o INSERT sai com um valor vazio (`,,`) e o script
    # que a ATI baixa não roda. Quem chama sobrepõe `instituicao_id` pelo id real da ATI logada.
    if campo.is_relation:
        return '1'
    if isinstance(campo, djm.DecimalField):
        return f'{0:.{campo.decimal_places}f}'
    if isinstance(campo, djm.BooleanField):
        return '0'
    if isinstance(campo, djm.IntegerField):
        return '0'
    return ''


def valor_exemplo(tabela, coluna, mapa=None, insts=None):
    mapa = mapa if mapa is not None else _mapa_campos(tabela)
    campo = mapa.get(coluna)
    # FK sempre resolvida contra o banco, mesmo quando o registro traz um valor: o número escrito
    # à mão em `exemplo_valores` é ilustrativo e não existe na base de quem baixa.
    if insts is not None and campo is not None and campo.is_relation and coluna != 'instituicao_id':
        return _fk_de_exemplo(tabela, campo, insts)
    if coluna in tabela.exemplo_valores:
        return tabela.exemplo_valores[coluna]
    return _valor_derivado(campo)


def colunas_csv(tabela):
    """`id` primeiro, sempre — ver `_id_de_exemplo`."""
    return ['id'] + [tabela.model._meta.get_field(c).attname for c in tabela.campos_form]


def linha_exemplo(tabela, insts=None):
    mapa = _mapa_campos(tabela)
    valores = []
    for attname in colunas_csv(tabela):
        if attname == 'id':
            valores.append(str(_id_de_exemplo(tabela.model, insts)))
            continue
        valor = valor_exemplo(tabela, attname, mapa, insts)
        valores.append('' if valor is None else str(valor))
    return valores


def gerar_exemplo_csv(tabela, insts=None):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(colunas_csv(tabela))
    writer.writerow(linha_exemplo(tabela, insts))
    return buffer.getvalue()


def gerar_exemplo_xlsx(tabela, insts=None):
    """Mesma planilha do CSV, em .xlsx — as ATIs vivem em Excel e o plano de trabalho chega
    nesse formato. Devolve os bytes do arquivo."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = tabela.slug[:31]
    ws.append(colunas_csv(tabela))
    ws.append(linha_exemplo(tabela, insts))
    for celula in ws[1]:
        celula.font = openpyxl.styles.Font(bold=True)
        largura = max(12, min(38, len(str(celula.value or '')) + 4))
        ws.column_dimensions[celula.column_letter].width = largura
    ws.freeze_panes = 'A2'
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def gerar_exemplo_sql(tabela, insts=None):
    """`insts`: as instituições do usuário logado. Com elas o exemplo sai com os ids REAIS —
    o da ATI, e FKs que existem de verdade —, em vez de números ilustrativos que ela teria que
    trocar (e que faziam o arquivo falhar se fosse reenviado como estava)."""
    mapa = _mapa_campos(tabela)
    # `colunas_csv` já começa com 'id'.
    colunas = colunas_csv(tabela) + (['instituicao_id'] if tabela.tem_instituicao_direta else [])
    inst = _inst_unica(insts)
    inst_id = inst.id if inst is not None else None
    valores_fmt = []
    for coluna in colunas:
        if coluna == 'instituicao_id' and inst_id is not None:
            valores_fmt.append(str(inst_id))
            continue
        if coluna == 'id':
            valores_fmt.append(str(_id_de_exemplo(tabela.model, insts)))
            continue
        valor = valor_exemplo(tabela, coluna, mapa, insts)
        if valor is None:
            valores_fmt.append('NULL')
            continue
        campo = mapa.get(coluna)
        if _precisa_aspas(campo):
            valores_fmt.append("'" + str(valor).replace("'", "''") + "'")
        else:
            valores_fmt.append(str(valor))
    todas_colunas = colunas + ['dt_criacao', 'dt_atualizacao']
    todos_valores = valores_fmt + ['NOW()', 'NOW()']
    cabecalho = (
        f'-- Exemplo de script pra "{tabela.nome}" — SUBSTITUA os valores de exemplo pelos reais.\n'
        f'-- O `id` sai no bloco de milhão da sua ATI e é o próximo livre HOJE — se você\n'
        f'-- inserir várias linhas, siga numerando a partir dele, sempre dentro do bloco.\n'
        f'-- As colunas _id apontam para registros que EXISTEM no banco; confira se são os certos.\n'
        f'-- Só é aceito um comando de inserção de dado por arquivo — nada além disso é permitido.\n\n'
    )
    linha_sql = (
        f'INSERT INTO monitoramento_ati_2025_2027.{tabela.tabela_sql} ({",".join(todas_colunas)}) VALUES\n'
        f'\t ({",".join(todos_valores)});\n'
    )
    return cabecalho + linha_sql
