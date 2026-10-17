from django.urls import path

from . import espaco, preenchimento, relatorio, revisao, revisao_espaco, views

app_name = 'portal'
urlpatterns = [
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('minha-senha/', views.alterar_senha_view, name='alterar_senha'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('atividades/', views.atividades_view, name='atividades'),
    path('conferencia/', views.conferencia_view, name='conferencia'),

    # Finalístico — espaço participativo (Frente A). Upload de planilha como forma principal,
    # formulário manual como reserva. Ver portal/espaco.py.
    path('espaco/', espaco.espaco_lista_view, name='espaco'),
    path('espaco/novo/', espaco.espaco_novo_view, name='espaco_novo'),
    path('espaco/enviar/', espaco.espaco_upload_view, name='espaco_upload'),
    path('espaco/exemplo/<str:formato>/', espaco.espaco_exemplo_view, name='espaco_exemplo'),

    # Relatório mensal (Frente B). Ver portal/relatorio.py.
    path('relatorio/', relatorio.relatorio_lista_view, name='relatorio'),
    path('relatorio/novo/', relatorio.relatorio_novo_view, name='relatorio_novo'),
    path('relatorio/<int:pk>/', relatorio.relatorio_editar_view, name='relatorio_editar'),
    path('relatorio/<int:pk>/enviar/', relatorio.relatorio_enviar_view, name='relatorio_enviar'),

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
    path('preenchimento/<str:sigla>/', preenchimento.preenchimento_view, name='preenchimento_ati'),
    path('preenchimento/<str:sigla>/<slug:tabela_slug>/', preenchimento.preenchimento_view,
         name='preenchimento_tabela'),
    path('preenchimento/<str:sigla>/<slug:tabela_slug>/exportar/<str:formato>/',
         preenchimento.preenchimento_exportar_view, name='preenchimento_exportar'),

    # Módulo de Revisão (CAMF), Fase 1 — ver portal/revisao.py.
    path('revisao/', revisao.revisao_lista_view, name='revisao'),
    path('revisao/devolver/', revisao.revisao_devolver_view, name='revisao_devolver'),
    path('revisao/<int:pk>/', revisao.revisao_detalhe_view, name='revisao_detalhe'),
    path('revisao/<int:pk>/responder-acompanhamento/', revisao.revisao_responder_acomp_view,
        name='revisao_responder_acomp'),
    path('revisao/<int:pk>/individual/', revisao.revisao_individual_view, name='revisao_individual'),
    path('revisao-consolidado/', revisao.revisao_consolidado_view, name='revisao_consolidado'),
    path('revisao-consolidado/desconsiderar/', revisao.revisao_desconsiderar_view, name='revisao_desconsiderar'),
    path('revisao-relatorio-mes/<int:instituicao_id>/<str:periodo>/', revisao.revisao_relatorio_mes_view,
        name='revisao_relatorio_mes'),

    # Revisão de vínculo do espaço participativo (CAMF) — ver portal/revisao_espaco.py.
    path('revisao-espaco/', revisao_espaco.revisao_espaco_lista_view, name='revisao_espaco'),
    path('revisao-espaco/<int:pk>/', revisao_espaco.revisao_espaco_detalhe_view, name='revisao_espaco_detalhe'),

    path('t/<slug:tabela_slug>/grade/', views.grade_view, name='grade'),
    path('t/<slug:tabela_slug>/novo/', views.crud_form_view, name='crud_novo'),
    path('t/<slug:tabela_slug>/<int:pk>/editar/', views.crud_form_view, name='crud_editar'),
    path('t/<slug:tabela_slug>/<int:pk>/excluir/', views.crud_delete_view, name='crud_excluir'),
    path('t/<slug:tabela_slug>/enviar/', views.upload_view, name='upload'),
    path('t/<slug:tabela_slug>/exemplo/<str:formato>/', views.exemplo_download_view, name='exemplo'),
]
