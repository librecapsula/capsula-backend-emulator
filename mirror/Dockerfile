FROM openresty/openresty:1.25.3.1-alpine
# openresty = nginx + LuaJIT + lua-resty-core, all we need for body logging
COPY nginx-mirror.conf /etc/nginx/conf.d/mirror.conf
# Remove default conf
RUN rm -f /etc/nginx/conf.d/default.conf
EXPOSE 80 443
CMD ["openresty", "-g", "daemon off;"]
