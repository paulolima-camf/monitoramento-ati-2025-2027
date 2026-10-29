# -*- coding: utf-8 -*-
"""A leitura do dump no `carregar_dump_ati`.

A carga de verdade só se prova no MySQL (a suíte roda em SQLite): o ensaio é rodar o comando no
banco local e regerar o dump, que precisa sair idêntico. O que se testa aqui é o que decide O QUE
entra — a seção certa, da ATI certa, nas tabelas permitidas, com os valores lidos sem erro.
"""
import io
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from ati_camf.management.commands.carregar_dump_ati import inserts, secao_da_ati, tuplas

from .base import CenarioPortal


class _Inst:
    nome, id = 'NACAB', 3


def dump(corpo, para='NACAB (instituicao_id = 3)', marcador='NACAB'):
    return (f'-- Dump para: {para}\n'
            "INSERT  IGNORE INTO `ati_camf_regiao` (`id`, `codigo`) VALUES (3,'R3');\n"
            f'-- ==================== DADO DE {marcador} ====================\n'
            f'{corpo}\nSET FOREIGN_KEY_CHECKS = 1;\n')


class Leitura(SimpleTestCase):

    def test_le_so_a_secao_da_ati(self):
        corpo = "INSERT  IGNORE INTO `ati_orc_meta` (`id`, `plano_id`) VALUES (2000001,4);"
        achados = inserts(secao_da_ati(dump(corpo), _Inst))
        self.assertEqual([t for t, _, _ in achados], ['ati_orc_meta'])  # o catálogo antes do marcador fica fora

    def test_RECUSA_dump_de_outra_ati(self):
        with self.assertRaisesMessage(CommandError, 'não de NACAB'):
            secao_da_ati(dump('', para='Guaicuy (instituicao_id = 4)'), _Inst)

    def test_RECUSA_dump_sem_a_secao(self):
        with self.assertRaisesMessage(CommandError, 'não encontrada'):
            secao_da_ati(dump('', marcador='GUAICUY'), _Inst)

    def test_valores_com_aspas_parenteses_e_null(self):
        valores = r"(1,'80% (mínimo), d\'água',NULL,'NULL','a\nb'),(2,'',0.50,NULL,'x')"
        self.assertEqual(tuplas(valores), [
            ['1', "80% (mínimo), d'água", None, 'NULL', 'a\nb'],
            ['2', '', '0.50', None, 'x'],
        ])


class Comando(CenarioPortal):

    def test_RECUSA_tabela_fora_do_ati_orc(self):
        """Lançamento é contrato com as ATIs — este comando não tem por que tocar nele."""
        corpo = "INSERT  IGNORE INTO `ati_acomp_lancamento` (`id`) VALUES (2000001);"
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / 'dump.sql'
            arquivo.write_text(dump(corpo, para=f'NACAB (instituicao_id = {self.nacab.id})'), encoding='utf-8')
            with self.assertRaisesMessage(CommandError, 'ati_acomp_lancamento'):
                call_command('carregar_dump_ati', '--arquivo', str(arquivo), '--ati', 'NACAB',
                             stdout=io.StringIO(), stderr=io.StringIO())
