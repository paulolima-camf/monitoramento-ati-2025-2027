"""
Validação de segurança pra upload de script SQL, CSV e XLSX das ATIs (Decisão 4, demandas.md —
as 6 tabelas que elas mandam por script hoje; a Fase 2 acrescentou as tabelas de orçamento de
`ati_orc`, ver portal/tabelas.py).

Princípio central: **o texto SQL enviado nunca é executado contra o banco.** Extraímos só os
valores literais dos `INSERT INTO ... VALUES (...), (...);` com um parser conservador (rejeita
tudo que não reconhece com confiança) e usamos o Django ORM (`Model(**kwargs)` + `full_clean()` +
`save()`) pra gravar — isso evita por completo o risco de injeção de SQL via upload, porque o
texto do arquivo nunca chega a virar comando executado no banco.

Camadas de proteção, nessa ordem:
1. `checar_comandos_perigosos` — bloqueia o arquivo inteiro se aparecer qualquer palavra-chave de
   comando destrutivo/administrativo em qualquer lugar do texto (DELETE, DROP, UPDATE, TRUNCATE,
   ALTER, CREATE, GRANT, REVOKE, EXEC etc.) — mesmo dentro de comentário, por precaução.
2. `sqlparse` classifica cada instrução do arquivo; só aceitamos instruções do tipo INSERT.
3. `extrair_linhas_insert` faz o parsing conservador de tabela/colunas/valores — qualquer coisa
   que não reconheça com segurança vira erro, não uma tentativa de adivinhar.
4. Quem chama esse módulo (`portal/views.py`) ainda faz: checagem de que toda FK referenciada
   pertence à instituição do usuário logado, checagem de ID duplicado, e valida cada linha com
   `full_clean()` (que já bloqueia duplicidade de `unique_together`, tipo de dado errado etc.)
   antes de gravar qualquer coisa — tudo dentro de uma transação (tudo ou nada).
"""

import csv
import datetime
import decimal
import io
import os
import re
import zipfile

import openpyxl
import sqlparse

COMANDOS_PERIGOSOS = [
    'DELETE', 'DROP', 'UPDATE', 'TRUNCATE', 'ALTER', 'CREATE', 'GRANT', 'REVOKE',
    'EXEC', 'EXECUTE', 'CALL', 'RENAME', 'REPLACE', 'MERGE', 'LOCK', 'UNLOCK',
    'SET', 'LOAD_FILE', 'OUTFILE', 'DUMPFILE', 'INFORMATION_SCHEMA', 'XP_CMDSHELL',
]
_RE_COMANDO_PERIGOSO = re.compile(r'\b(' + '|'.join(COMANDOS_PERIGOSOS) + r')\b', re.IGNORECASE)

_RE_INSERT = re.compile(
    r'INSERT\s+INTO\s+(?P<tabela>[`"\[\]\w.]+)\s*\((?P<colunas>[^)]+)\)\s*VALUES\s*(?P<valores>.+)$',
    re.IGNORECASE | re.DOTALL,
)

_AGORA = object()  # sentinela pra NOW() — coluna ignorada (dt_criacao/dt_atualizacao são auto_now)


def checar_comandos_perigosos(texto):
    """Retorna lista de erros (vazia se ok). Bloqueia o arquivo inteiro na primeira ocorrência de
    palavra-chave perigosa, em qualquer lugar do texto (defesa extra, além da checagem por tipo
    de instrução em extrair_linhas_insert)."""
    erros = []
    achados = sorted(set(m.group(1).upper() for m in _RE_COMANDO_PERIGOSO.finditer(texto)))
    if achados:
        erros.append(
            'Arquivo rejeitado — contém comando(s) não permitido(s): ' + ', '.join(achados) + '. '
            'Só é aceito INSERT. Se algum desses termos aparece só num nome de coluna ou texto '
            'legítimo, avise a CAMF pra ajustarmos a checagem.'
        )
    return erros


