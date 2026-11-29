# Модель аккаунтов и устройств VK (Маруся / Капсула)

Источник: справка VK help.mail.ru/marusia (через marusia.vk.com → «Вопросы и ответы»), прочитано
в браузере 2026-11-22. Статьи: «Подключить колонку в первый раз», «Сбросить колонку…»,
«Ошибка Данная колонка привязана к другому аккаунту», «Дома», «Комнаты в умном доме»,
«Группы устройств», «Создание стереопары», «Семейный режим».

## Владение колонкой — один аккаунт
- Колонка привязывается к **одному VK ID** через приложение Маруси (Мои устройства → Подключить колонку;
  настройка по Bluetooth или звуком).
- «Настройками колонки можно управлять только на том смартфоне, где установлено приложение Маруси,
  привязанное к колонке. Но это не значит, что колонкой может пользоваться только владелец —
  Маруся в распоряжении любого, кто обратится к ней.»
- **Нет** приглашений, участников и ролей (это модель Яндекса: владелец + гости/администраторы).
- Колонку, привязанную к другому аккаунту, подключить нельзя: ошибка «Данная колонка привязана к
  другому аккаунту». Причина — предыдущий владелец «забыл отвязать свой аккаунт». Решение —
  сброс до заводских настроек (или отвязка владельцем).
- В прошивке состояние привязки при этом — `FAILED_WRONG_ACCOUNT_ID` (см. firmware/ONBOARDING.md).
  Точный код/текст ошибки облака на `attach_xtoken` не снят.

## Дома
- У аккаунта несколько домов (квартира, дача, у родителей). Создать (название, сразу комнаты и
  устройства), изменить название/состав, удалить, переключаться между домами.
- «Выключи свет в квартире» — команда на весь дом по имени.

## Комнаты
- Комната — местоположение устройства внутри дома. **Устройство может быть лишь в одной комнате.**
- Создать, переименовать, удалить; добавить устройство; переместить в другую комнату.
- Колонка в комнате → «включи здесь свет» относится к этой комнате.

## Группы устройств
- Именованный набор устройств (например, «Люстра» из нескольких ламп), заводится в выбранном доме.
- Создать, переименовать, удалить, добавить/убрать устройства. Управление голосом по имени группы.

## Стереопара
- Две **одинаковые** колонки (Капсула Мини / Mi Smart Speaker), **в одной комнате и одной сети Wi-Fi**.
- При создании выбирается **главная** колонка: в ней Маруся слушает и отвечает; её режимы и
  будильники применяются ко всей паре; только она показывает часы. Сменить главную — разъединить
  и создать заново. У пары есть название. «Разъединить стереопару» — в настройках любой из колонок.
- Поля в ответе VK `stereo`: `enabled, name, pair_id, master_id, mode(master), channel(front_left),
  volume, slave_id, slave_volume, slave_channel(front_right), auto_reconnect, mic_muted`.

## Ограничение контента (на устройство)
- Режимы: семейный, детский, «Узнавать детей», без ограничений. Выбираются для конкретного
  приложения или устройства (поля VK: `general.children_mode`, `safe_mode`).

## Что видно в протоколе колонки
- `general`: `home_id`, `room_id`, `groups` (у нашей колонки null/null/[]).
- `/account/devices`: `is_owned` у каждого устройства.

## Как это легло в эмулятор
См. emulator: таблицы домов/комнат/групп, привязка устройства к одному аккаунту,
отказ при привязке к чужому аккаунту, `general.home_id/room_id/groups` из БД.

## Цепочка привязки — из веб-клиента VK (marusia.vk.com/start, бандл _nuxt/125c2f1.js и a1a9cef.js)

Снято в браузере 2026-11-22. Клиент: `host=https://vc.go.mail.ru/`, `app_id=6463690` (приложение
Маруси в VK ID — тот же app_id, что в прошивке для upgrade_token).
Сессия веб-клиента: `capabilities=38069015611105591295`, `dialog_mode=mail_ru`, `isAnonymous=true`,
`device_id` из localStorage `marusia_device_id`, формат **`:c:w:mail_ru:<32 hex>`** (у колонки `:c:d:capsula_mini:`).
`setup_id = uuidv4().toUpperCase()` (для статистики).

### Вход (initSession)
1. `POST account/create_anonymous` ?<сессия>&with_secret=1 → `result{account_id, session_id, session_secret}`
2. `POST account/vk/exchange_silent_token` ?app_id=6463690&<сессия>&no_kw=1&token=<silent>&uuid=<uuid>
   → `result{access_token, user_id}` (VK access token; silent_token — легаси VK Connect,
   `id.vk.ru/auth?app_id=6463690&response_type=silent_token`)
3. `POST registration/by_vk` ?allow_rebind=true&allow_rebind_with_delete=true&vk_access_token=..&vk_user_id=..
   → `result{token}` (reg_token)
4. `POST registration/get_session` ?device_id=..&reg_token=..&with_secret=1
   → `result{account_id, session_id, session_secret}`; далее заголовок `Authorization: Bearer <session_secret>`.

### Привязка колонки звуком
5. `POST account/create_xtoken` ?session_id&device_id&timezone=<IANA браузера> → `result{xtoken}`
6. Звук: `{site}/api/voice-acoumodem?wifi_ssid=..&wifi_psk=..&xtoken=..&account_id=..&output_type=mp3`
   (генерирует сервер сайта; колонка декодирует аудиомодемом → SetupData).
7. Колонка: `POST account/attach_xtoken` ?xtoken_id=..&serial=.. (см. firmware/ONBOARDING.md).
8. Клиент опрашивает `GET account/info_xtoken` ?session_id&device_id&xtoken_id=<xtoken>;
   **`result.status == 3`** — колонка привязана, **`result.device_id`** — её id. Другие значения status не сняты.
9. Затем `GET device/vkmusic/subscription` ?id=<device_id> (промо-подписка).

### Активация по коду
`POST device/attach_ticket/resolve_code` ?session_id&device_id&code=<код>. В прошивке Капсулы Мини
(fw 44.90) путей `attach_ticket` нет — для неё этот способ не применяется.

### Прочие методы веб-клиента
`device/vkmusic/subscription` (GET статус / POST активировать ?id), `device/subscription/event`
(type=vkpay, action, target_device_id), `device/subscription/vkpay_item`, `device/subscription/vkpay_poll` (?tx),
`device/stat` (body `{events:[...]}`), `mobile_template/render` (body `{key:"subscription/v2/web"}`).

### Владелец при повторной привязке
Конфликт «привязана к другому аккаунту» отрабатывает **колонка**: состояние прошивки
`FAILED_WRONG_ACCOUNT_ID` — в `session.json` уже лежит другой account_id. Сброс стирает
`session.json`, поэтому после него привязка проходит. Значит, облако на `attach_xtoken` привязывает
колонку к аккаунту из xtoken (перехватывает у прежнего владельца).
