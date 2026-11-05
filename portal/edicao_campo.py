# -*- coding: utf-8 -*-
"""Duas pessoas na mesma ficha do relatório mensal (decisão do Paulo, 05/11/2026).

O PROBLEMA (reproduzido em teste em 05/11)
------------------------------------------
- O salvamento automático mandava os 7 campos de texto juntos, do jeito que estavam na tela de
  quem digitou: X escrevia a Metodologia, Y os Desafios, e a tela velha de Y apagava o texto de X.
- O "Salvar rascunho" de uma tela velha devolvia Execução, datas e quantidade aos valores antigos.

COMO FICOU
----------
1. **Bloqueio por campo de texto.** Quem clica num campo fica com ele; para os outros ele fica
   cinza com "Usuário X está editando esse campo". O bloqueio vence sozinho sem renovação
   (`SEGUNDOS_TRAVA`); a tela renova enquanto a pessoa digita e para depois de 1 minuto parada.
2. **Cada um salva só o campo que digitou** (`salvar_campo`), e só se o valor no banco ainda for
   o que a pessoa viu ao começar — conferência por valor, sem coluna de versão.
3. **"Salvar rascunho" e os anexos gravam só o que a pessoa mudou** (`mesclar_post`): a tela manda
   junto os valores que o banco tinha quando ela carregou; campo igual a esse valor é campo que a
   pessoa não mexeu, e fica com o valor ATUAL do banco. Campo bloqueado por outra pessoa também.
4. **A tela pergunta o estado a cada ~5 s** (`estado`): quem está com qual campo e os valores
   atuais — o texto salvo por outra pessoa aparece sem recarregar.

Campos de escolha (Execução, Prazo, data, quantidade): salvam na hora, sem bloqueio (decisão 3) —
a tela envia o formulário assim que a pessoa escolhe, e o item 3 garante que só a escolha dela vai.
"""
import datetime
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.utils import timezone

from camf.models import (registro_entrega_atividade, registro_entrega_campo_em_edicao,
                         registro_entrega_edicao, registro_entrega_espaco)

# Sem renovação há mais que isso, o bloqueio vale como livre. A tela renova a cada ~5 s enquanto a
# pessoa digita; depois de 1 minuto sem digitar ela para de renovar e solta o campo (decisão 2).
SEGUNDOS_TRAVA = 20
SEGUNDOS_PARADO = 60

CAMPOS_TRAVAVEIS = ['justificativa', 'metodologia', 'desafios', 'estrategias', 'proximos_passos',
                    'acomp_camf_descricao', 'comentario_entrega_ati']

ROTULOS = {
    'justificativa': 'Justificativa', 'metodologia': 'Metodologia',
    'desafios': 'Desafios e dificuldades', 'estrategias': 'Estratégias adotadas',
    'proximos_passos': 'Próximos passos',
    'acomp_camf_descricao': 'Necessita acompanhamento da CAMF (descrição)',
    'comentario_entrega_ati': 'Comentário sobre a entrega',
}

# Campos que o "Salvar rascunho" mescla. `entrega_rotulo` é o seletor do processo decisório
# (vira `n_entrega`); os dois checkboxes chegam ausentes quando desmarcados.
CAMPOS_ESCOLHA = ['situacao_execucao', 'situacao_prazo', 'dt_entrega', 'qtd_metas_aplicadas']
CHECKBOXES = ['necessita_acomp_camf', 'sem_demanda_no_mes']
LISTAS = ['atividades', 'espacos']


def frase(usuario):
    """A frase da decisão 4 (05/11/2026)."""
    return f'Usuário {usuario.get_username()} está editando esse campo'


def hora(momento):
    """HH:MM no horário local (o projeto usa `USE_TZ=False`, mas não custa aceitar os dois)."""
    return (timezone.localtime(momento) if timezone.is_aware(momento) else momento).strftime('%H:%M')


# --------------------------------------------------------------------------- valores

def _qtd(valor):
    texto = str(valor if valor is not None else '').strip().replace(',', '.')
    if not texto:
        return None
    try:
        return Decimal(texto).normalize()
    except InvalidOperation:
        return texto


