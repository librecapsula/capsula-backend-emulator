#!/bin/sh
set -e
apk add --no-cache dnsmasq >/dev/null
IP="${CAPSULA_DNS_TARGET:-}"
if [ -z "$IP" ]; then
  echo "dns: WARNING CAPSULA_DNS_TARGET не задан — отдаю 127.0.0.1 — укажите IP сервера в .env" >&2
  IP=127.0.0.1
fi
UPSTREAM="${CAPSULA_DNS_UPSTREAM:-1.1.1.1}"
CONF=/etc/dnsmasq.capsula.conf
HOSTS="$(echo "${CAPSULA_HOSTS:-vc.go.mail.ru s1-vc.go.mail.ru vc1.go.mail.ru voice-test2.ngx.openstack.go.devmail.ru vc1.go.devmail.ru}" | tr ',' ' ')"
{
  echo "no-resolv"
  echo "no-hosts"
  echo "server=$UPSTREAM"
  for H in $HOSTS; do
    echo "address=/$H/$IP"
  done
} > "$CONF"
echo "dnsmasq: [$HOSTS] -> $IP, upstream $UPSTREAM"
exec dnsmasq -k -C "$CONF"
