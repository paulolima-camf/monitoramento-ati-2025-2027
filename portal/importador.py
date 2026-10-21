"""
Converte linhas já extraídas (de portal/seguranca.py — upload SQL, CSV ou XLSX — ou digitadas na
grade tipo planilha) em instâncias validadas do model, e nunca grava nada no banco sem passar por
aqui. Ver seguranca.py pro porquê disso ser seguro contra injeção (nunca executamos o texto
enviado como SQL).

Checagens, por linha, antes de aceitar:
1. Toda coluna do arquivo precisa existir no model (senão erro claro, não ignora silenciosamente).
2. `instituicao_id` (quando a tabela tem esse campo direto) tem que ser a instituição do usuário
   logado — nunca de outra ATI.
3. Toda FK que aponta pra outra tabela escopada por instituição (funcionário, atividade, conta
   bancária, fornecedor, plano, meta) tem que existir E pertencer à instituição do usuário logado.
4. Toda FK de catálogo global (cargo padrão, CBO, rubrica padrão etc.) tem que existir de
   verdade — vira erro amigável em vez de `IntegrityError` cru.
5. `id` explícito que já existe no banco é rejeitado (upload nunca sobrescreve — isso é edição,
   que tem tela própria).
6. Regras de conteúdo da tabela (`portal/regras_tabelas.py`, itens H e I de 21/10/2026): as
   da própria linha (mês, ciclo, nada negativo, contas que fecham, CNPJ...) e as que somam
   linhas do lote com o banco (24 h por dia, rateio até 100%, orçamento × contrato, rubrica ×
   atividades, horas planejadas × carga). Só os ERROS bloqueiam; os ALERTAS sobem e avisam
   (`alertas_do_envio`).
7. Duplicidade de `unique_together` é checada tanto contra o banco (`full_clean`) quanto dentro
   do próprio lote (duas linhas do mesmo envio que colidiriam entre si).
Só depois de TODAS as linhas passarem em tudo isso é que qualquer coisa é gravada — e é gravado
tudo de uma vez, numa transação (ou tudo entra, ou nada entra).

Duas saídas para o mesmo motor de validação:
- `validar_e_preparar` — lista plana de mensagens ("Linha 3: ..."), usada pelo upload de arquivo.
- `validar_grade`      — erros agrupados por linha e por célula, usada pela grade tipo planilha,
                         pra pintar o erro na própria célula em vez de despejar um monte de texto.
"""

from collections import namedtuple
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import models as djm, transaction

from ati_camf.blocos import faixa as faixa_do_bloco

from .ids_bloco import atribuir_id_do_bloco
from .regras_tabelas import ALERTA, ERRO, achados_da_linha, achados_do_lote, normalizar
from .seguranca import AGORA

_COLUNAS_AUTO = ('dt_criacao', 'dt_atualizacao')

# indice: posição 0-based da linha na lista recebida
# campo: nome do campo do model a que o erro pertence (ou None quando é da linha inteira)
# prefixo_campo: nome mostrado entre parênteses na mensagem plana (None = mensagem já se explica)
# mensagem: o texto em si
# chave: a REGRA quebrada (ver `regras_tabelas.Achado`) — agrupa o mesmo problema repetido.
ErroLinha = namedtuple('ErroLinha', 'indice campo prefixo_campo mensagem chave', defaults=(None,))


def _mapa_campos(model):
    return {f.attname.lower(): f for f in model._meta.get_fields() if hasattr(f, 'attname')}


def attname_de(model, nome_campo):
    """Nome da coluna (attname) a partir do nome do campo — `plano` -> `plano_id`. Devolve o
    próprio nome se o campo não existir (erro de `__all__`, por exemplo)."""
    try:
        return model._meta.get_field(nome_campo).attname
    except Exception:
        return nome_campo