def valores_atuais(registro):
    """O que o banco tem AGORA, na mesma forma em que o formulário manda (texto)."""
    v = {c: getattr(registro, c) or '' for c in CAMPOS_TRAVAVEIS}
    v.update({
        'situacao_execucao': registro.situacao_execucao or '',
        'situacao_prazo': registro.situacao_prazo or '',
        'dt_entrega': registro.dt_entrega.isoformat() if isinstance(registro.dt_entrega, datetime.date)
                      else (registro.dt_entrega or ''),
        'qtd_metas_aplicadas': '' if registro.qtd_metas_aplicadas is None else str(registro.qtd_metas_aplicadas),
        'entrega_rotulo': str(registro.n_entrega) if registro.n_entrega else '',
        'necessita_acomp_camf': '1' if registro.necessita_acomp_camf else '',
        'sem_demanda_no_mes': '1' if registro.sem_demanda_no_mes else '',
        'atividades': sorted(str(x) for x in registro_entrega_atividade.objects.filter(
            registro_entrega=registro, principal=False).values_list('atividade_id', flat=True)),
        'espacos': sorted(str(x) for x in registro_entrega_espaco.objects.filter(
            registro_entrega=registro).values_list('espaco_participativo_id', flat=True)),
    })
    return v


def igual(campo, a, b):
    """Compara dois valores de formulário do mesmo campo, ignorando diferenças de escrita."""
    if campo in LISTAS:
        return set(map(str, a or [])) == set(map(str, b or []))
    if campo == 'qtd_metas_aplicadas':
        return _qtd(a) == _qtd(b)
    if campo in CHECKBOXES:
        return bool(a) == bool(b)
    return str(a if a is not None else '').strip() == str(b if b is not None else '').strip()


# --------------------------------------------------------------------------- bloqueios

def _limite():
    return timezone.now() - datetime.timedelta(seconds=SEGUNDOS_TRAVA)


def travas_ativas(registro, excluir_usuario=None):
    """`{campo: usuario}` dos campos bloqueados agora (renovados há menos de `SEGUNDOS_TRAVA`)."""
    qs = (registro_entrega_campo_em_edicao.objects
          .filter(registro_entrega=registro, renovado_em__gte=_limite()).select_related('usuario'))
    if excluir_usuario is not None:
        qs = qs.exclude(usuario=excluir_usuario)
    return {t.campo: t.usuario for t in qs}


def pegar(registro, campo, usuario):
    """Pega (ou renova) o bloqueio de `campo`. Devolve `(True, usuario)` ou `(False, quem_tem)`.
    Bloqueio vencido de outra pessoa é assumido."""
    agora = timezone.now()
    with transaction.atomic():
        trava = (registro_entrega_campo_em_edicao.objects.select_for_update()
                 .filter(registro_entrega=registro, campo=campo).first())
        if trava is None:
            try:
                with transaction.atomic():
                    registro_entrega_campo_em_edicao.objects.create(
                        registro_entrega=registro, campo=campo, usuario=usuario,
                        desde=agora, renovado_em=agora)
                return True, usuario
            except IntegrityError:   # a outra pessoa criou no mesmo instante
                trava = (registro_entrega_campo_em_edicao.objects.select_for_update()
                         .get(registro_entrega=registro, campo=campo))
        if trava.usuario_id == usuario.id:
            trava.renovado_em = agora
            trava.save(update_fields=['renovado_em'])
            return True, usuario
        if trava.renovado_em < _limite():
            trava.usuario, trava.desde, trava.renovado_em = usuario, agora, agora
            trava.save(update_fields=['usuario', 'desde', 'renovado_em'])
            return True, usuario
        return False, trava.usuario


def soltar(registro, usuario, campo=None):
    """Solta o bloqueio de `campo` (ou todos os da pessoa nesta ficha). Nunca o de outra pessoa."""
    qs = registro_entrega_campo_em_edicao.objects.filter(registro_entrega=registro, usuario=usuario)
    if campo:
        qs = qs.filter(campo=campo)
    qs.delete()


def aviso_travas(travas):
    """Texto para o "Salvar rascunho" / "Enviar": quem está editando o quê."""
    return '; '.join(f'usuário {u.get_username()} está editando o campo "{ROTULOS.get(c, c)}"'
                     for c, u in sorted(travas.items()))


