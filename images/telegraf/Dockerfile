# Variante Alpine : "ip" (busybox) est deja present, pas besoin d'apt
FROM telegraf:1.30-alpine
COPY common/netinit.sh /usr/local/bin/netinit.sh
COPY telegraf/entrypoint.sh /dc-entrypoint.sh
COPY telegraf/telegraf.conf /etc/telegraf/telegraf.conf
RUN chmod +x /dc-entrypoint.sh /usr/local/bin/netinit.sh
ENTRYPOINT ["/dc-entrypoint.sh"]
CMD ["telegraf"]
