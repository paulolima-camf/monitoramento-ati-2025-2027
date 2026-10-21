"""Rotas do projeto.

`/arquivos/` NÃO é servido como estático. Ele passa por uma view autenticada — ver
`portal/arquivos.py` para o porquê (os arquivos incluem lista de presença com nome de pessoa
atingida, e o nome do arquivo é adivinhável). O caminho é o mesmo do `MEDIA_URL` de propósito:
assim `obj.arquivo.url` continua valendo em template e no admin, sem mudar nada.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from portal import acesso, arquivos

urlpatterns = [
    # O admin entra pelo login do portal — assim a verificação em duas etapas vale para ele também
    # (ver portal/acesso.py). Tem que vir ANTES de `admin/`, senão o admin responde primeiro.
    path('admin/login/', acesso.admin_login_redirect),
    path('admin/', admin.site.urls),
    path('portal/', include('portal.urls')),
    # `path:` porque o nome tem barra, espaço e acento (ver `evento_lista_path`).
    path('arquivos/<path:caminho>', arquivos.servir_arquivo, name='arquivo_protegido'),
]

if settings.DEBUG:
    # Só o estático. O MEDIA sai pela view acima, em desenvolvimento e em produção — assim o
    # comportamento é o mesmo nos dois, e não existe um caminho de teste mais frouxo que o real.
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
