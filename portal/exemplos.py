"""
Gera o arquivo de exemplo (CSV, XLSX ou SQL) de cada tabela, a partir de `Tabela.exemplo_valores`
(portal/tabelas.py) — o mesmo texto é usado tanto pro preview na tela de upload quanto pro
download. Os valores são ilustrativos (inclusive os IDs) — o objetivo é mostrar o FORMATO
esperado, não ser um dado real pronto pra usar sem editar.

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


def valor_exemplo(tabela, coluna, mapa=None):
    if coluna in tabela.exemplo_valores:
        return tabela.exemplo_valores[coluna]
    mapa = mapa if mapa is not None else _mapa_campos(tabela)
    return _valor_derivado(mapa.get(coluna))


def colunas_csv(tabela):
    return [tabela.model._meta.get_field(c).attname for c in tabela.campos_form]


def linha_exemplo(tabela):
    mapa = _mapa_campos(tabela)
    valores = []
    for attname in colunas_csv(tabela):
        valor = valor_exemplo(tabela, attname, mapa)
        valores.append('' if valor is None else str(valor))
    return valores


def gerar_exemplo_csv(tabela):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(colunas_csv(tabela))
    writer.writerow(linha_exemplo(tabela))
    return buffer.getvalue()


def gerar_exemplo_xlsx(tabela):
    """Mesma planilha do CSV, em .xlsx — as ATIs vivem em Excel e o plano de trabalho chega
    nesse formato. Devolve os bytes do arquivo."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = tabela.slug[:31]
    ws.append(colunas_csv(tabela))
    ws.append(linha_exemplo(tabela))
    for celula in ws[1]:
        celula.font = openpyxl.styles.Font(bold=True)
        largura = max(12, min(38, len(str(celula.value or '')) + 4))
        ws.column_dimensions[celula.column_letter].width = largura
    ws.freeze_panes = 'A2'
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def gerar_exemplo_sql(tabela, inst_id=None):
    """`inst_id`: id da instituição logada. Passando, o exemplo já sai com o id real da ATI, que é
    o valor que ela de fato precisa usar — sem isso vira um placeholder que ela teria que trocar."""
    mapa = _mapa_campos(tabela)
    colunas = ['id'] + colunas_csv(tabela) + (['instituicao_id'] if tabela.tem_instituicao_direta else [])
    valores_fmt = []
    for coluna in colunas:
        if coluna == 'instituicao_id' and inst_id is not None:
            valores_fmt.append(str(inst_id))
            continue
        valor = valor_exemplo(tabela, coluna, mapa)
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
        f'-- Os IDs (id, instituicao_id, e qualquer coluna _id) são só ilustrativos — troque pelos\n'
        f'-- IDs verdadeiros da sua instituição (consulte as telas do portal, ou o espelho do banco).\n'
        f'-- Só é aceito um comando de inserção de dado por arquivo — nada além disso é permitido.\n\n'
    )
    linha_sql = (
        f'INSERT INTO monitoramento_ati_2025_2027.{tabela.tabela_sql} ({",".join(todas_colunas)}) VALUES\n'
        f'\t ({",".join(todos_valores)});\n'
    )
    return cabecalho + linha_sql