def _dividir_nivel_superior(texto, separador=','):
    """Divide `texto` pelo separador, mas só fora de aspas simples e fora de parênteses —
    respeita string com aspas escapadas ('' ou \\') e chamadas de função tipo NOW()."""
    partes = []
    atual = []
    profundidade = 0
    dentro_aspas = False
    i = 0
    n = len(texto)
    while i < n:
        c = texto[i]
        if dentro_aspas:
            if c == "'" and i + 1 < n and texto[i + 1] == "'":
                atual.append("''")
                i += 2
                continue
            if c == '\\' and i + 1 < n and texto[i + 1] == "'":
                atual.append("\\'")
                i += 2
                continue
            if c == "'":
                dentro_aspas = False
            atual.append(c)
            i += 1
            continue
        if c == "'":
            dentro_aspas = True
            atual.append(c)
            i += 1
            continue
        if c == '(':
            profundidade += 1
            atual.append(c)
            i += 1
            continue
        if c == ')':
            profundidade -= 1
            atual.append(c)
            i += 1
            continue
        if c == separador and profundidade == 0:
            partes.append(''.join(atual))
            atual = []
            i += 1
            continue
        atual.append(c)
        i += 1
    if dentro_aspas:
        raise ValueError('aspas simples não fechadas — arquivo malformado')
    if profundidade != 0:
        raise ValueError('parênteses não balanceados — arquivo malformado')
    ultimo = ''.join(atual).strip()
    if ultimo:
        partes.append(ultimo)
    return partes


def _extrair_tuplas(texto_values):
    """De 'VALUES (a,b),(c,d);' (já sem o VALUES) extrai ['(a,b)', '(c,d)'] respeitando aspas."""
    texto_values = texto_values.strip()
    if texto_values.endswith(';'):
        texto_values = texto_values[:-1].strip()
    tuplas_brutas = _dividir_nivel_superior(texto_values, separador=',')
    # _dividir_nivel_superior separa por vírgula de nível 0, mas tuplas adjacentes "(a),(b)" têm
    # vírgula de nível 0 entre elas também — então o resultado já vem cada elemento como "(a,b)"
    # inteiro, desde que abramos/fechemos parêntese corretamente. Reagrupamos por segurança:
    tuplas = []
    for bruta in tuplas_brutas:
        bruta = bruta.strip()
        if not (bruta.startswith('(') and bruta.endswith(')')):
            raise ValueError(f'valor fora de uma tupla "(...)": {bruta[:60]!r}')
        tuplas.append(bruta[1:-1])
    return tuplas


def _converter_valor_bruto(bruto):
    bruto = bruto.strip()
    if bruto.upper() == 'NULL':
        return None
    if re.fullmatch(r'NOW\s*\(\s*\)', bruto, re.IGNORECASE):
        return _AGORA
    if len(bruto) >= 2 and bruto[0] == "'" and bruto[-1] == "'":
        interior = bruto[1:-1]
        return interior.replace("''", "'").replace("\\'", "'")
    if re.fullmatch(r'-?\d+(\.\d+)?', bruto):
        return bruto  # número cru (string) — quem chama converte pro tipo certo do campo Django
    raise ValueError(f'valor não reconhecido: {bruto[:60]!r} (só aceito número, texto entre aspas, NULL ou NOW())')


def extrair_linhas_insert(texto, tabela_sql_esperada):
    """Retorna (linhas: list[dict[coluna_sql, valor_python_ou_None_ou_AGORA]], erros: list[str]).
    `linhas` vem vazio se `erros` não for vazio — nunca use um sem checar o outro."""
    erros = checar_comandos_perigosos(texto)
    if erros:
        return [], erros

    try:
        statements = [s for s in sqlparse.parse(texto) if str(s).strip()]
    except Exception as e:
        return [], [f'Não consegui interpretar o arquivo como SQL: {e}']

    if not statements:
        return [], ['Arquivo vazio ou sem nenhuma instrução SQL reconhecível.']

    linhas = []
    for idx, stmt in enumerate(statements, start=1):
        tipo = stmt.get_type()
        if tipo != 'INSERT':
            trecho = str(stmt).strip()[:80]
            return [], [f'Instrução {idx} não é um INSERT (detectado: {tipo}) — só é aceito INSERT. Trecho: {trecho!r}']

        # remove comentários (-- ... e /* ... */) antes de casar o formato — um cabeçalho
        # comentado no início do arquivo não pode fazer a instrução válida ser rejeitada
        stmt_texto = sqlparse.format(str(stmt), strip_comments=True).strip()
        m = _RE_INSERT.match(stmt_texto)
        if not m:
            return [], [f'Instrução {idx} não bateu com o formato esperado de INSERT (INSERT INTO tabela (colunas) VALUES (...);). Confirme se é o script gerado pelo seu sistema.']

        tabela_bruta = m.group('tabela').strip('`"[]')
        nome_tabela = tabela_bruta.split('.')[-1].lower()
        if nome_tabela != tabela_sql_esperada.lower():
            return [], [
                f'Instrução {idx}: o script referencia a tabela "{nome_tabela}", mas esta página '
                f'é pra "{tabela_sql_esperada}". Confira se não é o arquivo errado.'
            ]

        colunas = [c.strip().strip('`"[]') for c in m.group('colunas').split(',')]
        if len(colunas) != len(set(c.lower() for c in colunas)):
            return [], [f'Instrução {idx}: coluna repetida na lista de colunas do INSERT.']

        try:
            tuplas = _extrair_tuplas(m.group('valores'))
        except ValueError as e:
            return [], [f'Instrução {idx}: {e}']

        for n_tupla, tupla_texto in enumerate(tuplas, start=1):
            try:
                valores_brutos = _dividir_nivel_superior(tupla_texto, separador=',')
                if len(valores_brutos) != len(colunas):
                    return [], [
                        f'Instrução {idx}, linha {n_tupla}: {len(valores_brutos)} valores pra '
                        f'{len(colunas)} colunas — não bate.'
                    ]
                valores = [_converter_valor_bruto(v) for v in valores_brutos]
            except ValueError as e:
                return [], [f'Instrução {idx}, linha {n_tupla}: {e}']
            linhas.append(dict(zip([c.lower() for c in colunas], valores)))

    if not linhas:
        return [], ['Nenhuma linha de dado encontrada no arquivo.']
    return linhas, []