def _montar_instancia(model, linha, mapa_campos):
    kwargs = {}
    id_explicito = None
    for coluna_bruta, valor in linha.items():
        coluna = coluna_bruta.lower()
        if coluna in _COLUNAS_AUTO or valor is AGORA:
            continue
        campo = mapa_campos.get(coluna)
        if campo is None:
            raise ValueError(f'coluna "{coluna_bruta}" não existe nesta tabela')
        if coluna == 'id':
            if valor is None:
                continue
            try:
                id_explicito = int(valor)
            except (TypeError, ValueError):
                raise ValueError(f'"id" inválido: {valor!r}')
            kwargs['id'] = id_explicito
            continue
        # Valores decimais (dinheiro, horas, percentuais): a ATI manda com casas infinitas (lixo
        # de fórmula do Excel) e células em branco. Desde 01/10/2026 (decisão do Paulo) o
        # importador arredonda para as casas do campo e trata vazio de campo OBRIGATÓRIO como 0 —
        # em vez de recusar. Campo opcional vazio segue NULL.
        if isinstance(campo, djm.DecimalField):
            vazio = valor is None or (isinstance(valor, str) and valor.strip() == '')
            if vazio:
                kwargs[campo.attname] = None if campo.null else Decimal('0')
                continue
            try:
                casas = Decimal(1).scaleb(-campo.decimal_places)   # 0.01 para 2 casas decimais
                kwargs[campo.attname] = Decimal(str(valor)).quantize(casas, rounding=ROUND_HALF_UP)
            except (InvalidOperation, ValueError):
                raise ValueError(f'coluna "{coluna_bruta}": valor numérico inválido: {valor!r}')
            continue
        if valor is None:
            kwargs[campo.attname] = None
            continue
        try:
            if campo.is_relation:
                valor_convertido = campo.target_field.to_python(valor)
            else:
                valor_convertido = campo.to_python(valor)
        except ValidationError as e:
            raise ValueError(f'coluna "{coluna_bruta}": {"; ".join(e.messages)}')
        kwargs[campo.attname] = valor_convertido
    return model(**kwargs), id_explicito


