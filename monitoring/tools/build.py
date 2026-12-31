#!/usr/bin/env python3
"""Genere monitoring/telegraf.conf et monitoring/grafana/dashboards/dc-lab.json.

Usage (depuis monitoring/tools) :  python3 build.py
Les OID des metriques "extend" de snmpd sont calcules ici (longueur + codes ASCII du nom),
ce qui evite de les ecrire a la main.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ------------------------------------------------------------------ Telegraf
EXT = ".1.3.6.1.4.1.8072.1.3.2.3.1.1."
def ext_oid(name):
    return EXT + str(len(name)) + "." + ".".join(str(ord(c)) for c in name)

COMMON_EXT = ["cg_mem", "cg_cpu_usec"]
FABRIC_EXT = ["bgp_established", "bgp_pfx_rx", "fib_bgp_routes", "evpn_type2", "evpn_type3",
              "evpn_type5", "evpn_vnis", "evpn_macs"]
EDGE_EXT = ["ike_established", "child_installed", "ipsec_bytes_in", "ipsec_bytes_out",
            "ipsec_pkts_in", "ipsec_pkts_out", "ike_age", "fw_input_drop", "fw_forward_drop",
            "fw_tunnel_drop", "conntrack"]

SYSTEM = [  # (champ, OID) : MIB-II standard, lue dans la pile IP de chaque conteneur
    ("uptime", ".1.3.6.1.2.1.1.3.0"),
    ("ipInReceives", ".1.3.6.1.2.1.4.3.0"), ("ipForwDatagrams", ".1.3.6.1.2.1.4.6.0"),
    ("ipInDiscards", ".1.3.6.1.2.1.4.8.0"), ("ipOutRequests", ".1.3.6.1.2.1.4.10.0"),
    ("icmpInMsgs", ".1.3.6.1.2.1.5.1.0"), ("icmpOutMsgs", ".1.3.6.1.2.1.5.14.0"),
    ("tcpCurrEstab", ".1.3.6.1.2.1.6.9.0"),
    ("udpInDatagrams", ".1.3.6.1.2.1.7.1.0"), ("udpOutDatagrams", ".1.3.6.1.2.1.7.4.0"),
]
IFTABLE = [
    ("ifOperStatus", ".1.3.6.1.2.1.2.2.1.8"), ("ifAdminStatus", ".1.3.6.1.2.1.2.2.1.7"),
    ("ifMtu", ".1.3.6.1.2.1.2.2.1.4"), ("ifHighSpeed", ".1.3.6.1.2.1.31.1.1.1.15"),
    ("ifHCInOctets", ".1.3.6.1.2.1.31.1.1.1.6"), ("ifHCOutOctets", ".1.3.6.1.2.1.31.1.1.1.10"),
    ("ifHCInUcastPkts", ".1.3.6.1.2.1.31.1.1.1.7"), ("ifHCOutUcastPkts", ".1.3.6.1.2.1.31.1.1.1.11"),
    ("ifHCInMulticastPkts", ".1.3.6.1.2.1.31.1.1.1.8"), ("ifHCOutMulticastPkts", ".1.3.6.1.2.1.31.1.1.1.12"),
    ("ifHCInBroadcastPkts", ".1.3.6.1.2.1.31.1.1.1.9"), ("ifHCOutBroadcastPkts", ".1.3.6.1.2.1.31.1.1.1.13"),
    ("ifInErrors", ".1.3.6.1.2.1.2.2.1.14"), ("ifOutErrors", ".1.3.6.1.2.1.2.2.1.20"),
    ("ifInDiscards", ".1.3.6.1.2.1.2.2.1.13"), ("ifOutDiscards", ".1.3.6.1.2.1.2.2.1.19"),
]

def snmp_block(agents, ext_names):
    o = ['[[inputs.snmp]]', '  name = "dc"',
         '  agents = [%s]' % ", ".join('"udp://%s:161"' % a for a in agents),
         '  version = 2', '  community = "dclab"', '  timeout = "5s"', '  retries = 1', '',
         '  [[inputs.snmp.field]]', '    name = "hostname"', '    oid = ".1.3.6.1.2.1.1.5.0"', '    is_tag = true']
    for n, oid in SYSTEM:
        o += ['  [[inputs.snmp.field]]', '    name = "%s"' % n, '    oid = "%s"' % oid]
    for n in ext_names:
        o += ['  [[inputs.snmp.field]]', '    name = "%s"' % n, '    oid = "%s"' % ext_oid(n), '    conversion = "int"']
    o += ['', '  [[inputs.snmp.table]]', '    name = "interface"', '    inherit_tags = ["hostname"]',
          '    [[inputs.snmp.table.field]]', '      name = "ifDescr"', '      oid = ".1.3.6.1.2.1.2.2.1.2"', '      is_tag = true']
    for n, oid in IFTABLE:
        o += ['    [[inputs.snmp.table.field]]', '      name = "%s"' % n, '      oid = "%s"' % oid]
    return "\n".join(o) + "\n"

telegraf = """# Telegraf : interroge en SNMP v2c tous les routeurs/bordures et ecrit dans InfluxDB.
# FICHIER GENERE par monitoring/tools/build.py : ne pas editer a la main.
# Les OID sont numeriques (aucun fichier MIB necessaire). Les metriques "extend" (.8072.1.3.2.3...)
# viennent de scripts lances par snmpd (ansible/files/*.sh).
[agent]
  interval = "10s"
  round_interval = true
  flush_interval = "10s"
  omit_hostname = true

