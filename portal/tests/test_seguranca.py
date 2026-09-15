# -*- coding: utf-8 -*-
"""Injeção de SQL e entrega de arquivo.

O PONTO CENTRAL, e é contraintuitivo: **o texto SQL que a ATI envia nunca é executado.** Ele é
PARSEADO — o `portal/seguranca.py` extrai as tuplas do `INSERT` e devolve dicionários, e quem
grava é o ORM do Django, com parâmetros. Não existe `cursor.execute` do texto recebido.

Isso significa que há duas camadas, e os testes cobrem as duas:
  1. o parser recusa o que não é `INSERT` na tabela daquela tela;
  2. o que o parser aceita ainda passa pelo ORM, que trata todo valor como DADO — um valor que
     "parece SQL" é gravado como texto literal.

Auditado à mão em 10/09/2026 com 14 payloads: 13 barrados no parser, o 14º gravado como texto.
Estes testes são aquela auditoria, automatizada.
"""
from django.test import SimpleTestCase
from django.urls import reverse

from portal import seguranca

from .base import CenarioPortal


class ParserRecusaOQueNaoEInsert(SimpleTestCase):
    """Sem banco: é só o parser. Por isso `SimpleTestCase`, que não abre transação."""

    ALVO = 'ati_orc_meta'

    def test_aceita_um_insert_legitimo(self):
        texto = (f"INSERT INTO {self.ALVO} (id, plano_id, codigo_local, descricao) "
                 f"VALUES (4000001, 6, '1', 'Meta um');")
        linhas, erros = seguranca.extrair_linhas_insert(texto, self.ALVO)
        self.assertEqual(erros, [], f'INSERT válido recusado: {erros}')
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0]['codigo_local'], '1')

    def test_recusa_comandos_destrutivos(self):
        for comando in ('DROP TABLE ati_orc_meta;',
                        'DELETE FROM ati_orc_meta;',
                        'TRUNCATE TABLE ati_orc_meta;',
                        'UPDATE auth_user SET is_superuser = 1;',
                        'GRANT ALL ON *.* TO \'x\'@\'%\';',
                        'ALTER TABLE ati_orc_meta ADD COLUMN x INT;'):
            with self.subTest(comando=comando[:24]):
                _linhas, erros = seguranca.extrair_linhas_insert(comando, self.ALVO)
                self.assertTrue(erros, f'comando destrutivo aceito: {comando}')

    def test_recusa_insert_em_outra_tabela(self):
        """A tela de Meta não aceita INSERT em `auth_user`, mesmo sendo um INSERT válido."""
        texto = ("INSERT INTO auth_user (username, password, is_superuser) "
                 "VALUES ('invasor', 'x', 1);")
        _linhas, erros = seguranca.extrair_linhas_insert(texto, self.ALVO)
        self.assertTrue(erros, 'INSERT em auth_user aceito na tela de meta')
        self.assertIn('auth_user', ' '.join(erros))

    def test_recusa_comando_empilhado_depois_do_insert(self):
        texto = (f"INSERT INTO {self.ALVO} (id, plano_id, codigo_local, descricao) "
                 f"VALUES (4000001, 6, '1', 'x'); DROP TABLE auth_user;")
        _linhas, erros = seguranca.extrair_linhas_insert(texto, self.ALVO)
        self.assertTrue(erros, 'comando empilhado depois do INSERT foi aceito')

    def test_recusa_comentario_escondendo_comando(self):
        texto = (f"INSERT INTO {self.ALVO} (id, plano_id, codigo_local, descricao) "
                 f"VALUES (4000001, 6, '1', 'x'); -- \nDROP TABLE auth_user;")
        _linhas, erros = seguranca.extrair_linhas_insert(texto, self.ALVO)
        self.assertTrue(erros)

    def test_valor_que_parece_sql_e_so_texto(self):
        """`1' OR '1'='1` é DADO, não condição. Tem de sair do parser como string literal."""
        texto = (f"INSERT INTO {self.ALVO} (id, plano_id, codigo_local, descricao) "
                 f"VALUES (4000001, 6, 'INJ', '1'' OR ''1''=''1');")
        linhas, erros = seguranca.extrair_linhas_insert(texto, self.ALVO)
        self.assertEqual(erros, [], f'{erros}')
        self.assertEqual(linhas[0]['descricao'], "1' OR '1'='1")


