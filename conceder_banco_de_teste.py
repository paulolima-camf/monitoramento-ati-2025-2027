# -*- coding: utf-8 -*-
"""Libera o usuário do projeto a criar o BANCO DE TESTE, e confere que funcionou.

    python conceder_banco_de_teste.py

POR QUE ISTO É NECESSÁRIO
-------------------------
`manage.py test` cria um banco separado (`test_monitoramento_ati_2025_2027`), roda a suíte dentro
dele e o destrói no fim. **O banco de trabalho nunca é tocado.** Mas criar banco é privilégio, e o
usuário `monitoramento_ati` não tem — daí o erro:

    Access denied for user 'monitoramento_ati'@'localhost' to database
    'test_monitoramento_ati_2025_2027'

O QUE ELE CONCEDE, E O QUE NÃO
------------------------------
Só sobre bancos cujo nome comece com `test_`:

    GRANT ALL PRIVILEGES ON `test\\_%`.* TO 'monitoramento_ati'@'localhost'

⚠️ A BARRA INVERTIDA É OBRIGATÓRIA. Em `GRANT`, o `_` do MySQL é curinga de UM caractere, então
`test_%` casaria com `testX...`, `testes`, `test-algo` — bem mais do que se pretende. `test\\_%`
exige o sublinhado literal. É o tipo de detalhe que passa despercebido ao digitar à mão, e é a
razão principal de este script existir em vez de uma instrução para copiar e colar.

Nenhum poder novo sobre o banco de trabalho, e nenhum sobre produção — que é outra máquina, outro
usuário e sem porta aberta para fora.

A SENHA DO ROOT é digitada na hora (`getpass`, não aparece na tela), usada na conexão e descartada.
Não vai para arquivo, para histórico de comando nem para log.
"""
import getpass
import sys

import MySQLdb

HOST = '127.0.0.1'
PORTA = 3307
USUARIO_ALVO = 'monitoramento_ati'
PADRAO = r'test\_%'


def main():
    print(__doc__.split('POR QUE')[0].strip())
    print()
    print(f'Servidor : {HOST}:{PORTA}')
    print(f'Concede  : criar e usar bancos `test_*` para "{USUARIO_ALVO}"@"localhost"')
    print()

    root = input('Usuário administrador do MySQL [root]: ').strip() or 'root'
    senha = getpass.getpass(f'Senha de {root} (não aparece na tela): ')

    try:
        con = MySQLdb.connect(host=HOST, port=PORTA, user=root, passwd=senha)
    except MySQLdb.Error as e:
        print(f'\nNão consegui conectar como "{root}": {e.args[-1]}')
        print('Se a senha estiver certa e ainda falhar, confira se o servidor da porta '
              f'{PORTA} é mesmo o do projeto.')
        return 1

    cur = con.cursor()
    try:
        cur.execute(f'GRANT ALL PRIVILEGES ON `{PADRAO}`.* '
                    f"TO '{USUARIO_ALVO}'@'localhost'")
        cur.execute('FLUSH PRIVILEGES')
        con.commit()
    except MySQLdb.Error as e:
        print(f'\nO GRANT falhou: {e.args[-1]}')
        print(f'Provavelmente "{root}" não tem permissão para conceder privilégios.')
        return 1

    # ---------------------------------------------------------------- conferência
    # Não basta o GRANT não dar erro: o que importa é o usuário do projeto conseguir criar e
    # apagar um banco `test_*` de verdade. Sem esta parte, o script diria "pronto" e o
    # `manage.py test` continuaria falhando.
    cur.execute(f"SHOW GRANTS FOR '{USUARIO_ALVO}'@'localhost'")
    linhas = [r[0] for r in cur.fetchall()]
    con.close()

    print('\nPrivilégios de', USUARIO_ALVO, 'agora:')
    for linha in linhas:
        print('  ', linha)

    print('\nConferindo de verdade: criar e apagar um banco de teste como o usuário do projeto...')
    import os

    import django
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ati.settings')
    django.setup()
    from django.conf import settings

    dados = settings.DATABASES['default']
    try:
        c2 = MySQLdb.connect(host=dados['HOST'], port=int(dados['PORT']),
                             user=dados['USER'], passwd=dados['PASSWORD'])
        k = c2.cursor()
        k.execute('CREATE DATABASE IF NOT EXISTS `test_conferencia_do_grant`')
        k.execute('DROP DATABASE `test_conferencia_do_grant`')
        c2.close()
    except MySQLdb.Error as e:
        print(f'  FALHOU: {e.args[-1]}')
        print('  O GRANT foi aplicado mas o usuário do projeto ainda não cria banco de teste.')
        return 1

    print('  ok — criou e apagou.')
    print('\nPronto. Agora:')
    print('    .\\venv\\Scripts\\python.exe manage.py test')
    print('\nE nas próximas vezes, reaproveitando o banco de teste (bem mais rápido):')
    print('    .\\venv\\Scripts\\python.exe manage.py test --keepdb')
    return 0


if __name__ == '__main__':
    sys.exit(main())