[[outputs.influxdb]]
  urls = ["http://192.168.100.41:8086"]
  database = "telegraf"

# ---------- spines + leafs ----------
""" + snmp_block(["192.168.100.11", "192.168.100.12", "192.168.100.21", "192.168.100.22"], FABRIC_EXT + COMMON_EXT) + """
# ---------- bordures (pare-feu + IPsec) ----------
""" + snmp_block(["192.168.100.31", "192.168.100.32"], EDGE_EXT + COMMON_EXT)
(ROOT / "telegraf.conf").write_text(telegraf)

# ------------------------------------------------------------------ Grafana
DS = {"type": "influxdb", "uid": "influx-dc"}
HOSTF = '"hostname" =~ /^$host$/'
IFF = '"ifDescr" =~ /^$iface$/'
UPDOWN = [{"type": "value", "options": {
    "1": {"text": "UP", "color": "green", "index": 0},
    "2": {"text": "DOWN", "color": "red", "index": 1}}}]
OKKO = [{"type": "value", "options": {
    "1": {"text": "ETABLIE", "color": "green", "index": 0},
    "0": {"text": "ABSENTE", "color": "red", "index": 1}}}]

panels, _id, _y = [], [0], [0]
_cur = {"x": 0, "rowh": 0}

def nid():
    _id[0] += 1
    return _id[0]

def row(title):
    _y[0] += _cur["rowh"]; _cur["x"] = 0; _cur["rowh"] = 0
    panels.append({"id": nid(), "type": "row", "title": title, "collapsed": False,
                   "gridPos": {"x": 0, "y": _y[0], "w": 24, "h": 1}, "panels": []})
    _y[0] += 1

def add(p, w, h):
    if _cur["x"] + w > 24:
        _y[0] += _cur["rowh"]; _cur["x"] = 0; _cur["rowh"] = 0
    p["id"] = nid()
    p["gridPos"] = {"x": _cur["x"], "y": _y[0], "w": w, "h": h}
    p["datasource"] = DS
    for t in p.get("targets", []):
        t["datasource"] = DS
    _cur["x"] += w; _cur["rowh"] = max(_cur["rowh"], h)
    panels.append(p)

def tgt(q, alias="", fmt="time_series", ref="A"):
    return {"refId": ref, "rawQuery": True, "resultFormat": fmt, "query": q, "alias": alias}

def thr(*steps):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in steps]}

def stat(title, targets, unit="short", thresholds=None, desc="", text="value_and_name", graph="none", nov=None, mappings=None, decimals=None):
    d = {"unit": unit, "thresholds": thresholds or thr(("green", None))}
    if nov is not None: d["noValue"] = nov
    if mappings: d["mappings"] = mappings
    if decimals is not None: d["decimals"] = decimals
    return {"type": "stat", "title": title, "description": desc, "targets": targets,
            "fieldConfig": {"defaults": d, "overrides": []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "values": False}, "colorMode": "background",
                        "graphMode": graph, "textMode": text, "justifyMode": "center"}}

def ts(title, targets, unit="short", desc="", stepped=False, stack=False, interval=None, mn=None, fill=10, thresholds=None):
    c = {"lineWidth": 1, "fillOpacity": fill, "showPoints": "never", "spanNulls": True,
         "lineInterpolation": "stepAfter" if stepped else "linear",
         "stacking": {"mode": "normal" if stack else "none", "group": "A"}}
    d = {"unit": unit, "custom": c}
    if mn is not None: d["min"] = mn
    if thresholds: d["thresholds"] = thresholds; c["thresholdsStyle"] = {"mode": "dashed"}
    p = {"type": "timeseries", "title": title, "description": desc, "targets": targets,
         "fieldConfig": {"defaults": d, "overrides": []},
         "options": {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["mean", "max", "lastNotNull"]},
                     "tooltip": {"mode": "multi", "sort": "desc"}}}
    if interval: p["interval"] = interval
    return p

def bar(title, targets, unit="bps", desc="", interval=None):
    p = {"type": "bargauge", "title": title, "description": desc, "targets": targets,
         "fieldConfig": {"defaults": {"unit": unit, "min": 0, "thresholds": thr(("blue", None))}, "overrides": []},
         "options": {"reduceOptions": {"calcs": ["mean"], "values": False}, "orientation": "horizontal",
                     "displayMode": "gradient", "showUnfilled": True}}
    if interval: p["interval"] = interval
    return p

def table(title, targets, overrides=None, hide=("Time",), desc="", sortby=None):
    p = {"type": "table", "title": title, "description": desc, "targets": targets,
         "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}}}, "overrides": overrides or []},
         "options": {"showHeader": True, "cellHeight": "sm"},
         "transformations": [{"id": "organize", "options": {"excludeByName": {h: True for h in hide}}}]}
    if sortby: p["options"]["sortBy"] = [{"displayName": sortby, "desc": False}]
    return p

def colored(name, mappings):
    return {"matcher": {"id": "byName", "options": name}, "properties": [
        {"id": "mappings", "value": mappings}, {"id": "custom.cellOptions", "value": {"type": "color-background"}}]}

def timeline(title, targets, mappings, desc="", interval=None):
    p = {"type": "state-timeline", "title": title, "description": desc, "targets": targets,
         "fieldConfig": {"defaults": {"mappings": mappings, "custom": {"fillOpacity": 80, "lineWidth": 0}}, "overrides": []},
         "options": {"mergeValues": True, "showValue": "never", "rowHeight": 0.85,
                     "legend": {"showLegend": False}, "tooltip": {"mode": "single"}}}
    if interval: p["interval"] = interval
    return p

def rate(field, mult=""):          # debit par seconde d'un compteur
    return 'non_negative_derivative(mean("%s"), 1s)%s' % (field, mult)

def per_host(field, alias="$tag_hostname", extra=""):
    return tgt('SELECT last("%s") FROM "dc" WHERE "%s" >= 0 AND %s AND $timeFilter GROUP BY "hostname"' % (field, field, HOSTF + extra), alias)

def sum_last(expr_field, flt, measurement="dc", group='"hostname"', fields=None):
    inner = 'SELECT %s AS "v" FROM "%s" WHERE %s AND $timeFilter GROUP BY %s' % (expr_field, measurement, flt, group)
    return 'SELECT sum("v") FROM (%s)' % inner

# ============ Vue d'ensemble
row("Vue d'ensemble")
add(stat("Noeuds SNMP", [tgt('SELECT count("u") FROM (SELECT last("uptime") AS "u" FROM "dc" WHERE "uptime" >= 0 AND $timeFilter AND time > now() - 1m GROUP BY "hostname")')],
         thresholds=thr(("red", None), ("orange", 5), ("green", 6)), nov="0", text="value",
         desc="Noeuds qui repondent en SNMP : noeuds vus durant la derniere minute. Attendu : 6 (2 spines, 2 leafs, 2 bordures)."), 3, 4)
add(stat("Sessions BGP", [tgt(sum_last('last("bgp_established")', '"bgp_established" >= 0'))],
         thresholds=thr(("red", None), ("orange", 12), ("green", 16)), nov="0", text="value",
         desc="Somme des voisins Established sur les 4 routeurs. Attendu : 16 (4 par routeur : 2 underlay eBGP + 2 overlay EVPN)."), 4, 4)
add(stat("SA IKE", [tgt(sum_last('last("ike_established")', '"ike_established" >= 0'))],
         thresholds=thr(("red", None), ("orange", 1), ("green", 2)), nov="0", text="value",
         desc="Une SA IKE par bordure (2 attendues)."), 3, 4)
add(stat("SA ESP", [tgt(sum_last('last("child_installed")', '"child_installed" >= 0'))],
         thresholds=thr(("red", None), ("orange", 1), ("green", 2)), nov="0", text="value",
         desc="Une SA enfant (ESP) par bordure (2 attendues). C'est elle qui chiffre le trafic des clients."), 3, 4)
add(stat("Interfaces DOWN", [tgt('SELECT count("l") FROM (SELECT last("ifOperStatus") AS "l" FROM "interface" WHERE "ifDescr" =~ /^eth[1-9]/ AND $timeFilter GROUP BY "hostname", "ifDescr") WHERE "l" = 2')],
         thresholds=thr(("green", None), ("red", 1)), nov="0", text="value",
         desc="Interfaces de donnees (eth1 et suivantes) dont l'etat SNMP est down."), 4, 4)
add(stat("Bloques (FW)", [tgt(sum_last('last("fw_forward_drop") + last("fw_tunnel_drop")', '"fw_forward_drop" >= 0'))],
         thresholds=thr(("green", None)), nov="0", text="value",
         desc="Paquets bloques par le pare-feu : cumul des paquets refuses par nftables entre les sites (forward + services du tunnel non autorises, par ex. tcp/8080). Remis a zero a chaque passage d'Ansible."), 3, 4)
add(stat("Routes EVPN", [tgt(sum_last('last("evpn_type2") + last("evpn_type3")', '"evpn_type2" >= 0'))],
         thresholds=thr(("red", None), ("green", 1)), nov="0", text="value",
         desc="Routes EVPN : somme des routes type 2 (MAC/IP) et type 3 (multicast inclusif) presentes dans les 4 RIB."), 4, 4)
add(stat("Uptime des noeuds", [tgt('SELECT last("uptime")/100 FROM "dc" WHERE "uptime" >= 0 AND %s AND $timeFilter GROUP BY "hostname"' % HOSTF, "$tag_hostname")],
         unit="s", thresholds=thr(("orange", None), ("green", 300)),
         desc="Temps depuis le demarrage de snmpd sur le noeud. Orange sous 5 minutes : le noeud (ou snmpd) vient de redemarrer."), 24, 3)

# ============ Fabric BGP / EVPN
row("Fabric : BGP et EVPN-VXLAN")
add(stat("Sessions BGP par routeur (attendu : 4)", [per_host("bgp_established")], thresholds=thr(("red", None), ("orange", 3), ("green", 4)), graph="area",
         desc="Voisins Established par routeur."), 8, 5)
add(ts("Sessions BGP dans le temps", [tgt('SELECT mean("bgp_established") FROM "dc" WHERE "bgp_established" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % HOSTF, "$tag_hostname")],
       stepped=True, mn=0, desc="Une chute montre la coupure d'un spine (resilience.sh) : les leafs perdent 2 voisins (underlay + EVPN), l'autre spine aussi cote EVPN."), 16, 5)
add(ts("Routes EVPN par type", [tgt('SELECT mean("evpn_type2") AS "type-2 MAC/IP", mean("evpn_type3") AS "type-3 multicast inclusif", mean("evpn_type5") AS "type-5 prefixe IP" FROM "dc" WHERE "evpn_type2" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % HOSTF, "$tag_hostname $col")],
       stepped=True, mn=0, fill=0, desc="Type 2 : MAC/IP annoncees. Type 3 : liste de flood (un VTEP par entree). Type 5 : toujours 0 ici, la maquette n'a pas de L3VNI/VRF."), 12, 8)
add(ts("MAC distantes apprises via EVPN / VNI actifs", [tgt('SELECT mean("evpn_macs") AS "MAC distantes", mean("evpn_vnis") AS "VNI" FROM "dc" WHERE "evpn_vnis" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % HOSTF, "$tag_hostname $col")],
       stepped=True, mn=0, fill=0, desc="MAC des clients de l'autre leaf, installees par BGP EVPN (neigh_suppress, pas d'apprentissage dataplane). Les spines n'ont pas de VNI."), 12, 8)
add(table("Resume du plan de controle (derniere valeur)",
          [tgt('SELECT last("bgp_established") AS "Voisins BGP", last("bgp_pfx_rx") AS "Prefixes recus", last("fib_bgp_routes") AS "Routes BGP en FIB", last("evpn_vnis") AS "VNI", last("evpn_macs") AS "MAC EVPN", last("evpn_type2") AS "Type-2", last("evpn_type3") AS "Type-3", last("evpn_type5") AS "Type-5" FROM "dc" WHERE "bgp_established" >= 0 AND %s AND $timeFilter GROUP BY "hostname"' % HOSTF, fmt="table")],
          hide=("Time",), sortby="hostname"), 24, 6)

# ============ Trafic
row("Trafic par interface")
add(ts("Debit entrant", [tgt('SELECT %s * 8 FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr" fill(null)' % (rate("ifHCInOctets"), HOSTF, IFF), "$tag_hostname $tag_ifDescr")],
       unit="bps", interval="10s", desc="Bits/s recus. Filtre : variables Noeud et Interface en haut."), 12, 8)
add(ts("Debit sortant", [tgt('SELECT %s * 8 FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr" fill(null)' % (rate("ifHCOutOctets"), HOSTF, IFF), "$tag_hostname $tag_ifDescr")],
       unit="bps", interval="10s"), 12, 8)
top = 'SELECT mean("r") FROM (SELECT %s * 8 AS "r" FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr") GROUP BY "hostname", "ifDescr"'
add(bar("Top interfaces : debit entrant moyen", [tgt(top % (rate("ifHCInOctets"), HOSTF, IFF), "$tag_hostname $tag_ifDescr")], interval="10s"), 12, 7)
add(bar("Top interfaces : debit sortant moyen", [tgt(top % (rate("ifHCOutOctets"), HOSTF, IFF), "$tag_hostname $tag_ifDescr")], interval="10s"), 12, 7)
add(ts("Paquets unicast par seconde (entrant / sortant)", [tgt('SELECT %s AS "in", %s AS "out" FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr" fill(null)' % (rate("ifHCInUcastPkts"), rate("ifHCOutUcastPkts"), HOSTF, IFF), "$tag_hostname $tag_ifDescr $col")],
       unit="pps", interval="10s"), 12, 8)
add(ts("Trafic BUM entrant (multicast + broadcast)", [tgt('SELECT %s AS "multicast", %s AS "broadcast" FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr" fill(null)' % (rate("ifHCInMulticastPkts"), rate("ifHCInBroadcastPkts"), HOSTF, IFF), "$tag_hostname $tag_ifDescr $col")],
       unit="pps", interval="10s", desc="ARP, annonces BGP/OSPF eventuelles et flood VXLAN : utile pour voir l'effet de neigh_suppress."), 12, 8)
add(ts("Erreurs et paquets abandonnes (par seconde)", [tgt('SELECT %s AS "erreurs in", %s AS "erreurs out", %s AS "discards in", %s AS "discards out" FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr" fill(null)' % (rate("ifInErrors"), rate("ifOutErrors"), rate("ifInDiscards"), rate("ifOutDiscards"), HOSTF, IFF), "$tag_hostname $tag_ifDescr $col")],
       unit="pps", interval="10s", mn=0, desc="Doit rester a 0. Une valeur non nulle indique un probleme de MTU ou de saturation."), 24, 6)

# ============ Interfaces
row("Etat des interfaces")
add(timeline("Etat des interfaces dans le temps", [tgt('SELECT last("ifOperStatus") FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY time($__interval), "hostname", "ifDescr" fill(previous)' % (HOSTF, IFF), "$tag_hostname $tag_ifDescr")],
             UPDOWN, interval="10s", desc="Vert : UP, rouge : DOWN. Visible : les interfaces de spine1 tombent pendant le test de resilience."), 10, 9)
add(table("Inventaire des interfaces",
          [tgt('SELECT last("ifOperStatus") AS "Etat", last("ifAdminStatus") AS "Admin", last("ifMtu") AS "MTU", last("ifHighSpeed") AS "Vitesse (Mb/s)" FROM "interface" WHERE %s AND %s AND $timeFilter GROUP BY "hostname", "ifDescr"' % (HOSTF, IFF), fmt="table")],
          overrides=[colored("Etat", UPDOWN), colored("Admin", UPDOWN)], sortby="hostname"), 14, 9)

# ============ VPN IPsec + pare-feu
row("VPN IPsec et pare-feu (bordures)")
add(stat("SA IKE", [per_host("ike_established", extra=" AND \"hostname\" =~ /^edge/")], thresholds=thr(("red", None), ("green", 1)),
         mappings=OKKO, text="value_and_name", desc="1 : la negociation IKEv2 a abouti."), 4, 4)
add(stat("SA ESP", [per_host("child_installed", extra=" AND \"hostname\" =~ /^edge/")], thresholds=thr(("red", None), ("green", 1)),
         mappings=OKKO, text="value_and_name", desc="1 : la SA enfant est installee, le trafic entre sites est chiffre."), 4, 4)
add(stat("Anciennete de la SA IKE", [per_host("ike_age", extra=" AND \"hostname\" =~ /^edge/")], unit="s", thresholds=thr(("orange", None), ("green", 60)),
         desc="Repart de 0 apres un ipsec restart (test de resilience) ou une renegociation."), 5, 4)
add(stat("Connexions suivies (conntrack)", [per_host("conntrack", extra=" AND \"hostname\" =~ /^edge/")], thresholds=thr(("blue", None)), graph="area",
         desc="Entrees dans la table de suivi de connexion du pare-feu (0 si le module n'est pas charge)."), 5, 4)
add(ts("SA IKE / ESP dans le temps", [tgt('SELECT mean("ike_established") AS "IKE", mean("child_installed") AS "ESP" FROM "dc" WHERE "ike_established" >= 0 AND "hostname" =~ /^edge/ AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)', "$tag_hostname $col")],
       stepped=True, mn=0, desc="Une chute montre un redemarrage ou une renegociation du tunnel."), 6, 4)
add(ts("Debit clair dans le tunnel vs trafic chiffre sur le WAN",
       [tgt('SELECT %s * 8 AS "tunnel (clair) edge-dc sortant" FROM "dc" WHERE "hostname" = \'edge-dc\' AND "ipsec_bytes_out" >= 0 AND $timeFilter GROUP BY time($__interval) fill(null)' % rate("ipsec_bytes_out"), "$col", ref="A"),
        tgt('SELECT %s * 8 AS "WAN (chiffre) edge-dc eth2 sortant" FROM "interface" WHERE "hostname" = \'edge-dc\' AND "ifDescr" = \'eth2\' AND $timeFilter GROUP BY time($__interval) fill(null)' % rate("ifHCOutOctets"), "$col", ref="B"),
        tgt('SELECT %s * 8 AS "tunnel (clair) edge-dc entrant" FROM "dc" WHERE "hostname" = \'edge-dc\' AND "ipsec_bytes_in" >= 0 AND $timeFilter GROUP BY time($__interval) fill(null)' % rate("ipsec_bytes_in"), "$col", ref="C"),
        tgt('SELECT %s * 8 AS "WAN (chiffre) edge-dc eth2 entrant" FROM "interface" WHERE "hostname" = \'edge-dc\' AND "ifDescr" = \'eth2\' AND $timeFilter GROUP BY time($__interval) fill(null)' % rate("ifHCInOctets"), "$col", ref="D")],
       unit="bps", interval="10s", fill=0,
       desc="Le WAN depasse le tunnel : en-tetes ESP + IP + keepalives IKE. Si le WAN etait en clair, les deux courbes seraient confondues."), 12, 8)
add(ts("Paquets dans le tunnel (par seconde)", [tgt('SELECT %s AS "entrant", %s AS "sortant" FROM "dc" WHERE "ipsec_pkts_in" >= 0 AND "hostname" =~ /^edge/ AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % (rate("ipsec_pkts_in"), rate("ipsec_pkts_out")), "$tag_hostname $col")],
       unit="pps", interval="10s", fill=0), 12, 8)
add(ts("Paquets refuses par le pare-feu (par seconde)", [tgt('SELECT %s AS "forward inter-sites" , %s AS "service non autorise (ex: tcp/8080)", %s AS "entree (WAN)" FROM "dc" WHERE "fw_forward_drop" >= 0 AND "hostname" =~ /^edge/ AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % (rate("fw_forward_drop"), rate("fw_tunnel_drop"), rate("fw_input_drop")), "$tag_hostname $col")],
       unit="pps", interval="10s", mn=0, desc="Politique drop par defaut. Les services bloques correspondent aux regles du test 'tcp/8080 bloque' de verify.sh."), 12, 8)
add(ts("Paquets refuses : cumul depuis la derniere application d'Ansible", [tgt('SELECT mean("fw_forward_drop") AS "forward", mean("fw_tunnel_drop") AS "services", mean("fw_input_drop") AS "entree" FROM "dc" WHERE "fw_forward_drop" >= 0 AND "hostname" =~ /^edge/ AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)', "$tag_hostname $col")],
       mn=0, fill=0), 12, 8)

# ============ Systeme et couche 3
row("Noeuds : couche 3 et ressources")
add(ts("Datagrammes IP routes (par seconde)", [tgt('SELECT %s FROM "dc" WHERE "ipForwDatagrams" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % (rate("ipForwDatagrams"), HOSTF), "$tag_hostname")],
       unit="pps", interval="10s", desc="Paquets que le noeud route (ipForwDatagrams) : spines, leafs (VXLAN) et bordures."), 8, 7)
add(ts("Messages ICMP (par seconde)", [tgt('SELECT %s AS "recus", %s AS "emis" FROM "dc" WHERE "icmpInMsgs" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % (rate("icmpInMsgs"), rate("icmpOutMsgs"), HOSTF), "$tag_hostname $col")],
       unit="pps", interval="10s", fill=0), 8, 7)
add(ts("TCP etablies / datagrammes UDP", [tgt('SELECT mean("tcpCurrEstab") AS "TCP etablies" FROM "dc" WHERE "tcpCurrEstab" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % HOSTF, "$tag_hostname $col", ref="A"),
                              tgt('SELECT %s AS "UDP recus/s" FROM "dc" WHERE "udpInDatagrams" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % (rate("udpInDatagrams"), HOSTF), "$tag_hostname $col", ref="B")],
       interval="10s", fill=0, desc="TCP : sessions SSH/BGP du noeud. UDP : SNMP, VXLAN (4789) et IKE (500/4500)."), 8, 7)
add(ts("CPU du conteneur (% d'un coeur)", [tgt('SELECT %s / 10000 FROM "dc" WHERE "cg_cpu_usec" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % (rate("cg_cpu_usec"), HOSTF), "$tag_hostname")],
       unit="percent", interval="10s", mn=0, desc="Lu dans le cgroup du conteneur (0 si le cgroup n'est pas lisible depuis le conteneur)."), 12, 7)
add(ts("Memoire du conteneur", [tgt('SELECT mean("cg_mem") FROM "dc" WHERE "cg_mem" >= 0 AND %s AND $timeFilter GROUP BY time($__interval), "hostname" fill(null)' % HOSTF, "$tag_hostname")],
       unit="bytes", mn=0, desc="Memoire utilisee par le conteneur (cgroup)."), 12, 7)

# ------------------------------------------------------------------ dashboard
dashboard = {
    "uid": "dc-lab", "title": "Maquette datacenter : fabric EVPN-VXLAN + VPN IPsec",
    "tags": ["gns3", "evpn", "ipsec"], "timezone": "browser", "schemaVersion": 39, "version": 3,
    "editable": True, "graphTooltip": 1, "refresh": "10s", "time": {"from": "now-30m", "to": "now"},
    "annotations": {"list": [
        {"name": "Annotations", "builtIn": 1, "enable": True, "hide": True, "iconColor": "rgba(0,211,255,1)", "type": "dashboard",
         "datasource": {"type": "grafana", "uid": "-- Grafana --"}},
        {"name": "Session BGP perdue", "enable": True, "iconColor": "red", "datasource": DS,
         "query": 'SELECT "bgp_established", "hostname" FROM "dc" WHERE "bgp_established" >= 0 AND "bgp_established" < 4 AND $timeFilter',
         "titleColumn": "hostname", "textColumn": "bgp_established", "tagsColumn": "hostname", "rawQuery": True},
        {"name": "Tunnel IPsec tombe", "enable": True, "iconColor": "orange", "datasource": DS,
         "query": 'SELECT "ike_established", "hostname" FROM "dc" WHERE "ike_established" >= 0 AND "ike_established" < 1 AND $timeFilter',
         "titleColumn": "hostname", "textColumn": "ike_established", "tagsColumn": "hostname", "rawQuery": True}]},
    "templating": {"list": [
        {"name": "host", "label": "Noeud", "type": "query", "datasource": DS, "refresh": 2, "includeAll": True, "multi": True,
         "allValue": ".*", "current": {"text": "All", "value": "$__all"}, "sort": 1,
         "query": 'SHOW TAG VALUES FROM "interface" WITH KEY = "hostname"'},
        {"name": "iface", "label": "Interface", "type": "query", "datasource": DS, "refresh": 2, "includeAll": True, "multi": True,
         "allValue": "eth[1-9].*", "current": {"text": "All", "value": "$__all"}, "sort": 1,
         "query": 'SHOW TAG VALUES FROM "interface" WITH KEY = "ifDescr" WHERE "hostname" =~ /^$host$/ AND "ifDescr" =~ /^eth/'}]},
    "panels": panels,
}
(ROOT / "grafana" / "dashboards" / "dc-lab.json").write_text(json.dumps(dashboard, indent=1, ensure_ascii=False) + "\n")
print("telegraf.conf et dc-lab.json generes (%d panneaux)" % sum(1 for p in panels if p["type"] != "row"))