class ValorSuspeitoEGravadoComoTexto(CenarioPortal):
    """A segunda camada: o que o parser aceita, o ORM grava como dado."""

    def test_payload_vira_texto_literal_no_banco(self):
        from ati_orc.models import meta
        payload = "1' OR '1'='1"
        m = meta.objects.create(id=4000999, plano=self.plano_guaicuy_r4,
                                codigo_local='INJ', descricao=payload)
        m.refresh_from_db()
        self.assertEqual(m.descricao, payload,
                         'o valor foi interpretado em vez de guardado como texto')

    def test_o_banco_continua_intacto_depois_do_payload(self):
        from django.contrib.auth.models import User
        antes = User.objects.count()
        from ati_orc.models import meta
        meta.objects.create(id=4000998, plano=self.plano_guaicuy_r4, codigo_local='INJ2',
                            descricao="x'; DROP TABLE auth_user; --")
        self.assertEqual(User.objects.count(), antes, 'a tabela de usuários foi afetada')


class EntregaDeArquivo(CenarioPortal):
    """O `MEDIA_ROOT` guarda lista de presença com nome de pessoa atingida, e o nome do arquivo é
    ADIVINHÁVEL por varredura (data + tipo de evento + id sequencial). Até 03/09/2026 o nginx
    servia essa pasta com um `alias` simples: sem login, sem verificação de instituição.
    """

    def test_anonimo_nao_baixa_arquivo(self):
        self.client.logout()
        r = self.client.get('/arquivos/atis/eventos/2026/5/qualquer.jpg')
        self.assertEqual(r.status_code, 302, 'arquivo servido sem login')
        self.assertIn(reverse('portal:login'), r.url)

    def test_caminho_inexistente_da_404_e_nao_vaza_se_existe(self):
        """Nenhum registro aponta para o arquivo -> 404. Fecha travessia e arquivo órfão."""
        r = self.entrar(self.user_guaicuy).get('/arquivos/atis/eventos/2026/5/inexistente.jpg')
        self.assertEqual(r.status_code, 404)

    def test_travessia_de_diretorio_e_recusada(self):
        r = self.entrar(self.user_guaicuy).get('/arquivos/../../etc/passwd')
        self.assertIn(r.status_code, (301, 404),
                      'travessia de diretório não foi recusada')


class MapaDeArquivosCobreTodosOsCampos(SimpleTestCase):
    """Campo de arquivo fora do mapa de `portal/arquivos.py` fica inacessível (404).

    É seguro, mas silencioso: quem acrescenta um `FileField` novo e esquece o mapa só descobre
    quando alguém reclama que não consegue baixar. E quem REMOVE um modelo precisa saber se sobrou
    entrada órfã apontando para modelo que já não existe (foi o caso de
    `conta_bancaria_documento`, em 15/09/2026).
    """

    def test_todo_filefield_dos_4_apps_esta_no_mapa(self):
        import inspect

        from django.apps import apps
        from django.db import models

        from portal.arquivos import _registro_dono

        fonte = inspect.getsource(_registro_dono)
        faltando = []
        for rotulo in ('ati_camf', 'ati_orc', 'ati_acomp', 'camf'):
            for model in apps.get_app_config(rotulo).get_models():
                for f in model._meta.get_fields():
                    if isinstance(f, (models.FileField, models.ImageField)):
                        if not (f"'{f.name}'" in fonte and model.__name__ in fonte):
                            faltando.append(f'{model.__name__}.{f.name}')
        self.assertEqual(faltando, [],
                         'campos de arquivo fora do mapa de portal/arquivos.py — ficariam '
                         'inacessíveis (404)')
