# Variante Alpine : "ip" (busybox) est deja present, pas besoin d'apt (l'image 1.8 Debian est obsolete)
FROM influxdb:1.8-alpine
COPY common/netinit.sh /usr/local/bin/netinit.sh
COPY influxdb/entrypoint.sh /dc-entrypoint.sh
RUN chmod +x /dc-entrypoint.sh /usr/local/bin/netinit.sh
ENV INFLUXDB_DB=telegraf INFLUXDB_REPORTING_DISABLED=true INFLUXDB_HTTP_AUTH_ENABLED=false
ENTRYPOINT ["/dc-entrypoint.sh"]
CMD ["influxd"]
