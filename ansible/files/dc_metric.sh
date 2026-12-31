#!/bin/sh
# dc_metric.sh <metrique> : affiche UN entier (0 si indisponible). Appele par snmpd ("extend").
# Chaque metrique est lue par Telegraf puis tracee dans Grafana.
m="$1"
n() { awk '{s+=$1} END {print s+0}'; }               # somme des entiers lus sur stdin
cnt() { grep -c "$1" || true; }                      # nombre de lignes correspondant (0 si aucune)

vt()  { vtysh -c "$1" 2>/dev/null; }
evpn_count() { vt "show bgp l2vpn evpn route type $1" | cnt "\\[$2\\]:\\["; }
ipsec_sum() { ipsec statusall 2>/dev/null | grep -o "$1" | grep -o '[0-9]*' | n; }
chain_drops() { nft list chain inet filter "$1" 2>/dev/null | grep -o 'counter packets [0-9]*' | grep -o '[0-9]*' | n; }

case "$m" in
  # ---------- fabric (FRR) ----------
  bgp_pfx_rx)   # prefixes IPv4 recus de tous les voisins
    vt 'show bgp ipv4 unicast summary json' | python3 -c '
import sys, json
try: d = json.load(sys.stdin)
except Exception: print(0); sys.exit()
print(sum(p.get("pfxRcd", 0) for p in d.get("ipv4Unicast", d).get("peers", {}).values()))' ;;
  fib_bgp_routes) ip -4 route show proto bgp 2>/dev/null | cnt . ;;
  evpn_type2)   evpn_count macip 2 ;;           # routes MAC/IP
  evpn_type3)   evpn_count multicast 3 ;;       # routes Inclusive Multicast (flood list)
  evpn_type5)   evpn_count prefix 5 ;;          # routes IP prefix (0 : pas de L3VNI dans cette maquette)
  evpn_vnis)    vt 'show evpn vni json' | python3 -c '
import sys, json
try: print(len(json.load(sys.stdin)))
except Exception: print(0)' ;;
  evpn_macs)    bridge fdb show 2>/dev/null | cnt extern_learn ;;   # MAC distantes apprises via EVPN
  # ---------- ressources du conteneur (cgroup v2 puis v1) ----------
  cg_mem)
    if   [ -r /sys/fs/cgroup/memory.current ]; then cat /sys/fs/cgroup/memory.current
    elif [ -r /sys/fs/cgroup/memory/memory.usage_in_bytes ]; then cat /sys/fs/cgroup/memory/memory.usage_in_bytes
    else echo 0; fi ;;
  cg_cpu_usec)
    if   [ -r /sys/fs/cgroup/cpu.stat ]; then awk '/^usage_usec/ {print $2}' /sys/fs/cgroup/cpu.stat
    elif [ -r /sys/fs/cgroup/cpuacct/cpuacct.usage ]; then echo $(( $(cat /sys/fs/cgroup/cpuacct/cpuacct.usage) / 1000 ))
    else echo 0; fi ;;
  # ---------- bordures : IPsec + pare-feu ----------
  ipsec_bytes_in)  ipsec_sum '[0-9]* bytes_i' ;;
  ipsec_bytes_out) ipsec_sum '[0-9]* bytes_o' ;;
  ipsec_pkts_in)   ipsec_sum 'bytes_i ([0-9]* pkt' ;;
  ipsec_pkts_out)  ipsec_sum 'bytes_o ([0-9]* pkt' ;;
  ike_age)         # anciennete (en secondes) de la SA IKE
    ipsec statusall 2>/dev/null | grep -o 'ESTABLISHED [0-9]* [a-z]* ago' | head -1 | awk '
      { u=$3; v=$2; if (u ~ /^second/) v*=1; else if (u ~ /^minute/) v*=60; else if (u ~ /^hour/) v*=3600; else if (u ~ /^day/) v*=86400; print v }' | grep . || echo 0 ;;
  fw_input_drop)   chain_drops input ;;
  fw_forward_drop) chain_drops forward ;;
  fw_tunnel_drop)  chain_drops tunnel-services ;;
  conntrack)       cat /proc/sys/net/netfilter/nf_conntrack_count 2>/dev/null || echo 0 ;;
  *) echo 0 ;;
esac
