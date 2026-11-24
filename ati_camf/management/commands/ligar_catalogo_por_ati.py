# -*- coding: utf-8 -*-
"""Carga inicial do catálogo POR ATI + verificação de uso cruzado (24/11/2026).

    python manage.py ligar_catalogo_por_ati            # SÓ LÊ: mostra o que ligaria e o relatório
    python manage.py ligar_catalogo_por_ati --gravar   # grava as ligações (idempotente)

Decisão do Paulo (24/11): cada comunidade/categoria passa a ser LIGADA às ATIs que a usam. Antes de
subir, ele pediu para VERIFICAR se alguma ATI já usou comunidade ou categoria de outra em espaços e
relatórios mensais — é a seção "USO CRUZADO" do relatório. Nada é apagado nem alterado em espaço:
o comando só cria ligações (e renomeia o município de "Familiares de Vítimas Fatais").

Regra de atribuição — só o que tem origem CERTA:
  · ADAI  — os nomes do `cadastrar_catalogo_adai_2026_11` (nome + município) e as 9 categorias dele.
  · IBGP  — os nomes do `cadastrar_catalogo_ibgp_2026_11`.
  · NACAB — as 13 categorias originais; comunidades do `cadastrar_comunidades_nacab_2026_11` e as
            de municípios da R3 (a planilha original do João era da NACAB).
  · TODAS — "Outra" e "Familiares de Vítimas Fatais".
  · O resto fica SEM ligação e aparece na lista, para a TI decidir no admin.
"""

from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction

from ati_acomp.models import espaco_participativo, espaco_participativo_comunidade
from ati_camf.models import (categoria_espaco_participativo,
                             categoria_espaco_participativo_instituicao, instituicao)
from camf.models import comunidade, comunidade_instituicao, registro_entrega_espaco

from .cadastrar_catalogo_adai_2026_11 import CATEGORIAS as CAT_ADAI, COMUNIDADES as COM_ADAI
from .cadastrar_catalogo_ibgp_2026_11 import CATEGORIAS as CAT_IBGP, COMUNIDADES as COM_IBGP, MUNICIPIO as MUN_IBGP
from .cadastrar_comunidades_nacab_2026_11 import COMUNIDADES as COM_NACAB

CAT_NACAB = [
    'Atendimento no Escritório', 'Atividades Externas', 'Atividades Internas',
    'Eventos com Grupos Externos', 'Relações Institucionais', 'Reunião da Instância Local',
    'Reunião da Instância Regional', 'Reunião de Comissão', 'Reunião do Conselho Local',
    'Reunião do Conselho Regional', 'Reunião do Setor Local (segmentos)', 'Reunião Local',
    'Trabalho de Base/Visitas em Campo',
]
MUNICIPIOS_R3 = {
    'Caetanópolis', 'Esmeraldas', 'Florestal', 'Fortuna de Minas', 'Maravilhas', 'Papagaios',
    'Paraopeba', 'Pará de Minas', 'Pequi', 'São José da Varginha',
}
PARA_TODAS = {'Outra', 'Familiares de Vítimas Fatais'}
FAMILIARES, MUNICIPIO_FAMILIARES = 'Familiares de Vítimas Fatais', 'Várias regiões'
ATIS = ['ADAI', 'NACAB', 'IBGP', 'GUAICUY']


