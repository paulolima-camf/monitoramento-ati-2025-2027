# -*- coding: utf-8 -*-
"""Troca o planejamento (`ati_orc`) de uma ATI pelo que está no dump que foi enviado a ela —
mesmos ids, mesmas linhas, nada a mais.

Pedido do Paulo (29/10/2026): o dado da NACAB em produção estava errado, e o certo é exatamente o
que foi mandado ao Rodrigo em `dumps/NACAB/2026-10-28_v2/`. *"A ideia é preservar todos os ids"* —
a NACAB tinha reclamado de um envio anterior em que os ids saíram renumerados em sequência.

    python manage.py carregar_dump_ati --arquivo <dump.sql> --ati NACAB      # simula: faz e desfaz
    python manage.py carregar_dump_ati --arquivo <dump.sql> --ati NACAB --aplicar

POR QUE NÃO `mysql < dump.sql`
------------------------------
O dump é feito para o banco da ATI: `INSERT IGNORE` e `FOREIGN_KEY_CHECKS=0`, para poder rodar
duas vezes sem erro. Em produção isso é o contrário do que se quer — uma linha que colidisse seria
pulada em silêncio, e uma FK quebrada passaria. Aqui cada INSERT vira `INSERT` comum, com FK
ligada: qualquer colisão ou referência inválida derruba tudo.

O QUE O COMANDO FAZ — numa transação só (limpar e carregar entram juntos, ou nada entra)
---------------------------------------------------------------------------------------
1. Lê do arquivo só a seção `DADO DE <ATI>` (o `gerar_dump_ati_com_dado` escreve esse marcador) e
   confere que o cabeçalho diz `Dump para: <ATI> (instituicao_id = N)`. Só aceita INSERT nas 8
   tabelas de `ati_orc` que o gerador exporta; qualquer outra tabela é recusada.
2. Confere os catálogos para os quais o dado aponta (rubrica, classificação, situação, região,
   plano...) contra as linhas desses mesmos catálogos no dump. Se o id 10 for uma rubrica no
   dump e outra no banco, aborta — a FK passaria, mas o dado ficaria errado.
3. Apaga o dado da ATI com a lógica do `limpar_dados_atis --incluir-meta-atividade` (a mesma que
   rodou em produção em 27/10). Vínculo da CAMF com atividade exige --apagar-vinculos-camf.
4. Insere, na ordem do dump.
5. Confere: em cada tabela, as linhas da ATI são exatamente as do dump — mesma quantidade e todos
   os ids dele —, todo id dentro do bloco da ATI (`ati_camf/blocos.py`).

Sem --aplicar tudo é desfeito no fim; a simulação prova que nada trava. Com --aplicar em produção
(DEBUG=False) também é preciso --forcar-em-producao. Faça backup antes.
"""

import hashlib
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from ati_camf.blocos import BLOCOS, faixa
from ati_camf.management.commands._guarda_producao import (
    argumento_forcar, exigir_ambiente_de_desenvolvimento,
)
from ati_camf.management.commands.limpar_dados_atis import Command as LimparDadosAtis
from ati_camf.models import instituicao

# Tabela → como achar as linhas DA ATI nela. Mesmo escopo do `gerar_dump_ati_com_dado`, então o
# que se confere aqui é o mesmo conjunto que o gerador exportou. Ordem = ordem de inserção.
ESCOPO = {
    'ati_orc_meta': ('plano_id', 'planos'),
    'ati_orc_atividade': ('plano_id', 'planos'),
    'ati_orc_orcamento_rubrica': ('plano_id', 'planos'),
    'ati_orc_orcamento_atividade': ('atividade_id', 'atividades'),
    'ati_orc_funcionario': ('instituicao_id', 'instituicao'),
    'ati_orc_funcionario_custo': ('funcionario_id', 'funcionarios'),
    'ati_orc_rateio_planejado': ('funcionario_id', 'funcionarios'),
    'ati_orc_planejamento_atividade': ('atividade_id', 'atividades'),
}

