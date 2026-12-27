-- WebSocket-прокси с полным журналом кадров (/connect и любые Upgrade: websocket).
--
-- Колонка ⇄ mirror ⇄ upstream (VK или эмулятор). Рукопожатие с upstream делаем
-- сами на сыром сокете: заголовки колонки уходят как есть (включая её
-- Sec-WebSocket-Key), ответ upstream (статус и заголовки) возвращается колонке.
-- Отказ upstream (401/4xx/5xx) отдаётся колонке тем же статусом и телом.
--
-- Каждый кадр — строка в /logs/mirror/YYYY-MM-DD.jsonl:
--   {"ts","type":"ws","rid","device_id","dir":"up|down","op","fin","size","body":{json|text|b64}}
--   up   = колонка → сервер, down = сервер → колонка
-- Плюс события "ws_open" (с заголовками ответа upstream) и "ws_close" (итоги).

local cjson = require "cjson.safe"
local proto = require "resty.websocket.protocol"

local M = {}

local LOG_DIR = "/logs/mirror"
local MAX_FRAME = 16 * 1024 * 1024
local IDLE_TIMEOUT = 3600 * 1000  -- мс: столько ждём кадр, прежде чем считать сокет мёртвым


local HOP = {
    ["host"] = true, ["content-length"] = true, ["transfer-encoding"] = true,
}

local function body_max()
    return tonumber(ngx.var.capsula_log_body_max) or 65536
end

local function now_iso()
    local t = ngx.now()
    return os.date("!%Y-%m-%dT%H:%M:%S", math.floor(t)) .. string.format(".%03dZ", math.floor((t % 1) * 1000))
end

local function write(rec)
    local line = cjson.encode(rec)
    if not line then return end
    local fh = io.open(LOG_DIR .. "/" .. ngx.today() .. ".jsonl", "a")
    if fh then
        fh:write(line, "\n")
        fh:close()
    end
end

local function body_repr(data, op)
    if not data or #data == 0 then return nil end
    local max = body_max()
    local r = {}
    local chunk = data
    if #data > max then
        chunk = data:sub(1, max)
        r.truncated = true
    end
    if op == "text" or (op ~= "binary" and not chunk:find("[%z\1-\8\11\12\14-\31]")) then
        if not r.truncated then
            local j = cjson.decode(chunk)
            if type(j) == "table" then r.json = j; return r end
        end
        if not chunk:find("[%z\1-\8\11\12\14-\31]") then r.text = chunk; return r end
    end
    r.b64 = ngx.encode_base64(chunk)
    return r
end

local function first(v)
    if type(v) == "table" then return v[1] end
    return v
end

-- разбор URL upstream: ws://host:port или wss://host:port
local function upstream_target()
    if ngx.var.capsula_backend == "vk" then
        return "wss", ngx.var.real_host, 443, ngx.var.ssl_server_name
    end
    return "ws", "emulator", 8080, nil
end