def validar_linhas(tabela, linhas, instituicoes):
    """Motor único de validação. Retorna `(instancias, erros)`, com `erros` como lista de
    `ErroLinha`. Se `erros` não vier vazio, `instancias` deve ser ignorada — nada é considerado
    válido até a lista de erros vir vazia."""
    model = tabela.model
    mapa_campos = _mapa_campos(model)
    inst_ids = set(instituicoes.values_list('id', flat=True))
    campos_fk_diretos = [f for f in model._meta.fields if f.is_relation]
    unique_together = model._meta.unique_together[0] if model._meta.unique_together else None

    erros = []
    instancias = []
    vistos_unique = {}

    for n, linha in enumerate(linhas):
        try:
            instancia, id_explicito = _montar_instancia(model, linha, mapa_campos)
        except ValueError as e:
            erros.append(ErroLinha(n, None, None, str(e)))
            continue
        normalizar(tabela.slug, instancia)

        linha_ok = True

        if any(f.name == 'instituicao' for f in model._meta.fields) and instancia.instituicao_id is not None:
            if instancia.instituicao_id not in inst_ids:
                erros.append(ErroLinha(n, 'instituicao', None,
                                       f'instituicao_id={instancia.instituicao_id} não é a sua instituição.'))
                linha_ok = False

        for campo in campos_fk_diretos:
            if campo.name == 'instituicao':
                continue
            valor_fk = getattr(instancia, campo.attname)
            if valor_fk is None:
                continue
            resolver = tabela.fk_restritas.get(campo.name)
            queryset = resolver(instituicoes) if resolver else campo.related_model.objects.all()
            if not queryset.filter(pk=valor_fk).exists():
                if resolver:
                    erros.append(ErroLinha(n, campo.name, None,
                                           f'"{campo.name}" (id={valor_fk}) não existe ou não é da sua instituição.'))
                else:
                    erros.append(ErroLinha(n, campo.name, None,
                                           f'"{campo.name}" (id={valor_fk}) não existe no catálogo.'))
                linha_ok = False

        if not linha_ok:
            continue

        regras_quebradas = [a for a in achados_da_linha(tabela.slug, instancia) if a.nivel == ERRO]
        if regras_quebradas:
            erros.extend(ErroLinha(n, a.campo, None, f'{a.mensagem} {a.como_corrigir}'.strip(), a.chave)
                         for a in regras_quebradas)
            continue

        # O id tem que cair dentro do bloco de milhão da ATI. Sem esta checagem, escrever `19` na
        # coluna `id` — o número da meta no plano de trabalho, que é o que vem à cabeça — era
        # ACEITO: o registro nascia fora do bloco, misturado com o de outra assessoria, e nada
        # avisava. É o mesmo defeito da coluna `id` ausente, por outro caminho.
        #
        # Não se exige sequência nem começo em determinado número: pular ids é livre, e é assim
        # que a ATI faz quando quer o id refletindo a própria numeração (meta 19 -> 2000019).
        #
        # O bloco é o do DONO da linha (pela cadeia de FKs), não o de quem está logado. Até
        # 25/09/2026 era o do usuário, e a conta da CAMF — que enxerga as cinco instituições —
        # não tinha bloco nenhum a exigir: aceitava `id=77` sem reclamar.
        #
        # Linha SEM `id` não é conferida aqui porque não precisa: `salvar_tudo` (via `portal/ids_bloco.py`) dá a ela
        # o próximo id livre do bloco na hora de gravar.
        dono = tabela.instituicao_de(instancia) if id_explicito is not None else None
        limites_bloco = faixa_do_bloco(dono)
        if id_explicito is not None and limites_bloco is not None:
            inicio, fim = limites_bloco
            if not (inicio <= id_explicito <= fim):
                # Número pequeno é quase sempre a numeração do plano de trabalho escrita na coluna
                # errada — aí dá para sugerir o id certo. Número grande fora da faixa é o bloco de
                # outra assessoria, e não há o que sugerir.
                if id_explicito < 1_000_000:
                    dica = (f'Se {id_explicito} é o número da sua numeração interna, ele vai na '
                            f'coluna de código; o id correspondente seria {inicio - 1 + id_explicito}.')
                else:
                    dica = 'Esse número está no bloco de outra assessoria.'
                erros.append(ErroLinha(
                    n, 'id', None,
                    f'id={id_explicito} está fora do bloco de {dono.nome}, '
                    f'que vai de {inicio} a {fim}. {dica}'))
                continue

        if id_explicito is not None and model.objects.filter(pk=id_explicito).exists():
            erros.append(ErroLinha(n, 'id', None,
                                   f'já existe um registro com id={id_explicito} — envio não '
                                   f'sobrescreve, use a tela de edição.'))
            continue

        if unique_together:
            chave = tuple(getattr(instancia, model._meta.get_field(f).attname) for f in unique_together)
            if chave in vistos_unique:
                erros.append(ErroLinha(
                    n, unique_together[-1], None,
                    f'duplicada dentro do próprio envio (mesmos valores de '
                    f'{", ".join(unique_together)} que a linha {vistos_unique[chave] + 1}).'))
                continue
            vistos_unique[chave] = n

        try:
            instancia.full_clean(validate_unique=True)
        except ValidationError as e:
            detalhes = e.message_dict if hasattr(e, 'message_dict') else {'__all__': e.messages}
            for campo_nome, msgs in detalhes.items():
                campo_erro = None if campo_nome == '__all__' else campo_nome
                erros.append(ErroLinha(n, campo_erro, campo_nome, '; '.join(msgs)))
            continue

        instancias.append(instancia)

    if erros:
        return [], erros
    # Regras que somam linhas: só fazem sentido com o lote inteiro já válido linha a linha.
    for indice, a in achados_do_lote(tabela.slug, instancias):
        if a.nivel == ERRO:
            erros.append(ErroLinha(indice, a.campo, None, f'{a.mensagem} {a.como_corrigir}'.strip(), a.chave))
    if erros:
        return [], erros
    return instancias, []


def _resumir(itens):
    """[(indice, campo, mensagem, chave)] -> lista de frases. O mesmo problema (mesma `chave`,
    ou mesma mensagem quando não há chave) em várias linhas vira UM item (item I.1, 21/10/2026):
    300 linhas com mês 13 não podem virar 300 mensagens."""
    grupos = {}
    for indice, campo, mensagem, chave in itens:
        grupos.setdefault((chave or mensagem, campo), []).append((indice, mensagem))
    frases = []
    for (_chave, campo), ocorrencias in grupos.items():
        linhas = sorted({i + 1 for i, _m in ocorrencias})
        coluna = f', coluna {campo}' if campo and campo != '__all__' else ''
        if len(linhas) == 1:
            frases.append(f'Linha {linhas[0]}{coluna}: {ocorrencias[0][1]}')
        else:
            mostradas = ', '.join(str(n) for n in linhas[:8])
            resto = f' e mais {len(linhas) - 8}' if len(linhas) > 8 else ''
            frases.append(f'{len(linhas)} linhas ({mostradas}{resto}){coluna} — ex. da linha {linhas[0]}: '
                          f'{ocorrencias[0][1]}')
    return frases


