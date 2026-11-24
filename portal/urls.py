from django.urls import path

from . import acesso, backup, espaco, espaco_pendentes, preenchimento, relatorio, relatorio_pdf, revisao, views

app_name = 'portal'
urlpatterns = [
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    # Sprint 2 (20/10/2026) — verificação em duas etapas e "esqueci minha senha". Ver portal/acesso.py.
    path('codigo/', acesso.verificar_codigo_view, name='verificar_codigo'),
    path('esqueci-senha/', acesso.recuperar_senha_view, name='recuperar_senha'),
    path('esqueci-senha/enviado/', acesso.recuperar_senha_enviado_view, name='recuperar_senha_enviado'),
    path('nova-senha/<uidb64>/<token>/', acesso.redefinir_senha_view, name='redefinir_senha'),
    path('nova-senha/concluida/', acesso.redefinir_senha_ok_view, name='redefinir_senha_ok'),
    path('minha-senha/', views.alterar_senha_view, name='alterar_senha'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('atividades/', views.atividades_view, name='atividades'),
    path('conferencia/', views.conferencia_view, name='conferencia'),

    # Finalístico — espaço participativo (Frente A). Upload de planilha como forma principal,
    # formulário manual como reserva. Ver portal/espaco.py.
    path('espaco/', espaco.espaco_lista_view, name='espaco'),
    path('espaco/novo/', espaco.espaco_novo_view, name='espaco_novo'),
    path('espaco/<int:pk>/', espaco.espaco_ver_view, name='espaco_ver'),
    path('espaco/<int:pk>/editar/', espaco.espaco_editar_view, name='espaco_editar'),
    path('espaco/<int:pk>/liberar/', espaco.espaco_liberar_view, name='espaco_liberar'),
    path('espaco/pendentes/', espaco_pendentes.pendentes_view, name='espaco_pendentes'),
    path('espaco/enviar/', espaco.espaco_upload_view, name='espaco_upload'),
    path('espaco/recusadas/', espaco.espaco_recusadas_view, name='espaco_recusadas'),
    path('espaco/exemplo/<str:formato>/', espaco.espaco_exemplo_view, name='espaco_exemplo'),

    # Relatório mensal (Frente B). Ver portal/relatorio.py.
    path('relatorio/', relatorio.relatorio_lista_view, name='relatorio'),
    path('relatorio/novo/', relatorio.relatorio_novo_view, name='relatorio_novo'),
    path('relatorio/<int:pk>/', relatorio.relatorio_editar_view, name='relatorio_editar'),
    path('relatorio/<int:pk>/enviar/', relatorio.relatorio_enviar_view, name='relatorio_enviar'),
    path('relatorio/enviar-lote/', relatorio.relatorio_enviar_lote_view, name='relatorio_enviar_lote'),
    path('relatorio/<int:pk>/heartbeat/', relatorio.relatorio_heartbeat_view, name='relatorio_heartbeat'),
    path('relatorio/<int:pk>/campo/', relatorio.relatorio_campo_view, name='relatorio_campo'),
    path('relatorio/<int:pk>/estado/', relatorio.relatorio_estado_view, name='relatorio_estado'),
    path('relatorio/pdf/', relatorio_pdf.relatorio_pdf_view, name='relatorio_pdf'),

    # Um grupo, uma URL, um template. As duas listagens são a mesma mecânica, mas assuntos
    # diferentes para a ATI — o que se PLANEJA (`ati_orc`) e o que se EXECUTA (`ati_acomp`).
    path('orcamento/', views.orcamento_view, name='orcamento'),
    path('orcamento/<slug:tabela_slug>/', views.orcamento_view, name='orcamento_tabela'),
    path('acompanhamento/', views.acompanhamento_view, name='acompanhamento'),
    path('acompanhamento/<slug:tabela_slug>/', views.acompanhamento_view, name='acompanhamento_tabela'),
    path('rh/', views.rh_view, name='rh'),
    path('rh/<slug:tabela_slug>/', views.rh_view, name='rh_tabela'),

    path('enviar/', views.enviar_view, name='enviar'),

    # Só para a equipe da CAMF (`is_staff`) — ver portal/preenchimento.py.
    path('preenchimento/', preenchimento.preenchimento_view, name='preenchimento'),
    path('preenchimento-aviso/<int:pk>/visto/', preenchimento.aviso_visto_view, name='aviso_visto'),
    path('preenchimento/<str:sigla>/', preenchimento.preenchimento_view, name='preenchimento_ati'),
    path('preenchimento/<str:sigla>/<slug:tabela_slug>/', preenchimento.preenchimento_view,
         name='preenchimento_tabela'),
    path('preenchimento/<str:sigla>/<slug:tabela_slug>/exportar/<str:formato>/',
         preenchimento.preenchimento_exportar_view, name='preenchimento_exportar'),

    # Módulo de Revisão (CAMF), Fase 1 — ver portal/revisao.py.
    path('revisao/', revisao.revisao_lista_view, name='revisao'),
    path('revisao/devolver/', revisao.revisao_devolver_view, name='revisao_devolver'),
    path('revisao/<int:pk>/', revisao.revisao_detalhe_view, name='revisao_detalhe'),
    path('revisao/<int:pk>/previa-notas/', revisao.revisao_previa_notas_view, name='revisao_previa_notas'),
    path('revisao/<int:pk>/heartbeat/', revisao.revisao_heartbeat_view, name='revisao_heartbeat'),
    path('revisao/<int:pk>/responder-acompanhamento/', revisao.revisao_responder_acomp_view,
        name='revisao_responder_acomp'),
    path('revisao/<int:pk>/individual/', revisao.revisao_individual_view, name='revisao_individual'),
    path('revisao-consolidado/', revisao.revisao_consolidado_view, name='revisao_consolidado'),
    # Backup das evidências para o Drive (US-6.1, só superusuário) — ver portal/backup.py.
    path('backup-evidencias/', backup.backup_evidencias_view, name='backup_evidencias'),
    path('revisao-consolidado/desconsiderar/', revisao.revisao_desconsiderar_view, name='revisao_desconsiderar'),
    path('revisao-relatorio-mes/<int:instituicao_id>/<str:periodo>/', revisao.revisao_relatorio_mes_view,
        name='revisao_relatorio_mes'),

    path('t/<slug:tabela_slug>/grade/', views.grade_view, name='grade'),
    path('t/<slug:tabela_slug>/novo/', views.crud_form_view, name='crud_novo'),
    path('t/<slug:tabela_slug>/<int:pk>/editar/', views.crud_form_view, name='crud_editar'),
    path('t/<slug:tabela_slug>/<int:pk>/excluir/', views.crud_delete_view, name='crud_excluir'),
    path('t/<slug:tabela_slug>/enviar/', views.upload_view, name='upload'),
    path('t/<slug:tabela_slug>/exemplo/<str:formato>/', views.exemplo_download_view, name='exemplo'),
]