# Catálogos para os quais o dado aponta → colunas que precisam bater entre o dump e o banco.
# `plano` só pela identidade: o valor contratado é corrigido à mão em produção e pode divergir.
CATALOGOS = {
    'ati_camf_rubrica_padrao': ('nome',),
    'ati_camf_classificacao_atividade': ('nome',),
    'ati_camf_situacao_atividade': ('nome',),
    'ati_camf_classificacao_rh': ('nome',),
    'ati_camf_tipo_demissao': ('nome',),
    'ati_camf_regiao': ('codigo',),
    'ati_camf_plano': ('instituicao_id', 'regiao_id', 'tipo_plano'),
}

INSERT = re.compile(r'^INSERT\s+(?:IGNORE\s+)?INTO `(\w+)` \(([^)]*)\) VALUES (.*);$')
ESCAPES = {'0': '\0', 'n': '\n', 'r': '\r', 't': '\t', 'Z': '\x1a'}


class _Desfazer(Exception):
    """Levantada no fim da simulação para o transaction.atomic desfazer tudo."""


def secao_da_ati(texto, inst):
    """O trecho do dump depois do marcador `DADO DE <ATI>`. Recusa dump de outra instituição."""
    cab = re.search(r'^-- Dump para: (.+?) \(instituicao_id = (\d+)\)$', texto, re.M)
    if not cab:
        raise CommandError('Cabeçalho "Dump para: ..." não encontrado — não parece um dump do '
                           'gerar_dump_ati_com_dado.')
    if cab.group(1).strip().upper() != inst.nome.strip().upper() or int(cab.group(2)) != inst.id:
        raise CommandError(f'O dump é de "{cab.group(1)}" (instituicao_id = {cab.group(2)}), não de '
                           f'{inst.nome} (instituicao_id = {inst.id}).')
    marcador = f'-- ==================== DADO DE {inst.nome.upper()} ===================='
    _, achou, depois = texto.partition(marcador)
    if not achou:
        raise CommandError(f'Seção "DADO DE {inst.nome.upper()}" não encontrada no dump.')
    return depois


def inserts(trecho):
    """[(tabela, colunas, valores_sql)] de cada INSERT do trecho, na ordem do arquivo."""
    achados = []
    for linha in trecho.splitlines():
        if not linha.startswith('INSERT'):
            continue
        m = INSERT.match(linha)
        if not m:
            raise CommandError(f'INSERT em formato inesperado: {linha[:120]}')
        colunas = [c.strip().strip('`') for c in m.group(2).split(',')]
        achados.append((m.group(1), colunas, m.group(3)))
    return achados


def tuplas(valores_sql):
    """Os VALUES de um INSERT do mysqldump como listas Python: texto vira str, NULL vira None,
    número fica como texto (comparado como texto)."""
    linhas, linha, campo, i, n = [], None, None, 0, len(valores_sql)
    while i < n:
        ch = valores_sql[i]
        if linha is None:
            if ch == '(':
                linha, campo = [], ''
            i += 1
        elif ch == "'":
            i += 1
            while valores_sql[i] != "'":
                if valores_sql[i] == '\\':
                    i += 1
                    campo += ESCAPES.get(valores_sql[i], valores_sql[i])
                else:
                    campo += valores_sql[i]
                i += 1
            i += 1
            campo = _Texto(campo)
        elif ch in ',)':
            linha.append(None if campo == 'NULL' and not isinstance(campo, _Texto) else str(campo))
            campo = ''
            if ch == ')':
                linhas.append(linha)
                linha = None
            i += 1
        else:
            campo += ch
            i += 1
    return linhas


class _Texto(str):
    """Marca o que veio entre aspas — `'NULL'` é texto, `NULL` não."""