# --------------------------------------------------------------------------- salvar um campo

def salvar_campo(registro, campo, valor, base, usuario, registrar_edicoes):
    """Grava UM campo de texto. Devolve um dict para o JSON da tela:
    - `{'ok': True, 'valor': ...}`;
    - `{'ok': False, 'motivo': 'travado', 'frase': ...}` — outra pessoa está com o campo;
    - `{'ok': False, 'motivo': 'mudou', 'valor_atual': ...}` — o banco mudou desde que a pessoa
      começou (o bloqueio dela tinha vencido e alguém editou no meio).
    `registrar_edicoes` é `relatorio._registrar_edicoes` (passado para não importar em círculo)."""
    ok, dono = pegar(registro, campo, usuario)
    if not ok:
        return {'ok': False, 'motivo': 'travado', 'frase': frase(dono)}
    with transaction.atomic():
        registro.refresh_from_db(fields=[campo])
        atual = getattr(registro, campo) or ''
        if not igual(campo, atual, base):
            return {'ok': False, 'motivo': 'mudou', 'valor_atual': atual}
        novo = (valor or '').strip() or None
        if (novo or '') != atual:
            setattr(registro, campo, novo)
            registro.save(update_fields=[campo, 'dt_atualizacao'])
            registrar_edicoes(registro, {campo: atual or None}, usuario, 'ati', [campo])
    return {'ok': True, 'valor': novo or ''}


# --------------------------------------------------------------------------- mesclar o formulário

def mesclar_post(post, registro, usuario, formulario_completo=True):
    """Devolve uma cópia do POST em que só vale o que a pessoa MUDOU.

    A tela manda `mesclar=1` e, em `base_<campo>` (listas em `base_<lista>` repetido), o que o
    banco tinha quando ela carregou. Campo igual à base = a pessoa não mexeu: fica o valor ATUAL do
    banco (talvez gravado por outra pessoa no meio). Campo de texto bloqueado por outra pessoa fica
    sempre com o valor do banco.

    `formulario_completo=False` (mini-formulários de anexo): só mexe nos campos que vieram — ali
    checkbox ausente é "não veio", e não "desmarcado". Sem `mesclar=1` (tela aberta antes desta
    versão), devolve o POST como veio."""
    q = post.copy()
    if q.get('mesclar') != '1':
        return q
    atual = valores_atuais(registro)
    travados = set(travas_ativas(registro, excluir_usuario=usuario))
    for campo in CAMPOS_TRAVAVEIS + CAMPOS_ESCOLHA + ['entrega_rotulo']:
        chave = 'base_' + campo
        if chave not in q or campo not in q:
            continue
        if campo in travados or igual(campo, q.get(campo), q.get(chave)):
            q[campo] = atual[campo]
    for campo in CHECKBOXES:
        chave = 'base_' + campo
        if chave not in q or (not formulario_completo and campo not in q):
            continue
        if igual(campo, q.get(campo), q.get(chave)):
            if atual[campo]:
                q[campo] = 'on'
            elif formulario_completo:
                q.pop(campo, None)
            else:
                q[campo] = ''
    if formulario_completo:
        for lista in LISTAS:
            if 'base_' + lista + '_veio' in q and igual(lista, q.getlist(lista), q.getlist('base_' + lista)):
                q.setlist(lista, atual[lista])
    return q


# --------------------------------------------------------------------------- estado para a tela

def estado(registro, usuario):
    """O que a tela consulta a cada ~5 s."""
    travas = travas_ativas(registro, excluir_usuario=usuario)
    ultimos = {}
    for e in (registro_entrega_edicao.objects
              .filter(registro_entrega=registro, campo__in=CAMPOS_TRAVAVEIS)
              .exclude(usuario=usuario).select_related('usuario').order_by('-dt_edicao', '-id')):
        ultimos.setdefault(e.campo, {'usuario': e.usuario.get_username(), 'hora': hora(e.dt_edicao)})
    return {
        'ok': True,
        'enviado': registro.enviado_em is not None,
        'travas': {c: frase(u) for c, u in travas.items()},
        'valores': valores_atuais(registro),
        'ultimos': ultimos,
    }
