# VK ID — Справочник методов API (OAuth 2.1 + PKCE)

Источник: https://id.vk.ru/about/business/go/docs/ru/vkid/latest/vk-id/connection/api-description
(прочитано в браузере 2026-11-22). Это **VK ID** — авторизация пользователя (`id.vk.ru`),
**не** облако Маруси (`vc.go.mail.ru`). Связь — внизу.

## Общее
- Авторизация 2.1, обязателен **PKCE** (`code_verifier` → `code_challenge = BASE64URL(SHA256(code_verifier))`, method `S256`).
- `code_verifier`: 43–128 символов из `a-z A-Z 0-9 _ -`, новый на каждый запрос. В одном запросе `code_verifier` и `code_challenge` вместе запрещены.
- `state`: ≥32 символа `a-z A-Z 0-9 _ -`, возвращается без изменений, сверяется.
- На Web токен передавать **только в теле**, `content-type: application/x-www-form-urlencoded`
  (токен в заголовке → preflight OPTIONS → основной запрос не уйдёт; JSON — та же ошибка).
- Лимиты: конфиденциальные приложения — 120 000 запросов/сутки на приложение; публичные — 15 000/сутки на IP.
- Приложения: **публичные** (без `service_token`) и **конфиденциальные** (с `service_token` из настроек).

## Методы

### 1. GET /authorize — код подтверждения + форма разрешений
```
GET https://id.vk.ru/authorize?response_type=code
  &client_id=<app id>&redirect_uri=<url>&state=<rand≥32>
  &code_challenge=<...>&code_challenge_method=S256
  &[scope=<через пробел>]&[prompt=]&[provider=vkid|ok_ru|mail_ru]&[lang_id=0]&[scheme=light|dark]
```
- `prompt`: пусто | `none` (без взаимодействия; иначе `login_required`/`interaction_required`) | `login` | `consent`. `none` — только один, без комбинаций.
- `scope` по умолчанию `vkid.personal_info` (фамилия, имя, пол, фото, дата рождения).
- `lang_id`: RUS=0, UKR=1, ENG=3, SPA=4, GERMAN=6, POL=15, FRA=16, TURKEY=82.
- Успех (redirect): `?code=<...>&device_id=<...>&state=<...>`. **Код живёт 10 минут.**
- Ошибка: `{"error", "error_description"}`.

### 2. POST /oauth2/auth — обмен на токены (только POST, form-urlencoded)
grant_type = **authorization_code**:
```
grant_type=authorization_code&code_verifier=<...>&redirect_uri=<...>&code=<...>
  &client_id=<...>&device_id=<...>&state=<...>&[service_token=<конфид.>]&[ip=<...>]
```
grant_type = **refresh_token** (инвалидирует прежнюю пару):
```
grant_type=refresh_token&refresh_token=<...>&client_id=<...>&device_id=<...>&state=<...>&[scope=][&service_token][&ip]
```
Успех:
```json
{"refresh_token":"...","access_token":"...","id_token":"<JWT>",
 "token_type":"Bearer","expires_in":<сек>,"user_id":<int>,"state":"...","scope":"..."}
```
**`token_type` по умолчанию `Bearer`. Access token живёт 1 час.** (у refresh-ответа `id_token` нет.)
Некорректные `grant_type`/`response_type` → 404 NOT FOUND.

### 3. POST /oauth2/revoke — отозвать разрешения
`client_id` + `access_token` → `{"response": 0|1}`.

### 4. POST /oauth2/logout — завершить сессию
`client_id` + `access_token` → `{"response": 0|1}`. При завершении — инвалидировать токены.

### 5. POST /oauth2/public_info — маскированные данные по id_token
`client_id` + `id_token` →
```json
{"user":{"user_id","first_name","last_name":"<первая буква>","phone":"<маск>","avatar","email":"<маск>"}}
```

### 6. POST /oauth2/user_info — немаскированные данные по access_token
Набор полей зависит от scope в токене (`phone`/`email` — только с правами `phone`/`email`).
```json
{"user":{"user_id","first_name","last_name","avatar","sex":<0|1|2>,"verified":<bool>,"birthday","phone?","email?"}}
```
`sex`: 1 — женский, 2 — мужской, 0 — не указан. `avatar` — ссылка, размер через query `as`/`cs`.

Ошибки всех методов: `{"error","error_description",["state"]}`.

## Связь с нашим проектом (vc.go.mail.ru / колонка)

- Это авторизация **телефона**, идёт мимо колонки — поэтому в журнале mirror её нет.
- Поток: телефон → VK ID (`authorize` → `oauth2/auth`) получает `access_token` пользователя →
  передаёт его в облако Маруси → `vc.go.mail.ru/account/attach_xtoken` (xtoken → сессия колонки)
  и `account/vk/upgrade_token` (→ VK-токен для навыков). Ровно то, что описывал Spark.