class Command(BaseCommand):
    help = "Troca o ati_orc de uma ATI pelo do dump enviado a ela, com os mesmos ids. Sem --aplicar, só simula."

    def add_arguments(self, parser):
        argumento_forcar(parser)
        parser.add_argument('--arquivo', required=True, help='O dump gerado pelo gerar_dump_ati_com_dado.')
        parser.add_argument('--ati', required=True, choices=sorted(BLOCOS))
        parser.add_argument('--aplicar', action='store_true', help='Grava de verdade. Sem isto, simula e desfaz.')
        parser.add_argument('--apagar-vinculos-camf', action='store_true',
                            help='Com --aplicar: autoriza apagar os vínculos de relatório/evento/avaliação da CAMF com as atividades.')

    def handle(self, *args, **opts):
        aplicar = opts['aplicar']
        if aplicar:
            exigir_ambiente_de_desenvolvimento(self, opts, 'apaga e recarrega o planejamento de uma ATI')

        inst = next((i for i in instituicao.objects.all() if i.nome.strip().upper() == opts['ati']), None)
        if inst is None:
            raise CommandError(f"Instituição {opts['ati']} não encontrada.")

        arquivo = Path(opts['arquivo'])
        bruto = arquivo.read_bytes()
        # O gerador escreve LF, mas o arquivo pode ter passado por um editor no Windows. Quebra de
        # linha dentro de valor o mysqldump escreve escapada, então todo CRLF aqui é fim de linha.
        texto = bruto.decode('utf-8').replace('\r\n', '\n')
        dado = inserts(secao_da_ati(texto, inst))
        fora = [t for t, _, _ in dado if t not in ESCOPO]
        if fora:
            raise CommandError(f'O dump traz tabela que este comando não carrega: {sorted(set(fora))}. Nada foi feito.')
        if not dado:
            raise CommandError('A seção de dado da ATI está vazia.')

        banco = connection.settings_dict
        self.stdout.write(f"Banco: {banco['NAME']} @ {banco['HOST'] or 'localhost'}:{banco['PORT']} — "
                          f"{'GRAVANDO' if aplicar else 'SIMULANDO (nada será gravado)'}")
        self.stdout.write(f'Arquivo: {arquivo.name}  sha256 {hashlib.sha256(bruto).hexdigest()[:16]}…')
        self.stdout.write(f'ATI: {inst.nome} (instituicao_id = {inst.id})\n')

        linhas = {t: tuplas(v) for t, _, v in dado}
        colunas = {t: c for t, c, _ in dado}
        self._conferir_ids(inst, linhas, colunas)
        self._conferir_catalogos(texto)

        try:
            with transaction.atomic():
                vinculos = LimparDadosAtis(stdout=self.stdout, stderr=self.stderr)._limpar(inst, True)
                if aplicar and vinculos and not opts['apagar_vinculos_camf']:
                    raise CommandError(
                        f'{vinculos} vínculo(s) da CAMF (relatório/evento/avaliação → atividade) seriam '
                        f'apagados. Nada foi gravado. Se for isso mesmo, repita com --apagar-vinculos-camf.')
                self.stdout.write(self.style.MIGRATE_HEADING('Carregado do dump'))
                with connection.cursor() as c:
                    for tabela, cols, valores in dado:
                        c.execute(f"INSERT INTO `{tabela}` ({', '.join(f'`{x}`' for x in cols)}) VALUES {valores}")
                        if c.rowcount != len(linhas[tabela]):
                            raise CommandError(f'{tabela}: {c.rowcount} linhas gravadas, o dump tem {len(linhas[tabela])}.')
                self._conferir_resultado(inst, linhas)
                if not aplicar:
                    raise _Desfazer
        except _Desfazer:
            if vinculos:
                self.stdout.write(self.style.WARNING(
                    f'⚠️ {vinculos} vínculo(s) da CAMF com atividades caem junto (marcados acima). '
                    f'Com --aplicar, exige --apagar-vinculos-camf.'))
            self.stdout.write(self.style.WARNING('\nSimulação: tudo desfeito. Para gravar, repita com --aplicar.'))
            return
        self.stdout.write(self.style.SUCCESS('\nCarregado e gravado.'))

    def _conferir_ids(self, inst, linhas, colunas):
        """Todo id do dump no bloco da ATI — o que garante que nada cai na faixa de outra."""
        inicio, fim = faixa(inst)
        for tabela, rows in linhas.items():
            if colunas[tabela][0] != 'id':
                raise CommandError(f'{tabela}: a primeira coluna do INSERT não é `id`.')
            fora = [r[0] for r in rows if not inicio <= int(r[0]) <= fim]
            if fora:
                raise CommandError(f'{tabela}: {len(fora)} id(s) fora do bloco {inicio}–{fim} '
                                   f'(ex.: {fora[:3]}). Nada foi feito.')

    def _conferir_catalogos(self, texto):
        """O id para o qual o dado aponta precisa significar a mesma coisa aqui e no dump."""
        diferencas = []
        with connection.cursor() as c:
            for tabela, cols, valores in inserts(texto):
                if tabela not in CATALOGOS:
                    continue
                conferir = CATALOGOS[tabela]
                pos = [cols.index(x) for x in conferir]
                c.execute(f"SELECT id, {', '.join(conferir)} FROM `{tabela}`")
                no_banco = {str(r[0]): tuple(None if v is None else str(v) for v in r[1:]) for r in c.fetchall()}
                for row in tuplas(valores):
                    do_dump = tuple(row[p] for p in pos)
                    if no_banco.get(row[0]) != do_dump:
                        diferencas.append(f'{tabela} id {row[0]}: dump {do_dump} × banco {no_banco.get(row[0])}')
        if diferencas:
            raise CommandError('Catálogo diferente entre o dump e o banco — nada foi feito:\n  '
                               + '\n  '.join(diferencas[:20]))
        self.stdout.write(f'Catálogos conferidos: {", ".join(t.replace("ati_camf_", "") for t in CATALOGOS)}\n')

    def _conferir_resultado(self, inst, linhas):
        """Depois de inserir: as linhas da ATI são exatamente as do dump — nem uma a mais."""
        with connection.cursor() as c:
            c.execute('SELECT id FROM ati_camf_plano WHERE instituicao_id = %s', [inst.id])
            escopo = {'planos': [r[0] for r in c.fetchall()], 'instituicao': [inst.id]}
            for chave, tabela, coluna in (('atividades', 'ati_orc_atividade', 'plano_id'),
                                          ('funcionarios', 'ati_orc_funcionario', 'instituicao_id')):
                base = escopo['planos'] if coluna == 'plano_id' else escopo['instituicao']
                c.execute(f"SELECT id FROM `{tabela}` WHERE `{coluna}` IN ({', '.join(['%s'] * len(base))})", base)
                escopo[chave] = [r[0] for r in c.fetchall()]

            for tabela, (coluna, chave) in ESCOPO.items():
                ids_dump = [int(r[0]) for r in linhas.get(tabela, [])]
                alvo = escopo[chave] or [-1]
                filtro = f"`{coluna}` IN ({', '.join(['%s'] * len(alvo))})"
                c.execute(f'SELECT COUNT(*) FROM `{tabela}` WHERE {filtro}', alvo)
                da_ati = c.fetchone()[0]
                if ids_dump:
                    c.execute(f"SELECT COUNT(*) FROM `{tabela}` WHERE {filtro} "
                              f"AND id IN ({', '.join(['%s'] * len(ids_dump))})", alvo + ids_dump)
                    do_dump = c.fetchone()[0]
                else:
                    do_dump = 0
                if not da_ati == do_dump == len(ids_dump):
                    raise CommandError(f'{tabela}: o dump tem {len(ids_dump)} linhas, a ATI ficou com {da_ati} '
                                       f'({do_dump} delas com os ids do dump). Nada foi gravado.')
                self.stdout.write(f'  {tabela:42s} {da_ati:7d}')
            self.stdout.write(f'  {"total":42s} {sum(len(v) for v in linhas.values()):7d}')
