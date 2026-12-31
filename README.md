# Datacenter EVPN-VXLAN + VPN IPsec + Grafana, 100 % Infrastructure as Code

![GNS3](https://img.shields.io/badge/GNS3-2.2-blue)
![FRRouting](https://img.shields.io/badge/FRRouting-8.4-orange)
![Ansible](https://img.shields.io/badge/Ansible-Jinja2-red)
![strongSwan](https://img.shields.io/badge/IPsec-strongSwan%20IKEv2-purple)
![Grafana](https://img.shields.io/badge/Grafana-10.4-F46800)
![Tests](https://img.shields.io/badge/recette-44%2F44%20OK-brightgreen)

Maquette de datacenter complète, créée et configurée **uniquement par du code** : un fabric spine-leaf
**eBGP + BGP EVPN/VXLAN**, un site distant relié par un **VPN IPsec IKEv2**, des pare-feux **nftables** et une
supervision **SNMP → Telegraf → InfluxDB → Grafana**. Un script crée la topologie dans GNS3, Ansible pousse
la configuration, des scripts de test valident le tout.

> Projet de BUT 3 Réseaux & Télécommunications (IUT d'Elbeuf).
> 📄 **[Rapport complet (PDF, 160 pages)](docs/Rapport-projet-datacenter-EVPN-VXLAN.pdf)** : architecture, configuration de A à Z,
> erreurs rencontrées, guide d'utilisation, analyse Wireshark.

![Topologie](docs/img/d_topology.png)

## Ce que ça démontre

- **Remplacer le Spanning Tree** : le VLAN 10 est étendu entre deux leafs par VXLAN (L2VNI 10010), sans aucun lien bloqué.
- **BGP partout** : underlay eBGP en /31 entre spines et leafs, overlay BGP EVPN entre loopbacks (routes de type 2 et 3).
- **VPN site-à-site IPsec IKEv2** (AES-256, SHA-256, MODP2048) avec preuve du chiffrement : seul de l'ESP sort sur le lien Internet.
- **Pare-feu nftables** en *drop* par défaut ; entre les sites, seuls ICMP et tcp 22/80/443 passent, le reste est compté.
- **Zéro configuration manuelle** : images Docker, topologie GNS3, configuration et supervision sont des fichiers versionnés.
- **Supervision détaillée** : tableau de bord Grafana de 36 panneaux provisionné par fichiers (BGP, EVPN, interfaces, IPsec, pare-feu).
- **Tests automatiques** : recette, mesure de convergence lors de pannes, captures de trames.

## Résultats mesurés

| Mesure | Résultat |
|---|---|
| Recette automatique (`tests/verify.sh`) | **44 tests réussis sur 44** |
| Sessions BGP | 16 établies (4 par routeur du fabric) |
| Coupure d'un spine | ≈ **7,4 s** de perte cumulée (148 paquets sur 400, 1 paquet / 50 ms), reconvergence automatique |
| Redémarrage du tunnel IPsec | SA IKE rétablie en **4 s**, 0 paquet perdu sur le flux de test |
| Fuite en clair sur le lien Internet | **Aucune** (capture `tcpdump -Q out`) |

<table>
<tr>
<td><img src="docs/img/graf_ok.png" alt="Grafana : fonctionnement normal"><br><sub>Grafana, fonctionnement normal</sub></td>
<td><img src="docs/img/graf_fail.png" alt="Grafana : panne de spine1"><br><sub>Pendant la panne de spine1 (le tableau repasse au vert tout seul)</sub></td>
</tr>
</table>

## Architecture

| Rôle | Nœuds | Image | Logiciels |
|---|---|---|---|
| Spines | `spine1`, `spine2` (AS 65000) | `dc-router` | FRR 8.4, snmpd |
| Leafs / VTEP | `leaf1` (AS 65011), `leaf2` (AS 65012) | `dc-router` | FRR 8.4, pont Linux, VXLAN, snmpd |
| Bordures | `edge-dc`, `edge-branch` | `dc-edge` | strongSwan, nftables, snmpd |
| Postes | `client1`, `client2`, `client-branch` | `dc-client` | outils réseau |
| Contrôleur | `ansible-ctl` | `dc-ansible` | Ansible, scripts de test |
| Supervision | `telegraf`, `influxdb`, `grafana` | `dc-*` | Telegraf 1.30, InfluxDB 1.8, Grafana 10.4 |

15 nœuds et 23 liens dans GNS3. Plan d'adressage : gestion `192.168.100.0/24`, LAN datacenter `10.10.10.0/24` (VNI 10010),
WAN `203.0.113.0/24`, site distant `192.168.50.0/24`. 

<table>
<tr>
<td><img src="docs/img/d_bgp_design.png" alt="Deux couches BGP"><br><sub>Underlay et overlay BGP</sub></td>
<td><img src="docs/img/d_evpn_flow.png" alt="Flux EVPN"><br><sub>Apprentissage EVPN puis transfert VXLAN</sub></td>
</tr>
</table>

## Le déploiement en 4 couches

```
Dockerfile ──► images dc-*  ──► create_lab.py (API GNS3) ──► ansible-playbook site.yml ──► verify.sh + Grafana
 (build)        (docker save)        (topologie)                 (modèles Jinja2)             (recette, mesures)
```

1. **Images** : un `Dockerfile` par rôle (`images/`).
2. **Topologie** : `gns3/topology.json` + `gns3/create_lab.py`, qui pilote l'API REST de GNS3 (v2 et v3), sans dépendance externe.
3. **Configuration** : Ansible et des modèles Jinja2 (`ansible/`). Un seul `frr.conf.j2` sert pour les 4 routeurs ; seules les variables changent. Le playbook est idempotent.
4. **Supervision et tests** : `monitoring/` (Telegraf et dashboard Grafana générés par `monitoring/tools/build.py`) et `tests/`.

## Mise en route

**Prérequis** : GNS3 2.2+ avec sa **GNS3 VM**, un poste Linux ou WSL2 avec Docker pour construire les images, Python 3.

Les nœuds Docker tournent sur le serveur GNS3 : les images doivent donc être **chargées dans la GNS3 VM**.
Si la VM n'a pas accès à Internet (cas rencontré pendant le projet), on construit les images ailleurs et on les exporte.

```sh
# 1. Construire les images (WSL / Linux avec Docker), puis les exporter
sudo ./scripts/build-images.sh
sudo docker save dc-base:1 dc-router:1 dc-edge:1 dc-client:1 dc-ansible:1 \
  dc-influxdb:1 dc-telegraf:1 dc-grafana:1 | gzip > dc-images.tar.gz

# 2. Copier le projet et les images dans la GNS3 VM, puis les charger (depuis le PC)
scp dc-images.tar.gz gns3@<IP_VM>:~ && scp -r . gns3@<IP_VM>:~/gns3-lab
ssh gns3@<IP_VM> 'gunzip -c dc-images.tar.gz | sudo docker load'

# 3. Créer la maquette dans GNS3 (aucun clic)
python3 gns3/create_lab.py --server http://<IP_VM> --user admin --password admin --compute local --recreate

# 4. Déployer la configuration (dans le conteneur ansible-ctl)
ssh gns3@<IP_VM>
sudo docker exec -it $(sudo docker ps -q --filter ancestor=dc-ansible:1) bash
cd /ansible && ansible-playbook site.yml

# 5. Vérifier (attendre ~30 s que BGP converge)
/tests/verify.sh
```

Options de `create_lab.py` : `--recreate` (repart de zéro), `--destroy`, `--no-start`, `--dry-run`, `--compute vm|local`.
Grafana : `http://<IP_VM>:5008/` (`admin` / `admin`, lecture anonyme activée), tableau de bord « Maquette datacenter ».

En cas de blocage : [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Pannes, captures et mises à jour

```sh
/tests/resilience.sh spine1   # coupe un spine puis redémarre IPsec, mesure la perte de paquets
/tests/capture.sh             # pcap VXLAN/BGP sur leaf1 et IKE/ESP sur edge-dc
sudo ./scripts/fetch-captures.sh      # (dans la VM) rassemble les pcap, à récupérer ensuite par scp
sudo ./scripts/update-monitoring.sh   # (dans la VM) met à jour Telegraf et Grafana à chaud, sans recréer le lab
```

Filtres Wireshark : `vxlan || bgp`, `bgp.type == 2` (UPDATE EVPN), `udp.port == 500 || udp.port == 4500`, `esp`.

<table>
<tr>
<td><img src="docs/img/wire_fabric.png" alt="VXLAN et BGP dans Wireshark"><br><sub>ARP et ICMP encapsulés dans du VXLAN, sessions BGP</sub></td>
<td><img src="docs/img/wire_esp.png" alt="ESP dans Wireshark"><br><sub>Trafic ESP : contenu illisible, par construction</sub></td>
</tr>
</table>

## Structure du dépôt

```
images/      Dockerfiles : dc-base, dc-router, dc-edge, dc-client, dc-ansible, dc-influxdb, dc-telegraf, dc-grafana
gns3/        topology.json (nœuds + liens) et create_lab.py (création via l'API GNS3)
ansible/     site.yml, inventory.yml, group_vars/, host_vars/, templates/ (Jinja2), files/, tasks/
monitoring/  telegraf.conf, provisioning Grafana, dashboard JSON, générateur (tools/build.py)
tests/       verify.sh, resilience.sh, capture.sh
scripts/     build-images.sh, run-ansible.sh, run-tests.sh, fetch-captures.sh, update-monitoring.sh
docs/        captures, dépannage
```

## Limites assumées

Ce projet est un banc d'essai, et je préfère être clair sur ce qu'il ne fait pas :

- **Pas de L3VNI, de VRF ni d'Anycast Gateway** : la passerelle du VLAN 10 est portée par `edge-dc` (routage sur un bras). Pas de routes EVPN de type 5.
- **MTU 9000 non testé** : l'underlay est à 1500 (clients à 1450). La variable `underlay_mtu` permet de monter à 9000 si le serveur GNS3 accepte les trames jumbo.
- **Pas de FreeRADIUS / 802.1X** dans cette version (étudié dans une première version sous Containerlab, abandonnée).
- **Convergence non optimisée** : 7,4 s, sans BFD ni timers BGP réduits.
- **Identifiants de laboratoire** : mots de passe par défaut, clé IPsec partagée en clair dans `ansible/group_vars/edges.yml`, SNMP v2c.
  À remplacer avant tout autre usage (Ansible Vault, certificats, SNMPv3).

## Pistes d'amélioration

L3VNI et Anycast Gateway avec VRF « prod » et « dev » · BFD sur BGP · un troisième leaf · pipeline CI qui rejoue
création, déploiement et `verify.sh` · 802.1X avec FreeRADIUS · alertes Grafana.

## Ce que j'en retiens

Le plus dur n'était pas BGP ni EVPN : c'était l'environnement autour (Docker, WSL, la GNS3 VM, savoir dans quel terminal
taper chaque commande). Les erreurs rencontrées et leurs corrections sont résumées dans [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Licence

[MIT](LICENSE) · Auteur : Iliès ([@iliesslm](https://github.com/iliesslm))