local function connect_upstream(rid)
    local scheme, host, port, sni = upstream_target()
    local sock = ngx.socket.tcp()
    sock:settimeout(10000)
    local ok, err = sock:connect(host, port)
    if not ok then return nil, "connect " .. host .. ":" .. port .. ": " .. tostring(err) end
    if scheme == "wss" then
        ok, err = sock:sslhandshake(nil, sni or host, false)
        if not ok then return nil, "tls: " .. tostring(err) end
    end

    -- запрос рукопожатия: строка запроса и заголовки колонки как есть
    local hdrs = ngx.req.get_headers(200, true)  -- raw-имена заголовков
    local lines = { ngx.req.get_method() .. " " .. ngx.var.request_uri .. " HTTP/1.1" }
    local host_hdr = (scheme == "wss") and (ngx.var.ssl_server_name or host) or (host .. ":" .. port)
    lines[#lines + 1] = "Host: " .. host_hdr
    for name, val in pairs(hdrs) do
        if not HOP[name:lower()] then
            if type(val) == "table" then
                for _, v in ipairs(val) do lines[#lines + 1] = name .. ": " .. v end
            else
                lines[#lines + 1] = name .. ": " .. val
            end
        end
    end
    if scheme == "ws" then
        lines[#lines + 1] = "X-Capsula-Rid: " .. rid
    end
    local req = table.concat(lines, "\r\n") .. "\r\n\r\n"
    ok, err = sock:send(req)
    if not ok then return nil, "send handshake: " .. tostring(err) end

    local reader = sock:receiveuntil("\r\n\r\n")
    local head, rerr = reader()
    if not head then return nil, "read handshake: " .. tostring(rerr) end

    local status = tonumber(head:match("^HTTP/1%.%d (%d%d%d)"))
    local resp_headers = {}
    for line in head:gmatch("[^\r\n]+") do
        local k, v = line:match("^([^:]+):%s*(.*)$")
        if k then
            local lk = k:lower()
            if resp_headers[lk] then
                if type(resp_headers[lk]) ~= "table" then resp_headers[lk] = { resp_headers[lk] } end
                table.insert(resp_headers[lk], v)
            else
                resp_headers[lk] = v
            end
        end
    end
    return sock, nil, status, resp_headers, head
end

local function read_body(sock, headers)
    local len = tonumber(first(headers["content-length"]) or "")
    if len and len > 0 then
        sock:settimeout(5000)
        return sock:receive(len)
    end
    return ""
end

-- Свой разбор кадра: возвращает fin, opcode, masked, payload (размаскированный).
-- Нужен, чтобы пересылать кадр с той же маскировкой: колонка (fw 44.90) шлёт
-- кадры БЕЗ маски (нарушение RFC 6455), VK это принимает — повторяем как есть.
local bit = require "bit"
local band, bxor, lshift = bit.band, bit.bxor, bit.lshift
local byte, char, sub, concat = string.byte, string.char, string.sub, table.concat

local function read_frame(sock)
    local hdr, err = sock:receive(2)
    if not hdr then return nil, err end
    local b1, b2 = byte(hdr, 1, 2)
    local fin = band(b1, 0x80) ~= 0
    local opcode = band(b1, 0x0f)
    local masked = band(b2, 0x80) ~= 0
    local len = band(b2, 0x7f)
    if len == 126 then
        local ext, e2 = sock:receive(2)
        if not ext then return nil, e2 end
        local x1, x2 = byte(ext, 1, 2)
        len = lshift(x1, 8) + x2
    elseif len == 127 then
        local ext, e2 = sock:receive(8)
        if not ext then return nil, e2 end
        len = 0
        for i = 1, 8 do len = len * 256 + byte(ext, i) end
    end
    if len > MAX_FRAME then return nil, "frame too big: " .. len end
    local key
    if masked then
        key, err = sock:receive(4)
        if not key then return nil, err end
    end
    local payload = ""
    if len > 0 then
        payload, err = sock:receive(len)
        if not payload then return nil, err end
        if masked then
            local k = { byte(key, 1, 4) }
            local out = {}
            for i = 1, len do
                out[i] = char(bxor(byte(payload, i), k[(i - 1) % 4 + 1]))
            end
            payload = concat(out)
        end
    end
    return { fin = fin, opcode = opcode, masked = masked, payload = payload }
end

local OPNAMES = { [0x0] = "continuation", [0x1] = "text", [0x2] = "binary",
                  [0x8] = "close", [0x9] = "ping", [0xA] = "pong" }

function M.run()
    local rid = ngx.var.request_id
    local args = ngx.req.get_uri_args(200)
    local dev = first(args.device_id)

    local usock, err, status, uheaders, rawhead = connect_upstream(rid)
    if not usock then
        write({ ts = now_iso(), type = "ws_error", rid = rid, device_id = dev, error = err })
        ngx.status = 502
        ngx.say("upstream websocket failed")
        return ngx.exit(502)
    end

    if status ~= 101 then
        -- отказ upstream: отдаём колонке как есть
        local body = read_body(usock, uheaders) or ""
        usock:close()
        write({ ts = now_iso(), type = "ws_reject", rid = rid, device_id = dev,
                status = status, resp_headers = uheaders, body = body_repr(body, nil) })
        ngx.status = status or 502
        for k, v in pairs(uheaders) do
            if k ~= "content-length" and k ~= "connection" and k ~= "transfer-encoding" then
                ngx.header[k] = v
            end
        end
        ngx.print(body)
        return ngx.exit(ngx.status)
    end

    -- 101 от upstream: переносим его заголовки колонке
    for k, v in pairs(uheaders) do
        if k ~= "connection" and k ~= "content-length" and k ~= "server" then
            ngx.header[k] = v
        end
    end
    ngx.status = 101
    local ok, serr = ngx.send_headers()
    if not ok then usock:close(); return ngx.exit(444) end
    ngx.flush(true)
    local csock, cerr = ngx.req.socket(true)
    if not csock then usock:close(); return ngx.exit(444) end

    csock:settimeout(IDLE_TIMEOUT)
    usock:settimeout(IDLE_TIMEOUT)

    write({ ts = now_iso(), type = "ws_open", rid = rid, device_id = dev,
            backend = ngx.var.capsula_backend, uri = ngx.var.request_uri,
            req_headers = ngx.req.get_headers(200), resp_headers = uheaders })

    local stats = { up = { frames = 0, bytes = 0 }, down = { frames = 0, bytes = 0 } }
    local ended = {}   -- dir → причина завершения

    -- src → dst. Колонка обязана маскировать свои кадры (up), сервер — нет (down);
    -- при пересылке маскируем только то, что уходит upstream-у.
    local function pump(src, dst, dir)
        local cur_op  -- тип сообщения для continuation-кадров
        while true do
            local fr, ferr = read_frame(src)
            if not fr then
                ended[dir] = "recv: " .. tostring(ferr)
                return
            end
            local typ = OPNAMES[fr.opcode] or ("op" .. fr.opcode)
            if fr.opcode == 0x1 or fr.opcode == 0x2 then cur_op = typ end
            local payload = fr.payload
            local s = stats[dir]
            s.frames = s.frames + 1
            s.bytes = s.bytes + #payload
            local rec = { ts = now_iso(), type = "ws", rid = rid, device_id = dev, dir = dir,
                          op = typ, fin = fr.fin, masked = fr.masked, size = #payload }
            if typ == "close" then
                if #payload >= 2 then
                    rec.code = byte(payload, 1) * 256 + byte(payload, 2)
                    if #payload > 2 then rec.reason = sub(payload, 3) end
                end
            elseif typ == "continuation" then
                rec.body = body_repr(payload, cur_op)
            elseif typ ~= "ping" and typ ~= "pong" then
                rec.body = body_repr(payload, typ)
            elseif #payload > 0 then
                rec.body = body_repr(payload, "binary")
            end
            write(rec)
            local frame = proto.build_frame(fr.fin, fr.opcode, #payload, payload, fr.masked)
            local sent, werr = dst:send(frame)
            if not sent then
                ended[dir] = "send: " .. tostring(werr)
                return
            end
            if typ == "close" then
                ended[dir] = "close"
                return
            end
        end
    end

    local up = ngx.thread.spawn(pump, csock, usock, "up")
    local down = ngx.thread.spawn(pump, usock, csock, "down")

    ngx.thread.wait(up, down)
    local first_dir = ended.up and "up" or "down"
    local other = first_dir == "up" and down or up
    if ended[first_dir] == "close" then
        -- дать второй стороне ответить своим close (до 3 с)
        local timer = ngx.thread.spawn(function() ngx.sleep(3) end)
        ngx.thread.wait(other, timer)
        ngx.thread.kill(timer)
    end
    ngx.thread.kill(other)
    usock:close()

    write({ ts = now_iso(), type = "ws_close", rid = rid, device_id = dev,
            closed_by = first_dir == "up" and "speaker" or "server",
            up_end = ended.up, down_end = ended.down,
            duration_s = math.floor(ngx.now() - ngx.req.start_time()),
            up = stats.up, down = stats.down })
    return ngx.exit(ngx.OK)
end

return M
