# -*- coding: utf-8 -*-
"""Gera a planilha de folha de pagamento para o time financeiro (Banco -> Excel).

Reproduz a aba `folha_pagamento_funcionario` que o analista montava à mão a partir do banco
(ver `Acompanhamento folha.xlsx`). Fonte: `ati_acomp.funcionario_pagamento` (folha REALIZADA),
cruzada com `funcionario` (dados cadastrais) e `funcionario_cargo` (cargo e carga horária do mês).

Uma linha por `funcionario_pagamento` (funcionário × ano × mês). Mão única: o comando só LÊ do
banco e escreve o arquivo — nunca o contrário.

Uso:
    manage.py exportar_folha_pagamento --saida "C:/.../folha.xlsx"

As colunas `dif_rescisao`, `dif_total_custo_rh`, `dif_total_pago` saem em branco de propósito
(fórmula ainda não definida pelo financeiro). Ficam no layout para não deslocar as demais colunas.
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

# Cabeçalho EXATO e na ordem do modelo que o financeiro já usa (38 colunas).
COLUNAS = [
    'ati_id', 'ati', 'funcionario', 'cargo_ati', 'cargo_camf', 'dt_contratacao', 'dt_demissao',
    'tipo_demissao', 'ano', 'semestre', 'trimestre', 'mes', 'dif_rescisao', 'dif_total_custo_rh',
    'dif_total_pago', 'total_proventos_bruto', 'outros_descontos_empregado',
    'aviso_previo_proporcional_bruto_com_encargos', 'beneficios_empregado', 'encargos_patronal',
    'indica_apropriacao_atividade', 'n13_proporcional_bruto_com_encargos',
    'n_1_3_ferias_proporcional_bruto_com_encargos', 'total_custo_rh', 'observacao',
    'valor_total_pago', 'valor_total_pago_13', 'valor_total_pago_ferias', 'valor_total_pago_rescisao',
    'valor_usado_saldo_anterior_13', 'valor_usado_saldo_anterior_ferias',
    'valor_usado_saldo_anterior_rescisao', 'valor_usado_saldo_anterior_total', 'valor_total_rescisao',
    'carga_horaria', 'funcionario_id', 'dt_criacao', 'dt_atualizacao',
]

# Preenchidas só quando o financeiro definir a fórmula (realizado × planejado, etc.).
DIF_EM_BRANCO = {'dif_rescisao', 'dif_total_custo_rh', 'dif_total_pago'}


def _periodo(ano, mes):
    """(2024, 6) -> ('2024-01' semestre, '2024-02' trimestre, '2024-06' mes), no formato AAAA-NN
    que o analista usava na planilha original."""
    semestre = 1 if mes <= 6 else 2
    trimestre = (mes - 1) // 3 + 1
    return f'{ano}-{semestre:02d}', f'{ano}-{trimestre:02d}', f'{ano}-{mes:02d}'


def linhas_folha_pagamento():
    """Devolve (COLUNAS, lista de listas) prontos para escrever. Função isolada para poder
    reaproveitar no envio ao Drive e nos testes."""
    from ati_acomp.models import funcionario_cargo, funcionario_pagamento

    # Índice de cargo por (funcionario, ano, mes) — uma consulta só, em vez de uma por linha.
    cargos = {}
    for fc in funcionario_cargo.objects.select_related('cargo_padrao').all():
        cargos[(fc.funcionario_id, fc.ano, fc.mes)] = fc

    fps = (funcionario_pagamento.objects
           .select_related('funcionario', 'funcionario__instituicao', 'funcionario__tipo_demissao')
           .order_by('funcionario__instituicao_id', 'funcionario_id', 'ano', 'mes'))

    linhas = []
    for fp in fps:
        f = fp.funcionario
        inst = f.instituicao
        fc = cargos.get((fp.funcionario_id, fp.ano, fp.mes))
        semestre, trimestre, mes = _periodo(fp.ano, fp.mes)
        linha = {
            'ati_id': inst.id, 'ati': inst.nome,
            'funcionario': f.identificador,
            'cargo_ati': fc.cargo if fc else None,
            'cargo_camf': fc.cargo_padrao.nome if fc and fc.cargo_padrao_id else None,
            'dt_contratacao': f.dt_contratacao, 'dt_demissao': f.dt_demissao,
            'tipo_demissao': f.tipo_demissao.nome if f.tipo_demissao_id else None,
            'ano': fp.ano, 'semestre': semestre, 'trimestre': trimestre, 'mes': mes,
            'dif_rescisao': None, 'dif_total_custo_rh': None, 'dif_total_pago': None,
            'total_proventos_bruto': fp.total_proventos_bruto,
            'outros_descontos_empregado': fp.outros_descontos_empregado,
            'aviso_previo_proporcional_bruto_com_encargos': fp.aviso_previo_proporcional_bruto_com_encargos,
            'beneficios_empregado': fp.beneficios_empregado,
            'encargos_patronal': fp.encargos_patronal,
            'indica_apropriacao_atividade': fp.indica_apropriacao_atividade,
            'n13_proporcional_bruto_com_encargos': fp.n13_proporcional_bruto_com_encargos,
            'n_1_3_ferias_proporcional_bruto_com_encargos': fp.n_1_3_ferias_proporcional_bruto_com_encargos,
            'total_custo_rh': fp.total_custo_rh,
            'observacao': fp.observacao,
            'valor_total_pago': fp.valor_total_pago,
            'valor_total_pago_13': fp.valor_total_pago_13,
            'valor_total_pago_ferias': fp.valor_total_pago_ferias,
            'valor_total_pago_rescisao': fp.valor_total_pago_rescisao,
            'valor_usado_saldo_anterior_13': fp.valor_usado_saldo_anterior_13,
            'valor_usado_saldo_anterior_ferias': fp.valor_usado_saldo_anterior_ferias,
            'valor_usado_saldo_anterior_rescisao': fp.valor_usado_saldo_anterior_rescisao,
            'valor_usado_saldo_anterior_total': fp.valor_usado_saldo_anterior_total,
            'valor_total_rescisao': fp.valor_total_rescisao,
            'carga_horaria': fc.carga_horaria if fc else None,
            'funcionario_id': fp.funcionario_id,
            'dt_criacao': fp.dt_criacao, 'dt_atualizacao': fp.dt_atualizacao,
        }
        linhas.append([linha[c] for c in COLUNAS])
    return COLUNAS, linhas


def escrever_xlsx(caminho, abas):
    """abas: lista de (nome_aba, colunas, linhas). Datas como data, booleano como True/False."""
    import datetime
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, colunas, linhas in abas:
        ws = wb.create_sheet(nome[:31])
        ws.append(colunas)
        for c in ws[1]:
            c.font = Font(bold=True)
        for linha in linhas:
            ws.append(linha)
        for celula in ws[1]:
            col = celula.column_letter
            ws.column_dimensions[col].width = max(12, min(32, len(str(celula.value)) + 2))
        ws.freeze_panes = 'A2'
    wb.save(caminho)


# --------------------------------------------------------------------------- envio ao Drive

PASTA_DRIVE = 'planilhas_banco_de_dados'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
MIME_PASTA = 'application/vnd.google-apps.folder'
# Mínimo necessário: só mexe nos arquivos que o próprio código criar, não no resto do Drive.
SCOPES = ['https://www.googleapis.com/auth/drive.file']


def _servico_drive():
    """Usa as credenciais padrão (ADC) da conta logada — definidas por
    `gcloud auth application-default login --scopes=...drive.file...`."""
    from google.auth import default
    from googleapiclient.discovery import build
    creds, _ = default(scopes=SCOPES)
    return build('drive', 'v3', credentials=creds, cache_discovery=False)


def _pasta_id(service, nome):
    """Id da pasta (entre as que este app criou); cria se ainda não existir."""
    q = f"name = '{nome}' and mimeType = '{MIME_PASTA}' and trashed = false"
    achados = service.files().list(q=q, spaces='drive', fields='files(id)').execute().get('files', [])
    if achados:
        return achados[0]['id']
    return service.files().create(body={'name': nome, 'mimeType': MIME_PASTA}, fields='id').execute()['id']


def enviar_para_drive(caminho, nome, pasta=PASTA_DRIVE):
    """Sobe (ou SOBRESCREVE, se já existir pelo nome) o arquivo na pasta do Drive. Mão única:
    o conteúdo vem sempre do banco; a versão anterior no Drive é substituída. Devolve o link."""
    from googleapiclient.http import MediaFileUpload
    service = _servico_drive()
    pasta_id = _pasta_id(service, pasta)
    q = f"name = '{nome}' and '{pasta_id}' in parents and trashed = false"
    existentes = service.files().list(q=q, fields='files(id)').execute().get('files', [])
    media = MediaFileUpload(str(caminho), mimetype=MIME_XLSX, resumable=False)
    if existentes:
        arq = service.files().update(fileId=existentes[0]['id'], media_body=media,
                                     fields='id,webViewLink').execute()
    else:
        arq = service.files().create(body={'name': nome, 'parents': [pasta_id]}, media_body=media,
                                     fields='id,webViewLink').execute()
    return arq.get('webViewLink')


class Command(BaseCommand):
    help = 'Gera a planilha de folha de pagamento (aba folha_pagamento_funcionario) para o financeiro.'

    def add_arguments(self, parser):
        parser.add_argument('--saida', required=True, help='Caminho do .xlsx de saída (local)')
        parser.add_argument('--drive', action='store_true',
                            help=f'Também sobe para a pasta "{PASTA_DRIVE}" no Drive da conta logada')
        parser.add_argument('--nome', default='folha_pagamento_funcionario.xlsx',
                            help='Nome do arquivo no Drive (padrão: folha_pagamento_funcionario.xlsx)')

    def handle(self, *args, **opts):
        caminho = Path(opts['saida'])
        if caminho.suffix.lower() != '.xlsx':
            raise CommandError('A saída precisa terminar em .xlsx')
        colunas, linhas = linhas_folha_pagamento()
        escrever_xlsx(caminho, [('folha_pagamento_funcionario', colunas, linhas)])
        self.stdout.write(self.style.SUCCESS(
            f'Gerado {caminho} — {len(linhas)} linha(s) na aba folha_pagamento_funcionario.'))
        if opts['drive']:
            try:
                link = enviar_para_drive(caminho, opts['nome'])
            except Exception as e:
                raise CommandError(
                    f'Falha ao enviar ao Drive: {e}\n'
                    'Confirme que rodou: gcloud auth application-default login '
                    '--scopes=https://www.googleapis.com/auth/drive.file,'
                    'https://www.googleapis.com/auth/cloud-platform')
            self.stdout.write(self.style.SUCCESS(
                f'Enviado ao Drive (pasta {PASTA_DRIVE}): {link}'))
