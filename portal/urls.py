from django.urls import path

from . import views

app_name = 'portal'
urlpatterns = [
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('minha-senha/', views.alterar_senha_view, name='alterar_senha'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('atividades/', views.atividades_view, name='atividades'),
    path('conferencia/', views.conferencia_view, name='conferencia'),

    # Um grupo, uma URL, um template. As duas listagens são a mesma mecânica, mas assuntos
    # diferentes para a ATI — o que se PLANEJA (`ati_orc`) e o que se EXECUTA (`ati_acomp`).
    path('orcamento/', views.orcamento_view, name='orcamento'),
    path('orcamento/<slug:tabela_slug>/', views.orcamento_view, name='orcamento_tabela'),
    path('acompanhamento/', views.acompanhamento_view, name='acompanhamento'),
    path('acompanhamento/<slug:tabela_slug>/', views.acompanhamento_view, name='acompanhamento_tabela'),
    path('rh/', views.rh_view, name='rh'),
    path('rh/<slug:tabela_slug>/', views.rh_view, name='rh_tabela'),

    path('enviar/', views.enviar_view, name='enviar'),

    path('t/<slug:tabela_slug>/grade/', views.grade_view, name='grade'),
    path('t/<slug:tabela_slug>/novo/', views.crud_form_view, name='crud_novo'),
    path('t/<slug:tabela_slug>/<int:pk>/editar/', views.crud_form_view, name='crud_editar'),
    path('t/<slug:tabela_slug>/<int:pk>/excluir/', views.crud_delete_view, name='crud_excluir'),
    path('t/<slug:tabela_slug>/enviar/', views.upload_view, name='upload'),
    path('t/<slug:tabela_slug>/exemplo/<str:formato>/', views.exemplo_download_view, name='exemplo'),
]