AGORA = _AGORA


def extrair_linhas_csv(texto):
    """Retorna (linhas, erros). Cabeçalho precisa usar os mesmos nomes de coluna do banco (os
    mesmos que aparecem num INSERT — ex.: funcionario_id, ano, mes), documentado na própria tela
    de upload. Detecta separador (vírgula ou ponto-e-vírgula) pela primeira linha; célula vazia
    vira NULL."""
    texto = texto.lstrip('﻿')  # remove BOM do Excel, se vier
    primeira_linha = texto.splitlines()[0] if texto.splitlines() else ''
    separador = ';' if primeira_linha.count(';') > primeira_linha.count(',') else ','
    leitor = csv.DictReader(io.StringIO(texto), delimiter=separador)
    if not leitor.fieldnames:
        return [], ['Arquivo CSV vazio ou sem cabeçalho.']
    colunas = [c.strip().lower() for c in leitor.fieldnames]
    linhas = []
    for n, linha_bruta in enumerate(leitor, start=1):
        linha = {}
        for coluna_original, valor in linha_bruta.items():
            if coluna_original is None:
                return [], [f'Linha {n}: número de colunas não bate com o cabeçalho.']
            coluna = coluna_original.strip().lower()
            valor = (valor or '').strip()
            linha[coluna] = None if valor == '' else valor
        linhas.append(linha)
    if not linhas:
        return [], ['Nenhuma linha de dado encontrada no CSV (só o cabeçalho).']
    return linhas, []


