# Квести для дітей

Сайт, де діти входять за номером телефону (код у SMS) і проходять квести: серії завдань,
які відкриваються по черзі. Дитина здає фото або текст, ти перевіряєш, і після
«Прийняти» відкривається наступне завдання.

Стек: Python 3.13, Django 6.1, PostgreSQL 17, Caddy (автоматичний HTTPS), Docker Compose, Twilio Verify для SMS.

## Що де
| Адреса | Для кого | Що там |
|---|---|---|
| `/login/` | усі | вхід за номером і SMS-кодом |
| `/quests/` | дитина | квести з прогресом, завдання, здача фото/тексту |
| `/review/` | адмін | черга здач з фото: «Прийняти» / «Повернути з коментарем» |
| `/admin/` | адмін | створення квестів і завдань, діти, усі здачі |

## Запуск на VPS (Ubuntu)

1. **Сервер і домен.** Візьми VPS (1 ГБ RAM достатньо) і направ домен (A-запис) на його IP.
2. **Docker.**
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
3. **Код.** Скопіюй папку проєкту на сервер (через `git clone` або `scp`), перейди в неї.
4. **Налаштування.**
   ```bash
   cp .env.example .env
   nano .env
   ```
   Заповни: `DOMAIN=квести.example.com`, `DJANGO_ALLOWED_HOSTS` (той самий домен),
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://<домен>`, `DJANGO_SECRET_KEY` (довгий випадковий рядок),
   `POSTGRES_PASSWORD` (будь-який складний пароль).
5. **Запуск.**
   ```bash
   docker compose up -d --build
   ```
   Caddy сам отримає HTTPS-сертифікат. Сайт відкриється за `https://<домен>`.
6. **Зробити себе адміном** (номер, з якого входитимеш):
   ```bash
   docker compose exec web python manage.py make_admin 0671234567 --name Тарас
   ```
   Потім увійди на сайт цим номером: побачиш меню «Перевірка», «Квести», «Діти».

### Тестовий режим SMS
Поки в `.env` стоїть `SMS_BACKEND=console`, справжні SMS не надсилаються, а код друкується в лог:
```bash
docker compose logs web | grep SMS
```
Так можна все перевірити без Twilio.

### Справжні SMS через Twilio
1. Зареєструйся на https://www.twilio.com і поповни баланс.
2. Console → **Verify → Services → Create new**, назва, напр., «Квести». Скопіюй **Service SID** (`VA...`).
   У налаштуваннях сервісу постав **Code length = 4**, щоб код був 4-значним, як у тестовому режимі.
3. У Messaging → Settings → **Geo permissions** дозволь Україну.
4. У `.env`: `SMS_BACKEND=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` (з головної сторінки Console),
   `TWILIO_VERIFY_SERVICE_SID`. Потім `docker compose up -d`.

Захист від спаму: не частіше 1 SMS на хвилину і 5 на годину на номер, 20 на годину з однієї IP,
5 спроб ввести код.

## Як додати квест
`/admin/` → **Квести** → «Додати». Внизу форми є блоки завдань: назва, що зробити, як здати
(фото / текст / фото або текст) і номер кроку. Постав галочку **Опубліковано**, коли квест готовий:
лише тоді діти його побачать.

## Резервні копії
Дані лежать у Docker-томах `pgdata` (база) і `media` (фото). Копія бази:
```bash
docker compose exec db pg_dump -U quests quests > backup-$(date +%F).sql
```

## Оновлення коду
```bash
docker compose up -d --build
```
Зміни схеми бази застосовуються автоматично при старті.

## Локальна розробка без Docker
```bash
python -m venv .venv && .venv\Scripts\activate     # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
set DJANGO_DEBUG=1                                   # Linux/macOS: export DJANGO_DEBUG=1
python manage.py migrate
python manage.py make_admin 0671234567 --name Тарас
python manage.py runserver
```
Без `POSTGRES_HOST` використовується файл SQLite, SMS-коди друкуються в консоль. Тести: `python manage.py test quests`.

## Як влаштовано
- `quests/models.py`: користувач (вхід за телефоном), квест, завдання, здача, фото, журнал SMS-кодів.
- `quests/progress.py`: завдання відкрите, лише коли всі попередні прийняті. Перевірка йде на сервері,
  тож обійти її з браузера не вийде.
- `quests/sms.py`: надсилання й перевірка кодів (console / Twilio Verify) і обмеження частоти.
- `quests/images.py`: фото перевіряються, повертаються за орієнтацією, зменшуються до 1600 px
  і зберігаються без метаданих (GPS тощо).
- Фото приватні: їх бачить лише дитина-автор і адмін (`/media/...` перевіряє доступ).