def itens_de_alerta(tabela, instancias):
    """Os ALERTAS de um envio já validado, como `[(indice, campo, mensagem, chave)]` — sobem
    junto, mas a pessoa é avisada (decisão do Paulo, 21/10/2026). Chamar ANTES de `salvar_tudo`,
    senão as regras que somam com o banco contam o lote duas vezes."""
    itens = [(n, a.campo, f'{a.mensagem} {a.como_corrigir}'.strip(), a.chave)
             for n, inst in enumerate(instancias)
             for a in achados_da_linha(tabela.slug, inst) if a.nivel == ALERTA]
    itens += [(n, a.campo, f'{a.mensagem} {a.como_corrigir}'.strip(), a.chave)
              for n, a in achados_do_lote(tabela.slug, instancias) if a.nivel == ALERTA]
    return itens


def alertas_do_envio(tabela, instancias):
    """Os mesmos alertas já resumidos em frases, para a tela de quem enviou."""
    return _resumir(itens_de_alerta(tabela, instancias))


def resumir_itens(itens):
    return _resumir(itens)


def validar_e_preparar(tabela, linhas, instituicoes):
    """Saída plana, pro upload de arquivo. Retorna (instancias, lista_de_strings)."""
    instancias, erros = validar_linhas(tabela, linhas, instituicoes)
    mensagens = _resumir([(e.indice, e.campo or e.prefixo_campo, e.mensagem, e.chave) for e in erros])
    if mensagens:
        return [], mensagens
    return instancias, []


def validar_grade(tabela, linhas, instituicoes, origens=None):
    """Saída agrupada, pra grade tipo planilha.

    `origens` mapeia cada linha da lista `linhas` para a célula da tela que a originou, como
    `(indice_linha_na_tela, coluna_da_tela_ou_None)`. Na grade genérica é sempre
    `(i, None)` — uma linha da tela vira uma linha no banco. Na grade mês a mês várias linhas
    saem da mesma linha da tela, e `coluna_da_tela` é a coluna do mês (`m-2026-5`), pra o erro
    aparecer exatamente no mês que está errado.

    Retorna `(instancias, erros_por_linha)`, com `erros_por_linha` como
    `{indice_tela: {'__linha__': [msg], '<attname>': [msg]}}`.
    """
    instancias, erros = validar_linhas(tabela, linhas, instituicoes)
    agrupados = {}
    for erro in erros:
        idx_tela, coluna_tela = (origens[erro.indice] if origens else (erro.indice, None))
        destino = agrupados.setdefault(idx_tela, {})
        chave = '__linha__'
        if erro.campo:
            attname = attname_de(tabela.model, erro.campo)
            if coluna_tela is not None:
                # grade mês a mês: se o erro é num campo que a tela mostra como coluna própria,
                # ele fica lá; senão (é o valor, ou a chave única) fica na célula do mês.
                campos_chave = [attname_de(tabela.model, c) for c in tabela.grade_meses.campos_chave]
                chave = attname if attname in campos_chave else coluna_tela
            else:
                chave = attname
        elif coluna_tela is not None:
            chave = coluna_tela
        destino.setdefault(chave, []).append(erro.mensagem)
    if agrupados:
        return [], agrupados
    return instancias, {}


def salvar_tudo(instancias, tabela):
    """Grava tudo numa transação. Linha sem `id` recebe aqui o próximo id livre do bloco da ATI
    (`portal/ids_bloco.py`) — linha a linha, então duas linhas do mesmo envio saem em sequência.
    `force_insert`: toda linha que chega aqui é nova (envio nunca sobrescreve)."""
    with transaction.atomic():
        for instancia in instancias:
            atribuir_id_do_bloco(tabela, instancia)
            instancia.save(force_insert=True)
    return len(instancias)