def _normalizar_celula_xlsx(valor):
    """Converte o valor que o openpyxl devolve pro texto que o resto do pipeline espera.
    Datas viram ISO (o Excel guarda data como datetime, não como texto); número inteiro guardado
    como float (1234.0) volta a ser inteiro, senão `2026.0` viraria erro em campo de ano."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return '1' if valor else '0'
    if isinstance(valor, datetime.datetime):
        if valor.hour or valor.minute or valor.second:
            return valor.strftime('%Y-%m-%d %H:%M:%S')
        return valor.strftime('%Y-%m-%d')
    if isinstance(valor, datetime.date):
        return valor.isoformat()
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, (int, float, decimal.Decimal)):
        return str(valor)
    texto = str(valor).strip()
    return texto or None


def extrair_linhas_xlsx(conteudo, nome_aba=None):
    """Lê uma planilha do Excel (.xlsx) e devolve (linhas, erros), no mesmo formato do CSV.

    Mesmas regras do CSV: a primeira linha é o cabeçalho e precisa usar os nomes de coluna do
    banco (os mesmos que aparecem num INSERT — `funcionario_id`, `ano`, `mes`), célula vazia vira
    NULL, e linha inteiramente vazia é ignorada (o Excel costuma reportar centenas de linhas
    vazias depois do último dado preenchido).

    Nada aqui executa nada: openpyxl só lê valores de célula. Fórmulas não são calculadas — a
    planilha é aberta com `data_only=True`, então o que entra é o **último valor calculado e
    salvo** pelo Excel; célula de fórmula nunca salva pelo Excel chega como vazia, e isso é
    reportado como célula vazia, não adivinhado.
    """
    try:
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except Exception as e:
        return [], [f'Não consegui abrir o arquivo como planilha do Excel (.xlsx): {e}']
    try:
        if nome_aba and nome_aba in wb.sheetnames:
            ws = wb[nome_aba]
        else:
            ws = wb[wb.sheetnames[0]]
        linhas_brutas = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    if not linhas_brutas:
        return [], ['Planilha vazia — nenhuma linha encontrada.']

    cabecalho_bruto = linhas_brutas[0]
    colunas = []
    for celula in cabecalho_bruto:
        colunas.append(str(celula).strip().lower() if celula is not None else None)
    while colunas and colunas[-1] is None:
        colunas.pop()
    if not colunas:
        return [], ['A primeira linha da planilha (o cabeçalho) está vazia — ela precisa ter os '
                    'nomes das colunas.']
    if len(colunas) != len(set(colunas)):
        return [], ['Há nomes de coluna repetidos no cabeçalho da planilha.']

    linhas = []
    for numero, bruta in enumerate(linhas_brutas[1:], start=2):
        valores = [_normalizar_celula_xlsx(v) for v in bruta[:len(colunas)]]
        if all(v is None for v in valores):
            continue  # linha em branco no meio ou no fim da planilha — o Excel gera muitas
        # O openpyxl OMITE células vazias no FIM da linha: uma linha cujas últimas colunas estão em
        # branco vem mais curta que o cabeçalho, e sem este padding essas colunas sumiam do dict —
        # o que fazia o "vazio obrigatório → 0" do importador não agir nelas (elas nem chegavam
        # lá). Preenche o rabo que faltou com None para que TODA coluna do cabeçalho exista na linha.
        if len(valores) < len(colunas):
            valores += [None] * (len(colunas) - len(valores))
        extras = [v for v in bruta[len(colunas):] if _normalizar_celula_xlsx(v) is not None]
        if extras:
            return [], [f'Linha {numero} da planilha tem mais colunas preenchidas do que o '
                        f'cabeçalho declara ({len(colunas)}) — confira se não sobrou nada à direita.']
        linha = {}
        for coluna, valor in zip(colunas, valores):
            if coluna is None:
                continue
            linha[coluna] = valor
        linhas.append(linha)

    if not linhas:
        return [], ['Nenhuma linha de dado encontrada na planilha (só o cabeçalho).']
    return linhas, []


# Upload de .zip com várias evidências de uma vez (08/10/2026, pedido do Paulo — ver demandas.md).
# O .zip NUNCA é salvo nem extraído em disco: abrimos em memória, lemos cada entrada pra RAM, e
# cada arquivo interno vira uma evidência própria — a extensão de cada um ainda passa por
# `validar_arquivo_evidencia` (quem chama faz isso), então um .zip não é uma forma de burlar a
# lista de extensões aceitas.
LIMITE_ARQUIVOS_ZIP = 50
LIMITE_TOTAL_DESCOMPACTADO_ZIP = 200 * 1024 * 1024  # 200 MB somados, folga sobre o limite por arquivo


def extrair_arquivos_zip(bruto, tamanho_max_por_arquivo):
    """Abre um .zip em memória e devolve (lista de (nome, conteudo_bytes), erros). Tudo ou nada:
    se QUALQUER entrada falhar (caminho suspeito, zip bomb, exceder o limite por arquivo), a lista
    vem vazia e os erros explicam cada uma — mesmo padrão do CSV/XLSX acima. Pastas dentro do zip
    são ignoradas; não há limite de extensão aqui (quem chama valida cada arquivo depois)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(bruto))
    except zipfile.BadZipFile:
        return [], ['Não consegui abrir o arquivo como .zip — confira se não está corrompido.']

    infos = [i for i in zf.infolist() if not i.is_dir()]
    if not infos:
        zf.close()
        return [], ['O .zip está vazio.']
    if len(infos) > LIMITE_ARQUIVOS_ZIP:
        zf.close()
        return [], [f'O .zip tem {len(infos)} arquivos — o limite é {LIMITE_ARQUIVOS_ZIP} por envio.']
    if sum(i.file_size for i in infos) > LIMITE_TOTAL_DESCOMPACTADO_ZIP:
        zf.close()
        return [], ['O conteúdo descompactado do .zip passa de 200 MB no total — envie em lotes menores.']

    resultado, erros = [], []
    for info in infos:
        # zip slip: nunca confiar no caminho interno do zip pra decidir onde/como gravar.
        normalizado = os.path.normpath(info.filename)
        partes = normalizado.replace('\\', '/').split('/')
        if normalizado.startswith('..') or os.path.isabs(normalizado) or '..' in partes:
            erros.append(f'{info.filename}: caminho suspeito dentro do .zip — rejeitado por segurança.')
            continue
        if info.file_size > tamanho_max_por_arquivo:
            erros.append(f'{info.filename}: arquivo acima do limite permitido.')
            continue
        resultado.append((os.path.basename(normalizado), zf.read(info)))
    zf.close()

    if erros:
        return [], erros
    if not resultado:
        return [], ['Nenhum arquivo aproveitável dentro do .zip.']
    return resultado, []
