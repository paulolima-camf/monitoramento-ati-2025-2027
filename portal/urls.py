from django.urls import path

from . import views

app_name = 'portal'
urlpatterns = [
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('atividades/', views.atividades_view, name='atividades'),
    path('conferencia/', views.conferencia_view, name='conferencia'),

    path('orcamento/', views.orcamento_view, name='orcamento'),
    path('rh/', views.rh_financeiro_view, name='rh'),
    path('rh/<slug:tabela_slug>/', views.rh_financeiro_view, name='rh_tabela'),

    path('enviar/', views.enviar_view, name='enviar'),

    path('t/<slug:tabela_slug>/grade/', views.grade_view, name='grade'),
    path('t/<slug:tabela_slug>/novo/', views.crud_form_view, name='crud_novo'),
    path('t/<slug:tabela_slug>/<int:pk>/editar/', views.crud_form_view, name='crud_editar'),
    path('t/<slug:tabela_slug>/<int:pk>/excluir/', views.crud_delete_view, name='crud_excluir'),
    path('t/<slug:tabela_slug>/enviar/', views.upload_view, name='upload'),
    path('t/<slug:tabela_slug>/exemplo/<str:formato>/', views.exemplo_download_view, name='exemplo'),
]