- **Подтверждено:** `token_type: "Bearer"` в токен-ответе VK — значит и наш `account/vk/upgrade_token`
  с `token_type:"Bearer"` верен (см. [[account_vk_upgrade_token]]).

## Для публичного сервера с учётками

Если делать «вход через VK ID» — это OAuth 2.1 + PKCE по этим 6 методам (нужно своё приложение в VK,
`client_id` + `service_token`). Если делать свою авторизацию — отдавать ответ в том же формате
(`access_token`/`refresh_token`/`id_token`/`token_type:Bearer`/`expires_in`/`user_id`/`scope`),
чтобы приложение и колонка не видели разницы.

## Коды ошибок (точно со страницы, развёрнутые accordion'ы)

Формат: `{"error", "error_description"}`, для public_info/user_info-ошибок добавляется `"state"`.

| error | смысл | где |
|---|---|---|
| `invalid_request` | не все параметры / параметр дважды / некорректные значения | authorize, auth, public_info |
| `invalid_scope` | некорректный scope | authorize |
| `invalid_client` | приложение по client_id не найдено или заблокировано | auth, revoke, logout, public_info |
| `invalid_token` | access token не передан / не провалидирован / истёк | auth, revoke, logout, user_info |
| `invalid_id_token` | id_token не передан / не провалидирован | public_info |
| `access_denied` | пользователь заблокирован или удалён | authorize |
| `login_required` | `prompt=none`, пользователь не вошёл в VK ID | authorize |
| `interaction_required` | `prompt=none`, пользователь не давал разрешений | authorize |
| `server_error` | внутренняя ошибка (500 Internal Server Error) | все |

## Реализация в эмуляторе (сверено с этим документом)

Модуль `emu/oauth.py` (PKCE S256, JWT HS256 для id_token, сроки), хранилище
`emu/storage/oauth.py` (таблицы `oauth_clients/codes/tokens`, миграция 0008),
обработчики `emu/oauth_handlers.py`. Эндпоинты:

| Путь | Метод | Статус |
|---|---|---|
| `/authorize` | GET (форма входа+согласия), POST (логин → code, redirect с `code&device_id&state`) | ✓ |
| `/oauth2/auth` | POST, `authorization_code` и `refresh_token`; PKCE S256; неизвестный grant → 404 | ✓ |
| `/oauth2/revoke` | POST → `{"response":1}` | ✓ |
| `/oauth2/logout` | POST → `{"response":1}` | ✓ |
| `/oauth2/public_info` | POST по `id_token` → маскированные данные | ✓ |
| `/oauth2/user_info` | POST по `access_token`; `phone`/`email` только при наличии прав | ✓ |

Соответствие доке, проверено тестами: все поля токен-ответа и их порядок
(`refresh_token, access_token, id_token, token_type, expires_in, user_id, state, scope`),
`token_type=Bearer`, `expires_in=3600`, код живёт 10 мин, refresh после обмена инвалидируется,
коды ошибок (`invalid_request/invalid_client/invalid_token/invalid_id_token/access_denied/...`),
маскирование last_name/phone/email в public_info.

**Регистрация** — как у VK ID, отдельного API-метода нет: она часть шага «пользователь проходит
аутентификацию» на `/authorize`. Форма `/authorize?...&mode=signup` (имя, фамилия, логин, пароль) →
`action=signup` создаёт пользователя и сразу продолжает согласие и выдачу code. Ошибки формы:
занятый логин, пароль < 8 символов, нет имени, логин не по шаблону `[A-Za-z0-9_.@+-]{3,64}`.
Отличие от VK ID: у VK вход по телефону + SMS, у нас — логин и пароль (SMS-шлюза нет).
`POST /admin/users` остаётся только для администратора.

**Данные пользователя** берутся из `users.vk_profile` (POST `/admin/users/vk_profile`):
`first_name, last_name, sex, bdate→birthday, mobile_phone→phone, email, avatar, verified`.
**Клиенты** — `/admin/oauth/clients` (GET список, POST создать {client_id, redirect_uris,
scopes, confidential}; для confidential генерируется `service_token`).
**id_token** несёт claim `uid` (внутренний user_id) для резолва профиля в public_info; `sub` — числовой VK user_id.

Отличие от боевого VK ID (осознанное): подпись id_token — HS256 на `CAPSULA_OAUTH_SECRET`
(у VK — RS256 с публичным JWKS); для эмулятора, который сам и выдаёт, и проверяет, достаточно.
