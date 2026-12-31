#!/usr/bin/env bash
# Met a jour un lab DEJA DEPLOYE (sans reconstruire les images ni recreer le projet GNS3) :
# supervision enrichie (metriques SNMP, Telegraf, dashboard Grafana) + tests.
# A lancer SUR LA GNS3 VM, depuis la racine du projet :  sudo ./scripts/update-monitoring.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ctr() { docker ps -q --filter "ancestor=$1" | head -1; }
A=$(ctr dc-ansible:1); T=$(ctr dc-telegraf:1); G=$(ctr dc-grafana:1)
for n in A T G; do [ -n "${!n}" ] || { echo "Conteneur introuvable ($n) : le projet GNS3 est-il demarre ?"; exit 1; }; done

echo "==> ansible-ctl : playbook, scripts SNMP et tests"
docker cp "$ROOT/ansible/." "$A:/ansible/"
docker cp "$ROOT/tests/."   "$A:/tests/"
docker exec "$A" sh -c 'chmod +x /tests/*.sh /ansible/files/*.sh'

echo "==> telegraf : nouvelle configuration (rechargee a chaud, sans redemarrage)"
docker cp "$ROOT/monitoring/telegraf.conf" "$T:/etc/telegraf/telegraf.conf"
docker exec "$T" sh -c 'pkill -HUP telegraf || kill -HUP 1'

echo "==> grafana : nouveau dashboard (pris en compte sous 30 s)"
docker cp "$ROOT/monitoring/grafana/dashboards/." "$G:/var/lib/grafana/dashboards/"
docker exec -u 0 "$G" chmod -R a+rX /var/lib/grafana/dashboards

echo "==> ansible : deploiement des nouvelles metriques SNMP sur les noeuds"
docker exec -w /ansible "$A" ansible-playbook site.yml

echo
echo "Termine. Attends ~1 minute que Telegraf collecte, puis ouvre http://<IP_VM>:5008/ (admin / admin)."
