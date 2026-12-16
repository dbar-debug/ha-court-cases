# Court Cases — інтеграція Home Assistant

Custom-інтеграція Home Assistant (HACS), яка показує дані з
[court-cases-app](https://github.com/dbar-debug/court-cases-app):
справи з особистого кабінету суду, заплановані засідання (як
календар) та перевірку за реєстром боржників / АСВП (виконавчі
провадження).

**Не залежить від живого бекенду.** Інтеграція сама нічого не логінить
через КЕП — вона лише читає статичний JSON-файл (`/ha/snapshot.json`),
який окремий systemd-таймер бекенду (`export_ha_snapshot.py` +
`server/ha-snapshot.timer`, кожні 2 год) пише, а звичайний nginx
роздає як статику (захищена токеном у query, не КЕП-токеном бекенду).
Якщо в момент опитування бекенд (FastAPI/Playwright/КЕП) не запущений
— це не заважає, бо до нього взагалі не звертаються. Деталі
архітектури — у `court-cases-app/README.md`, розділ «Home Assistant».

## Що дає

- **Calendar `calendar.sudovi_zasidannya`** — заплановані засідання
  по всіх ваших справах; відкривається як звичайний календар HA
  (дашборд, автоматизації, нагадування).
- **Сенсор «Активні справи»** — кількість справ + список (номер, суд, статус).
- **Сенсор «Найближче засідання»** — дата/час (`device_class: timestamp`)
  + суд, судді, зала, учасники.
- **Сенсор «Виконавчі провадження»** — кількість записів по вашому ПІБ
  у Єдиному реєстрі боржників/АСВП + деталі (номер ВП, стан, стягувач,
  виконавець).
- **Сенсор на кожну справу** (`sensor.sprava_<номер>`) — статус, суд,
  суддя, дата, номер провадження, посилання.

## Вимоги

- Розгорнутий `court-cases-app` з налаштованим `ha-snapshot.timer` і
  nginx-локацією `/ha/` (allow-список IP включає цей Home Assistant) —
  див. `court-cases-app/README.md`, розділ «Home Assistant».
- Home Assistant 2024.1+.

## Встановлення

### Через HACS (рекомендовано)

1. HACS → три крапки → **Custom repositories**.
2. URL: `https://github.com/dbar-debug/ha-court-cases`, категорія **Integration**.
3. Репозиторій приватний — HACS попросить GitHub-токен з правом `repo`
   для цього акаунта (Settings → Personal access tokens).
4. Знайти «Court Cases» в HACS → Download → перезапустити Home Assistant.

### Вручну

Скопіювати `custom_components/court_cases` у
`<config>/custom_components/court_cases` і перезапустити Home Assistant.

## Налаштування

Налаштування → Пристрої та сервіси → Додати інтеграцію → **Court Cases**.

- **Адреса бекенду** — напр. `http://192.168.88.28:8080` (та сама, де
  nginx роздає `/ha/snapshot.json`).
- **Токен знімку** — значення `$ha_snapshot_key` із локації `/ha/` у
  `server/nginx-court-app.conf` на сервері бекенду.

Перевірку за реєстром боржників (ПІБ) задають на боці бекенду —
змінною `HA_SNAPSHOT_FULL_NAME` у `backend/.env` — а не тут: саме
бекенд робить КЕП-логін і сам знає, чиї це справи.

Інтервал опитування (за замовчуванням 15 хв) можна змінити пізніше
через «Налаштувати» → опції інтеграції — тут це дешевий GET
статичного файлу, тож часто опитувати можна сміливо. Реальна свіжість
даних все одно обмежена розкладом `ha-snapshot.timer` на бекенді
(типово раз на 2 год) — час останнього знімку видно в атрибуті
`знімок_оновлено` сенсора «Активні справи».

## Приклад автоматизації

```yaml
automation:
  - alias: "Нагадати про засідання за день"
    trigger:
      - platform: calendar
        event: start
        offset: "-1 day"
        entity_id: calendar.sudovi_zasidannya
    action:
      - service: notify.mobile_app
        data:
          message: "Завтра засідання: {{ trigger.calendar_event.summary }}"
```
