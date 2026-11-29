#!/bin/sh
# Генерирует nftables-правила для роутера (OpenWRT / любой Linux с nft), которые
# заворачивают трафик колонок на capsula-backend. Ничего не применяет сам —
# печатает скрипт, который можно отдать роутеру:
#
#   SPEAKERS="192.168.9.158" SERVER=192.168.9.126 scripts/router-nft.sh | ssh root@192.168.9.1 sh
#   SPEAKERS="10.0.0.20 10.0.0.21" SERVER=10.0.0.5 DNS=0 scripts/router-nft.sh > rules.sh
#   ... PERSIST=1 — сохранить в /etc/capsula-nft.sh и вызвать из /etc/rc.local (переживёт ребут)
#
# Параметры (env):
#   SPEAKERS    IP колонок через пробел (обязательно; пусто = ВСЕ клиенты LAN — осторожно)
#   SERVER      IP хоста с capsula-backend (обязательно)
#   HTTPS_PORT  порт mirror на сервере            (по умолч. 443)
#   DNS         1 — заворачивать DNS колонки на сервер (по умолч. 0: хватает DNAT 443)
#   DNS_PORT    порт dns-контейнера на сервере     (по умолч. 1053)
#   TABLE       имя таблицы                        (по умолч. capsula)
#   PERSIST     1 — сохранить правила, чтобы пережили ребут
#   DROP_OLD    имена старых таблиц inet для удаления (напр. "marusia_dns")
set -e
: "${SERVER:?SERVER=<IP сервера> обязателен}"
HTTPS_PORT="${HTTPS_PORT:-443}"
DNS="${DNS:-0}"
DNS_PORT="${DNS_PORT:-1053}"
TABLE="${TABLE:-capsula}"
PERSIST="${PERSIST:-0}"

if [ -n "$SPEAKERS" ]; then
  SET="{ $(echo $SPEAKERS | sed 's/ /, /g') }"
  MATCH="ip saddr $SET"
else
  MATCH=""
  echo "# WARNING: SPEAKERS не задан — правила для ВСЕХ клиентов LAN" >&2
fi

GEN="$(cat <<NFT
set -e
for T in $TABLE ${DROP_OLD:-}; do nft delete table inet \$T 2>/dev/null || true; done
nft -f - <<'RULES'
table inet $TABLE {
  chain prerouting {
    type nat hook prerouting priority dstnat; policy accept;
    $MATCH ip daddr != $SERVER tcp dport 443 dnat ip to $SERVER:$HTTPS_PORT
NFT
if [ "$DNS" = "1" ]; then
cat <<NFT
    $MATCH udp dport 53 dnat ip to $SERVER:$DNS_PORT
    $MATCH tcp dport 53 dnat ip to $SERVER:$DNS_PORT
NFT
fi
cat <<NFT
  }
  chain postrouting {
    type nat hook postrouting priority srcnat; policy accept;
    # колонка и сервер в одной L2-сети: без SNAT ответ сервера пошёл бы колонке
    # напрямую, мимо conntrack роутера, и TCP не сошёлся бы
    ip daddr $SERVER $MATCH masquerade
  }
}
RULES
echo "capsula: rules for [${SPEAKERS:-ALL}] -> $SERVER:$HTTPS_PORT (dns=$DNS) loaded"
NFT
)"
echo "$GEN"
echo "nft list table inet $TABLE"
if [ "$PERSIST" = "1" ]; then
  # OpenWRT: /etc/nftables.d/* вставляется ВНУТРЬ table fw4 — отдельную таблицу
  # туда класть нельзя. Поэтому сохраняем скрипт и зовём его из rc.local.
  echo "cat > /etc/capsula-nft.sh <<'CAPSULA_EOF'"
  echo "$GEN"
  echo "CAPSULA_EOF"
  echo "chmod +x /etc/capsula-nft.sh"
  echo "grep -q capsula-nft.sh /etc/rc.local || sed -i '/^exit 0/i sh /etc/capsula-nft.sh' /etc/rc.local"
  echo "echo 'persisted: /etc/capsula-nft.sh (rc.local)'"
fi
