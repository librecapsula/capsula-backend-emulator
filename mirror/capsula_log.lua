-- Полный журнал трафика колонки: одна JSON-строка на запрос.
-- Файлы: /logs/mirror/YYYY-MM-DD.jsonl (UTC). Ротацию/сжатие/удаление делает entrypoint.sh.
--
-- Запись:
--   ts, rid (= $request_id), ms, backend (emulator|vk), src, sni, method, uri, path,
--   device_id, status,
--   req  {headers, body}, resp {headers, body},
--   upstream {addr, status, ms}
-- body: {size, json|text|b64, truncated?}; аудио — только size.

local cjson = require "cjson.safe"
cjson.encode_empty_table_as_object(true)
cjson.encode_escape_forward_slash(false)

local M = {}

local LOG_DIR = "/logs/mirror"

local function body_max()
    return tonumber(ngx.var.capsula_log_body_max) or 65536
end

local function is_audio(ct)
    ct = (ct or ""):lower()
    return ct:find("audio", 1, true) ~= nil
end

local BIN_CT = { "octet", "msgpack", "protobuf", "grpc", "image", "binary", "zip" }

local function looks_binary(ct, data)
    ct = (ct or ""):lower()
    for _, b in ipairs(BIN_CT) do
        if ct:find(b, 1, true) then return true end
    end
    -- управляющие байты (кроме \t \n \r) → бинарь
    return data:find("[%z\1-\8\11\12\14-\31]") ~= nil
end

local function body_repr(data, ct)
    if not data or #data == 0 then return nil end
    local max = body_max()
    local r = { size = #data }
    if is_audio(ct) then return r end
    local chunk = data
    if #data > max then
        chunk = data:sub(1, max)
        r.truncated = true
    end
    if looks_binary(ct, chunk) then
        r.b64 = ngx.encode_base64(chunk)
        return r
    end
    if not r.truncated then
        local j = cjson.decode(chunk)
        if type(j) == "table" then
            r.json = j
            return r
        end
    end
    r.text = chunk
    return r
end

-- access-фаза: запомнить заголовки и тело запроса
function M.access()
    local ctx = ngx.ctx
    ctx.req_headers = ngx.req.get_headers(200)
    local h = ctx.req_headers
    local ct = h["content-type"] or ""
    if type(ct) == "table" then ct = ct[1] end
    ctx.req_ct = ct
    -- gRPC и WebSocket — потоковые: тело не читаем
    if ct:find("application/grpc", 1, true) or (h["upgrade"] or "") ~= "" then
        return
    end
    -- HTTP/2 без content-length (обычный GET из curl или браузера): read_body()
    -- в lua-nginx падает с ошибкой, и клиент получает 500. Тело не журналируем.
    if ngx.req.http_version() >= 2 and not h["content-length"] then
        return
    end
    ngx.req.read_body()
    local data = ngx.req.get_body_data()
    if not data then
        local f = ngx.req.get_body_file()
        if f then
            local fh = io.open(f, "rb")
            if fh then
                data = fh:read(body_max() + 1)
                fh:close()
            end
        end
    end
    ctx.req_body = data
end

-- body_filter: копить тело ответа до лимита
function M.body_filter()
    local chunk = ngx.arg[1]
    if not chunk or chunk == "" then return end
    local ctx = ngx.ctx
    local max = body_max() + 1
    ctx.resp_len = (ctx.resp_len or 0) + #chunk
    local have = ctx.resp_have or 0
    if have >= max then return end
    ctx.resp_parts = ctx.resp_parts or {}
    local part = chunk
    if have + #part > max then part = part:sub(1, max - have) end
    table.insert(ctx.resp_parts, part)
    ctx.resp_have = have + #part
end

local function num(v)
    return tonumber(v)
end

-- log-фаза: собрать запись и дописать в файл дня
function M.log()
    local ctx = ngx.ctx
    local args = ngx.req.get_uri_args(200)
    local resp_headers = ngx.resp.get_headers(200)
    local resp_ct = resp_headers["content-type"]
    if type(resp_ct) == "table" then resp_ct = resp_ct[1] end

    local resp_body = nil
    if ctx.resp_parts then
        resp_body = body_repr(table.concat(ctx.resp_parts), resp_ct)
        if resp_body and ctx.resp_len and ctx.resp_len > resp_body.size then
            resp_body.size = ctx.resp_len
            resp_body.truncated = true
        end
    end

    local dev = args.device_id
    if type(dev) == "table" then dev = dev[1] end

    local rec = {
        ts = ngx.var.time_iso8601,
        rid = ngx.var.request_id,
        ms = math.floor((ngx.now() - ngx.req.start_time()) * 1000 + 0.5),
        backend = ngx.var.capsula_backend,
        src = ngx.var.remote_addr,
        sni = ngx.var.ssl_server_name,
        method = ngx.req.get_method(),
        uri = ngx.var.request_uri,
        path = ngx.var.uri,
        device_id = dev,
        status = ngx.status,
        req = {
            headers = ctx.req_headers or ngx.req.get_headers(200),
            body = body_repr(ctx.req_body, ctx.req_ct),
        },
        resp = {
            headers = resp_headers,
            body = resp_body,
        },
        upstream = {
            addr = ngx.var.upstream_addr,
            status = num(ngx.var.upstream_status),
            ms = num(ngx.var.upstream_response_time),
        },
    }

    local line = cjson.encode(rec)
    if not line then return end
    local fh = io.open(LOG_DIR .. "/" .. ngx.today() .. ".jsonl", "a")
    if fh then
        fh:write(line, "\n")
        fh:close()
    end
end

return M
