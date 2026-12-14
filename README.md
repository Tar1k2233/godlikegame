# Квести для дітей

Сайт, де діти входять за номером телефону (SMS-код) і проходять квести: серії завдань,
які відкриваються по черзі. Дитина здає фото або текст, адмін перевіряє, і після
«Прийняти» відкривається наступне завдання.

Стек: Next.js 16 (App Router) + Supabase (Postgres, Auth, Storage) + Vercel.

## Запуск з нуля

### 1. Supabase
1. Зареєструйся на https://supabase.com і створи новий проєкт (регіон: Central EU / Frankfurt).
2. **SQL Editor** → New query → встав увесь файл `supabase/migrations/0001_init.sql` → **Run**.
   Це створить таблиці, правила доступу та приватне сховище для фото.

### 2. SMS через Twilio
1. Зареєструйся на https://www.twilio.com, поповни баланс, купи номер з підтримкою SMS
   (або створи Messaging Service). Перевір, що в Messaging → Settings → Geo permissions увімкнена Україна.
2. У Supabase: **Authentication → Sign In / Providers → Phone** → увімкни, провайдер **Twilio**,
   встав Account SID, Auth Token і Message Service SID / номер.
3. Для тестів без витрат там же можна додати тестові номери з фіксованим кодом (Test phone numbers).

### 3. Локальний запуск
```bash
npm install
cp .env.example .env.local   # встав URL і Publishable key з Supabase: Project Settings → API Keys
npm run dev                  # відкрий http://localhost:3000
```

### 4. Зробити себе адміном
Увійди на сайт своїм номером, потім у Supabase → SQL Editor виконай:
```sql
update profiles set role = 'admin' where phone = '380XXXXXXXXX';
```
(Supabase зберігає номер без «+»; перевір точний формат у таблиці `profiles`.)
Після цього тобі доступні сторінки **Перевірка**, **Квести**, **Діти**.

### 5. Публікація на Vercel
1. Завантаж код у приватний репозиторій GitHub.
2. На https://vercel.com → Add New Project → вибери репозиторій.
3. Додай змінні `NEXT_PUBLIC_SUPABASE_URL` і `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` → Deploy.
4. У Supabase → Authentication → URL Configuration встав адресу сайту з Vercel як Site URL.

## Як це влаштовано
- `supabase/migrations/0001_init.sql`: таблиці `profiles`, `quests`, `tasks`, `submissions`, правила RLS,
  функція `task_unlocked` (завдання відкрите, лише коли всі попередні прийняті), бакет `submissions`.
- `src/app/login`: вхід за номером і кодом із SMS. `src/app/welcome`: дитина вводить ім'я.
- `src/app/quests`, `src/app/tasks/[id]`: дитяча частина, здача фото (стискаються в браузері) або тексту.
- `src/app/admin/quests`: створення квестів і завдань, порядок, публікація.
- `src/app/admin/review`: черга здач з фото, «Прийняти» / «Повернути з коментарем».
- `src/app/admin/children`: список дітей і їхній прогрес.

Правила доступу перевіряються в самій базі: дитина не може здати заблоковане завдання,
сама собі поставити «прийнято», змінити собі роль чи побачити чужі фото.