class Command(BaseCommand):
    help = 'Liga comunidades e categorias às ATIs e relata uso cruzado (24/11/2026).'

    def add_arguments(self, parser):
        parser.add_argument('--gravar', action='store_true',
                            help='Grava as ligações. Sem isto, só lê e mostra o relatório.')

    def handle(self, *args, **opts):
        gravar = opts['gravar']
        atis = {i.nome.strip().upper(): i for i in instituicao.objects.filter(tipo='ATI')}
        faltando = [a for a in ATIS if a not in atis]
        if faltando:
            self.stdout.write(self.style.WARNING(f'ATIs não encontradas (ignoradas): {faltando}'))

        # ------------------------------------------------------------ atribuição planejada
        adai_com = {(n, m) for n, m in COM_ADAI}
        ibgp_com = set(COM_IBGP)
        nacab_com = {n for n, _m, _r in COM_NACAB}
        plano_com = defaultdict(set)        # comunidade.id -> {sigla}
        sem_com = []
        for c in comunidade.objects.all():
            alvo = set()
            if c.nome in PARA_TODAS:
                alvo = set(atis)
            else:
                if (c.nome, c.municipio) in adai_com:
                    alvo.add('ADAI')
                if c.nome in ibgp_com and (c.municipio == MUN_IBGP or c.nome == 'Córrego de Areia'):
                    alvo.add('IBGP')
                if c.nome in nacab_com or (c.municipio in MUNICIPIOS_R3 and not alvo - {'IBGP'}):
                    alvo.add('NACAB')
            alvo &= set(atis)
            if alvo:
                plano_com[c.id] = alvo
            else:
                sem_com.append(c)

        plano_cat = defaultdict(set)
        sem_cat = []
        for k in categoria_espaco_participativo.objects.all():
            alvo = set()
            if k.nome in CAT_ADAI:
                alvo.add('ADAI')
            if k.nome in CAT_IBGP:
                alvo.add('IBGP')
            if k.nome in CAT_NACAB:
                alvo.add('NACAB')
            alvo &= set(atis)
            if alvo:
                plano_cat[k.id] = alvo
            else:
                sem_cat.append(k)

        # Ligações que já existem no banco contam junto (rodar de novo não muda o relatório).
        for cid, iid in comunidade_instituicao.objects.values_list('comunidade_id', 'instituicao__nome'):
            plano_com[cid].add(iid.strip().upper())
        for kid, iid in categoria_espaco_participativo_instituicao.objects.values_list(
                'categoria_espaco_participativo_id', 'instituicao__nome'):
            plano_cat[kid].add(iid.strip().upper())
        sem_com = [c for c in sem_com if not plano_com.get(c.id)]
        sem_cat = [k for k in sem_cat if not plano_cat.get(k.id)]

        # ------------------------------------------------------------ resumo
        self.stdout.write('=' * 78)
        self.stdout.write(f'LIGAÇÕES ({"GRAVANDO" if gravar else "só leitura — nada é gravado"})')
        for sigla in ATIS:
            if sigla in atis:
                nc = sum(1 for s in plano_com.values() if sigla in s)
                nk = sum(1 for s in plano_cat.values() if sigla in s)
                self.stdout.write(f'  {sigla:8} {nc:4} comunidades · {nk:3} categorias')

        self.stdout.write(f'\nCOMUNIDADES SEM LIGAÇÃO ({len(sem_com)}) — decidir no admin '
                          f'(Camf › Comunidades › abrir › bloco "ATIs"):')
        usos = self._uso_comunidades()
        for c in sorted(sem_com, key=lambda x: (x.municipio, x.nome)):
            self.stdout.write(f'  id {c.id:6}  {c.nome} ({c.municipio})  — usada em espaços de: '
                              f'{", ".join(sorted(usos.get(c.id, []))) or "nenhum"}')
        self.stdout.write(f'\nCATEGORIAS SEM LIGAÇÃO ({len(sem_cat)}):')
        usos_k = self._uso_categorias()
        for k in sem_cat:
            self.stdout.write(f'  id {k.id:4}  {k.nome}  — usada em espaços de: '
                              f'{", ".join(sorted(usos_k.get(k.id, []))) or "nenhum"}')

        # ------------------------------------------------------------ uso cruzado
        self._uso_cruzado(plano_com, plano_cat)

        fam = comunidade.objects.filter(nome=FAMILIARES).exclude(municipio=MUNICIPIO_FAMILIARES)
        self.stdout.write(f'\n"{FAMILIARES}": {fam.count()} linha(s) a renomear para município '
                          f'"{MUNICIPIO_FAMILIARES}".')

        if not gravar:
            self.stdout.write(self.style.WARNING('\nSó leitura — nada foi gravado. Para gravar: --gravar'))
            return

        with transaction.atomic():
            n_com = n_cat = 0
            for cid, siglas in plano_com.items():
                for s in siglas:
                    _, novo = comunidade_instituicao.objects.get_or_create(comunidade_id=cid, instituicao=atis[s])
                    n_com += novo
            for kid, siglas in plano_cat.items():
                for s in siglas:
                    _, novo = categoria_espaco_participativo_instituicao.objects.get_or_create(
                        categoria_espaco_participativo_id=kid, instituicao=atis[s])
                    n_cat += novo
            if fam.count() == 1 and not comunidade.objects.filter(
                    nome=FAMILIARES, municipio=MUNICIPIO_FAMILIARES).exists():
                fam.update(municipio=MUNICIPIO_FAMILIARES)
        self.stdout.write(self.style.SUCCESS(
            f'\nGravado: {n_com} ligações de comunidade e {n_cat} de categoria novas.'))

    # ---------------------------------------------------------------- auxiliares
    def _uso_comunidades(self):
        usos = defaultdict(set)
        for cid, inst in (espaco_participativo_comunidade.objects.filter(comunidade__isnull=False)
                          .values_list('comunidade_id', 'espaco_participativo__atividade__plano__instituicao__nome')
                          .distinct()):
            usos[cid].add(inst)
        return usos

    def _uso_categorias(self):
        usos = defaultdict(set)
        for kid, inst in (espaco_participativo.objects.filter(categoria_espaco_participativo__isnull=False)
                          .values_list('categoria_espaco_participativo_id', 'atividade__plano__instituicao__nome')
                          .distinct()):
            usos[kid].add(inst)
        return usos

    def _fichas(self, esp_ids):
        """{espaço: 'em N relatório(s), M enviado(s)'}"""
        out = defaultdict(lambda: [0, 0])
        for eid, enviado in registro_entrega_espaco.objects.filter(
                espaco_participativo_id__in=esp_ids).values_list('espaco_participativo_id',
                                                                 'registro_entrega__enviado_em'):
            out[eid][0] += 1
            out[eid][1] += 1 if enviado else 0
        return out

    def _uso_cruzado(self, plano_com, plano_cat):
        self.stdout.write('\n' + '=' * 78)
        self.stdout.write('USO CRUZADO — espaços que usam comunidade/categoria NÃO ligada à ATI deles')
        self.stdout.write('(nada é alterado: depois do deploy, esses espaços continuam como estão;')
        self.stdout.write(' só um REENVIO/EDIÇÃO com o mesmo nome deixaria o nome pendente)')

        linhas_c = []
        for r in (espaco_participativo_comunidade.objects.filter(comunidade__isnull=False)
                  .select_related('comunidade', 'espaco_participativo__atividade__plano__instituicao')):
            esp = r.espaco_participativo
            sigla = esp.atividade.plano.instituicao.nome.strip().upper()
            if sigla not in plano_com.get(r.comunidade_id, set()):
                linhas_c.append((sigla, esp, r.comunidade))
        linhas_k = []
        for esp in (espaco_participativo.objects.filter(categoria_espaco_participativo__isnull=False)
                    .select_related('categoria_espaco_participativo', 'atividade__plano__instituicao')):
            sigla = esp.atividade.plano.instituicao.nome.strip().upper()
            if sigla not in plano_cat.get(esp.categoria_espaco_participativo_id, set()):
                linhas_k.append((sigla, esp, esp.categoria_espaco_participativo))

        fichas = self._fichas({e.id for _, e, _ in linhas_c} | {e.id for _, e, _ in linhas_k})
        rel = lambda e: (f'em {fichas[e.id][0]} relatório(s), {fichas[e.id][1]} enviado(s)'
                         if e.id in fichas else 'fora de relatório')
        self.stdout.write(f'\nComunidade de outra ATI: {len(linhas_c)} uso(s)')
        for sigla, esp, c in sorted(linhas_c, key=lambda x: (x[0], x[2].nome, x[1].dt_inicio)):
            self.stdout.write(f'  {sigla:8} espaço {esp.id_externo or "sem ID":>8} (id {esp.id}) '
                              f'{esp.dt_inicio:%d/%m/%Y} · {c.nome} ({c.municipio}) · {rel(esp)}')
        self.stdout.write(f'\nCategoria de outra ATI: {len(linhas_k)} uso(s)')
        for sigla, esp, k in sorted(linhas_k, key=lambda x: (x[0], x[2].nome, x[1].dt_inicio)):
            self.stdout.write(f'  {sigla:8} espaço {esp.id_externo or "sem ID":>8} (id {esp.id}) '
                              f'{esp.dt_inicio:%d/%m/%Y} · {k.nome} · {rel(esp)}')
        if not linhas_c and not linhas_k:
            self.stdout.write(self.style.SUCCESS('  Nenhum uso cruzado.'))
