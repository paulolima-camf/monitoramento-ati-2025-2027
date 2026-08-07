sudo cp -R ~/monitoramentoati/static /tmp
systemctl restart nginx
systemctl restart gunicorn.socket
