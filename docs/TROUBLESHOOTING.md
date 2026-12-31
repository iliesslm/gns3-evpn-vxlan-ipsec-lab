# Dépannage

Erreurs réellement rencontrées pendant le projet. Résumé des erreurs réellement rencontrées pendant le projet.

| Symptôme | Cause | Solution |
|---|---|---|
| `docker build` dans la GNS3 VM : `lookup registry-1.docker.io … server misbehaving`, et `ping 8.8.8.8` échoue | La VM n'a pas Internet (passerelle NAT injoignable) | Construire les images ailleurs (WSL/Linux), puis `docker save \| gzip`, `scp`, `docker load` dans la VM |
| `apt-get update` en erreur (code 100) en construisant `influxdb:1.8` | Dépôts de l'ancienne Debian archivés | Utiliser `influxdb:1.8-alpine` (déjà fait dans ce dépôt) |
| `create_lab.py` : « impossible de joindre l'API GNS3 » | GNS3 2.2 = API v2, serveur protégé par mot de passe | Ajouter `--user` et `--password`, ou décocher *Protect server with password* |
| `TimeoutError` à la création du premier nœud | La GNS3 VM démarre encore | Le script attend maintenant la VM (jusqu'à 300 s par appel). Ne pas le relancer pendant qu'il tourne |
| `Project 'dc-lab' already exists` | Projet à moitié créé | `--recreate` |
| Pastille « GNS3 VM » grise dans GNS3 alors que la VM tourne | L'interface n'arrive pas à se raccrocher à la VM | Viser la VM directement : `--server http://<IP_VM> --compute local`, et configurer GNS3 pour qu'il utilise ce serveur |
| Tâche Ansible « IPsec tourne » : `IKE daemon '/usr/lib/ipsec/charon' not found` | Paquet `strongswan-charon` absent de l'image | Déjà corrigé dans `images/edge/Dockerfile` ; reconstruire et recharger l'image, puis `--recreate` |
| `frrinit.sh restart` : code 137, liens qui disparaissent (Containerlab) | Redémarrer le démon tue le conteneur et ses interfaces | Ne jamais redémarrer FRR : `vtysh -b` charge la configuration à chaud |
| `docker info` répond « Docker Desktop » dans WSL | Docker Desktop a repris le socket | Quitter Docker Desktop, `wsl --shutdown`, vérifier `Operating System: Ubuntu` |
| `verify.sh` : « ICMP en clair » détecté | Faux positif : `tcpdump` voit la copie déchiffrée des paquets reçus | Capturer le sens sortant uniquement (`-Q out`) ; déjà corrigé |
| Wireshark : filtre `isakmp \|\| esp` vide | Mauvais fichier ouvert, ou `IKE_AUTH` chiffré en NAT-T | Contrôler le nombre de paquets du fichier ; filtrer `udp.port == 500 \|\| udp.port == 4500` et `esp` |
| Grafana : panneaux CPU/mémoire à 0 | cgroup non exposé par le noyau de la VM | Sans importance pour la recette |
