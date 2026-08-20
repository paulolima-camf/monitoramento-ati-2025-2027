#!/usr/bin/env bash
# ⚠️ HERDADO DO SISTEMA ANTIGO — NÃO É O DEPLOY DESTE PROJETO.
#
# Este script veio junto na cópia do repositório de referência (`monitoramento-ati`, o sistema
# que roda hoje na VM do Google Cloud). Ele aponta para `~/monitoramentoati/`, que é o caminho
# DAQUELE projeto, não deste.
#
# O deploy do ciclo 2025-2027 ainda não foi definido — a decisão entre a VM do GCP e o Render
# está em aberto. Quando for decidido, este arquivo é substituído pelo procedimento real.
#
# Mantido só como registro de como o sistema anterior era reiniciado:
#
#     sudo cp -R ~/monitoramentoati/static /tmp
#     systemctl restart nginx
#     systemctl restart gunicorn.socket

echo "Este script é do sistema ANTIGO e não faz deploy deste projeto."
echo "Veja o README.md — o destino de deploy ainda não foi definido."
exit 1
