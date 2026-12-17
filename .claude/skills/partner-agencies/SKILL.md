---
name: partner-agencies
description: Контекст раздела Partner Agencies: зачем он нужен, какие агентства ищем, форматы сотрудничества (white-label и referral), правила текстов outreach по email и LinkedIn, генерация сообщений агентами (Cursor, Claude Code), отправка писем и обязательные ограничения. Use when working on partner agencies, partner outreach, agency research, outreach message generation, partnership models, prompts, mailboxes or email sending.
---

# Partner Agencies — контекст для разработки

Обновляй этот файл, когда меняется поведение раздела. Если код и этот файл расходятся, сообщи об этом, а не правь молча.

## Зачем это нужно

Pomvix — студия веб-разработки. Стек: React, Next.js, TypeScript, FastAPI и Django, PostgreSQL, AI-интеграции.

Один из главных каналов привлечения клиентов — сотрудничество с дизайн-, брендинговыми, UX/UI-студиями и маркетинговыми агентствами из США и Европы, у которых нет своих программистов.

Раздел Partner Agencies — CRM для этого канала:
- база агентств и их контактов;
- генерация персональных сообщений агентами;
- отправка email;
- ручная работа в LinkedIn;
- воронка статусов и лента активности.

Страница оффера для агентств: https://pomvix.com/for-agencies

## Какие агентства ищем

**Подходят:**
- дизайн-, брендинговые, UX/UI-студии и маркетинговые агентства на 2–30 человек (иногда больше, если сайты им делают внешние студии);
- лучше всего — те, что работают со стартапами, SaaS, tech- и B2B-клиентами: этим клиентам нужны веб-приложения, личные кабинеты, интеграции, AI-функции.

**Сильные признаки, что агентству нужна разработка:**
- в команде нет разработчиков, пишущих код;
- разработку делают «engineering partners» или «trusted partners», в кредитах проектов указаны внешние студии;
- агентство публично приглашает внешних разработчиков: страница Partners, «Become a partner», «Freelancer / creative partner?», вакансии для фрилансеров;
- открыта вакансия front-end или full-stack разработчика;
- услуга **no-code development** (Webflow, Framer, Bubble) — **приоритет**: своих программистов нет, а клиенты упираются в ограничения конструкторов. Мы берём то, на чём их no-code заканчивается.

**Не подходят:**
- студии разработки и агентства, у которых в команде есть разработчики, пишущие код (React, full-stack, back-end), — это конкуренты;
- агентства, у которых в портфолио только простые сайты на Wix или Squarespace;
- офшорные студии разработки.

**Данные при поиске:**
- Email обязателен. Только публично опубликованные адреса (сайт агентства, Clutch), с сохранённой ссылкой на источник. Адреса не угадываем по шаблону и не используем сервисы поиска email: непроверенные адреса дают отказы доставки и портят репутацию домена.
- В LinkedIn не входим и данные с него не собираем. Берём только ссылки на профили из результатов поиска и с сайтов агентств.
- Контакты — руководство или продажи: Founder, CEO, Managing Director, Partner, Head of Client Services, New Business, Account Director.
- В description описываем, чем агентство занимается и для кого, 2–3 свежих проекта с конкретным наблюдением о каждом и признаки, что им нужна разработка. Описания пишем по-английски, потому что они идут в промпт. Пользователь проверяет наблюдения перед отправкой.

## Форматы сотрудничества

Агентству предлагаем сразу несколько форматов, оно выбирает подходящий. Список форматов настраивается: Settings → Partner Outreach → Partnership models. Проценты, сроки и обещания агенты берут **только из настроек** и никогда не придумывают сами.

1. **white_label** — разрабатываем под брендом агентства, от их макетов и ТЗ до запуска.
   - С клиентом агентства не общаемся.
   - NDA и non-solicit подписываем до старта.
   - Агентство ведёт клиента и ставит свою наценку.
2. **referral** — агентство знакомит нас со своим клиентом, мы работаем с клиентом напрямую и платим агентству процент.
   - По умолчанию 10% от оплаченных клиентом счетов, без сторонних расходов (хостинг, лицензии).
   - Выплаты — первые 12 месяцев; каждая — в течение 14 дней после оплаты клиентом.
   - Рекомендация фиксируется письмом-знакомством, где мы в копии.
   - Этому клиенту не предлагаем дизайн и маркетинг: такие запросы возвращаем агентству.
   - Своих клиентов, которым нужен дизайн или маркетинг, рекомендуем агентству.

**Ведущий формат в режиме Auto:**
- если у агентства заполнен интерес — акцент на нём;
- дизайн- или брендинговая студия без своей разработки и проектного менеджмента → первым referral;
- маркетинговое или веб-агентство, которое само продаёт клиентам сайты и приложения → первым white_label;
- непонятно → оба формата на равных.

## Как устроен outreach

- **Первый контакт:** в один день письмо и запрос в LinkedIn без записки. Записки к запросам на бесплатном аккаунте LinkedIn ограничены (около 3–5 в месяц), их тратим только на самые важные агентства.
- **Последовательность:**
  1. LinkedIn DM — после того как запрос приняли;
  2. follow-up 1 — примерно через 5 дней;
  3. follow-up 2 — ещё примерно через 7 дней;
  4. затем пауза на 2–3 месяца.
- **Объём:** качество важнее количества — 15–20 писем в день, и в каждом первая строка про конкретное агентство.
- **Ручная отправка:** первые письма пользователь отправляет сам со своей почты. Кнопка «Mark as sent manually» у черновика или утверждённого сообщения (email и LinkedIn) записывает дату и, для email, адрес отправителя (`sender_mailbox`); сообщение → `sent`, событие в ленте (`email_sent` / `linkedin_request_sent` / `linkedin_message_sent`, `payload.manual = true`), стадия двигается только вперёд (initial → contacted, follow-up 1 → follow_up_1_sent, follow-up 2 → follow_up_2_sent), `last_contacted_at` обновляется. Для email `next_action_at` = дата отправки + интервал из настроек (`follow_up_intervals`: follow-up 1 через 5 дней, follow-up 2 ещё через 7). Ничего не отправляется из PomLead — `gen.mark_sent_manually`, `POST /messages/{id}/mark-sent`.
- **Адресат:** если у контакта нет личного email, письмо уходит на общий адрес агентства (`general_email`) с обращением к контакту по имени.

**Правила текстов** (заложены в промпт):
- Представляемся просто как «a web development studio»: без слов small, solo, one-person, team и без упоминания размера.
- Английский язык. Приветствие везде одинаковое: «Hi <Имя>,» с запятой («Hi there,» без имени); код нормализует его (`normalize_greeting`).
- Первое письмо — целевой объём 60–90 слов, лимит 125 (предупреждение `word_count` вне 50–125), plain text.
- Первая строка — одно предложение до 20 слов, живая реакция на конкретную деталь, которую видно в результате работы. Нельзя пересказывать агентству его же проект, бриф или позиционирование и цитировать их тексты; запрещены «works because» и «stands out because». Примеры тона: «Loved the Donna site. Following a rep's day instead of listing features is a smart way to sell SaaS.», «The Re-Ex identity looks great all the way from the app to the website.» Если в description нет детали, на которую можно честно отреагировать, — нейтральная строка и `low_personalization = true`. Код проверяет длину первого предложения, эти конструкции и кавычки (`first_line`, ведёт к перегенерации).
- Тема письма — 2–5 простых слов, без жаргона (white-label, referral) и без названия нашей компании; плохо: «Referral or white-label development». Код проверяет (`subject_length`, `subject_terms`).
- Тело первого письма короткое, без мелкого шрифта: каждый формат — одной короткой фразой; из условий только процент комиссии. Срок, хостинг и лицензии, возврат дизайн-запросов, NDA и non-solicit в первом письме не упоминаем: это на странице по ссылке и обсуждается после ответа.
- Финальный вопрос — простой, «да/нет», и подходит ко всем предложенным форматам. Не просим созвон в первом сообщении.
- Не больше одной ссылки, без вложений.
- В первом письме — строка отказа от писем: «If this isn't relevant, just reply "no" and I won't follow up.»
- Записка в LinkedIn — до 200 символов, без предложения услуг и без ссылок.
- Follow-up короткие и не повторяют первое письмо.
- Никаких выдуманных фактов про агентство.

**Модели по умолчанию:** email initial — sonnet; email follow-up, LinkedIn note и LinkedIn DM — haiku.

### Humanize-проход и жёсткие правила текста

Письма и сообщения должны звучать как написанные человеком.

**Humanize-проход** — после генерации каждого варианта отдельный вызов агента переписывает черновик по скиллу humanizer ([github.com/blader/humanizer](https://github.com/blader/humanizer), MIT; файлы, источник и коммит — `backend/app/prompts/humanizer/`, см. `SOURCE.md`). Глобально в `~/.claude` скилл не устанавливаем.
- Текст скилла идёт как системные инструкции: Claude Code — через `--append-system-prompt-file` (worker пишет текст в файл во временной папке запуска), Cursor — вставкой в промпт после системного текста.
- Не меняются: смысл, факты, имена, числа, условия форматов, приветствие, ссылка, строка отказа от писем. Лимиты длины сохраняются: письмо 50–125 слов, записка LinkedIn до 200 символов.
- Код проверяет результат (`guard`): ссылки и числа те же, лимиты не нарушены. Если нет — остаётся исходный черновик с предупреждением `humanize_rejected`. Если вызов упал — исходный черновик и `humanize_failed`.
- Модель прохода — отдельная настройка: Claude Code по умолчанию sonnet (haiku искажал факты и менял числа); для Cursor пусто = модель генерации. Проход включается и выключается в Settings → Partner Outreach, по умолчанию включён.
- Сохраняются оба варианта: `original_subject` / `original_body` (до прохода) и итоговый текст; в Review drafts у карточки переключатель «After Humanize / Before (original)». Стоимость прохода входит в `generation_cost_usd`.

**Жёсткие правила текста** (и в системном промпте генерации и прохода, и в проверке кодом после):
- Никаких длинных и средних тире (— и –): вместо них точка, запятая или двоеточие. Обычный дефис в словах можно. Поэтому и в правилах по умолчанию, и в примерах промпта тире нет.
- Только прямые кавычки и апострофы (" и '), многоточие — тремя точками, без неразрывных пробелов, эмодзи, markdown, жирного текста и списков.
- Никаких формальных прощаний (Best regards, Kind regards, Warm regards, Cheers, Thanks in advance и т.п.). Подпись — только имя отправителя отдельной строкой; её добавляет код (настройка Signature, по умолчанию Sender name), в первом письме — перед строкой отказа. Если и Signature, и Sender name пустые, подписи нет.
- Запрещённые фразы — редактируемый список в настройках (по умолчанию: "I hope this email finds you well", "I hope you're doing well", "I wanted to reach out", "just reaching out", "I came across", "Looking forward to hearing from you", "leverage", "seamless", "elevate", "delve", "unlock", "empower", "streamline", "robust", "cutting-edge", "game-changer", "synergy", "testament", "landscape", "passionate", "excited to", "not just"). Регистр не важен; одно слово ловится и в формах (leverage → leveraging).

**Проверка после генерации** (обычный код, без агента; порядок: генерация → исправление типографики → Humanize → проверка):
- кавычки, многоточие и неразрывные пробелы исправляются автоматически (и при ручной правке черновика);
- если остались тире, запрещённые фразы, прощания, эмодзи или markdown — одна автоматическая перегенерация (генерация и Humanize заново, в промпт добавляется, какие правила нарушены);
- если нарушения остались и после неё — черновик с предупреждением, какое именно правило нарушено (`dashes`, `banned_phrase:<фраза>`, `sign_off`, `emoji`, `markdown`, `first_line`, `subject_terms`). Эти предупреждения не блокируют approve.
- Отдельно, без перегенерации: `word_count` — первое письмо вне 50–125 слов.

## Обязательные ограничения (не нарушать)

- **LinkedIn — никакой автоматизации:** ни отправки, ни сбора данных, ни управления браузером, ни неофициальных API. Только копирование текста, открытие профиля и ручные отметки «отправлено». За автоматизацию LinkedIn банит аккаунт.
- **Email уходят только после ручного утверждения черновика.**
- **`restricted_email_countries`** по умолчанию пустой. Список заполняет только пользователь; агенты не добавляют туда страны сами.
- **Лимиты отправки** (ради доставляемости):
  - по умолчанию 20 писем в день на ящик, максимум 40;
  - пауза 3–8 минут между письмами;
  - окно отправки — будни 9:00–16:00 по часовому поясу агентства;
  - без пикселей отслеживания открытий и без подмены ссылок;
  - follow-up — в той же ветке письма;
  - ответ или отказ доставки останавливает последовательность.
- **Отдельный домен.** Письма уходят с отдельного домена для рассылок, а не с pomvix.com. Новые ящики сначала прогреваются 2–4 недели.
- **Защита от двойной отправки:** перед SMTP сообщение атомарно переводится из approved в sending.
- **Claude Code — только с явной моделью** (`--model` из белого списка). Без неё на подписке по умолчанию запускается Opus.
- **Секреты** (пароли ящиков, токены, `CLAUDE_CODE_OAUTH_TOKEN`) не выводятся в логи, ответы API и отчёты. `.env` не коммитится.

## Статус (декабрь 2026)

- **Готово:**
  - фазы 1–2: данные, таблица, карточка агентства, генерация сообщений, Review drafts;
  - выбор модели;
  - форматы сотрудничества;
  - нейтральное самоописание («a web development studio»).
- **Данные:** 16.12.2026 добавлены первые 10 агентств (id 9–18): Нидерланды, Бельгия, Великобритания, США.
- **Позже:**
  - фаза 3 — отправка email, проверка IMAP, celery-beat. Ориентировочно середина января 2027, после прогрева домена для рассылок;
  - учёт рефералов (`partner_referrals`);
  - экран Today, если ещё не сделан.
- **Исходное ТЗ** (если лежит в репозитории) частично устарело:
  - стек там указан как WordPress и Webflow, а реальный — React, Next.js, FastAPI и Django;
  - раздела Leads нет, его роль играет LinkedIn Outreach;
  - пароли ящиков хранятся в БД в зашифрованном виде (Fernet), а не в env;
  - ограничений по странам по умолчанию нет.

## Техническая реализация

Состояние кода на 17.12.2026 (коммит `daefb2e`). Отправки email в коде ещё нет (фаза 3).

**Таблицы и модели** — [backend/app/models/partner_agencies.py](../../../backend/app/models/partner_agencies.py):
- `partner_agencies` — агентство: карточка, `general_email`, `description` / `fit_notes` (markdown), `priority` A/B/C, `stage`, `email_outreach_allowed`, `partnership_interest` (ключи форматов или `unknown`), `partnership_notes`, теги, даты.
- `partner_agency_contacts` — контакты: роль, email и `email_status`, `linkedin_url`, `is_primary`, `do_not_contact`.
- `partner_outreach_messages` — сообщения: `channel` (email / linkedin_note / linkedin_dm), `sequence_step` (initial / follow_up_1 / follow_up_2 / custom), `variant_no`, `status`, предупреждения, `low_personalization`, `personalization_note`, `agent_provider` / `agent_model`, `offer_emphasis`, `generation_cost_usd`, `original_subject` / `original_body` / `humanize_model` (до Humanize-прохода), `sender_mailbox` (пока не заполняется).
- `partner_agency_activities` — лента активности.
- `partner_settings` — одна строка, JSON `config` с настройками раздела.
- `partner_generation_jobs` — задания генерации: параметры, элементы по агентствам, счётчики, стоимость.
- Перечисления и CHECK-значения — [backend/app/core/partner_enums.py](../../../backend/app/core/partner_enums.py). Статусы сообщений уже включают `sending` и `needs_review` для фазы 3.

**Миграции:** `022_partner_agencies` → `023_partner_generation_jobs` → `024_partner_message_agent_model` → `025_partner_partnership_models` → `026_partner_message_humanize` (текущий head) в [backend/alembic/versions/](../../../backend/alembic/versions/). Перед изменением схемы читать `.agents/skills/alembic-migrations/SKILL.md`.

**Сервисы** (sync, из API вызываются через `session.run_sync`):
- [partner_agencies.py](../../../backend/app/services/partner_agencies.py) — CRUD, фильтры, CSV импорт/экспорт, стадии и события, настройки (`get_config` = `SETTINGS_DEFAULTS` + сохранённое; `update_config` мержит ключи, пропуская `None`), `email_recipient()` — адрес письма: email контакта, иначе `general_email`.
- [partner_generation.py](../../../backend/app/services/partner_generation.py) — задания генерации: выбор агента (`resolve_agent`), модель для сообщения (`model_for`: выбор в диалоге → `default_models` из настроек → модель конфигурации AI Agents), предпросмотр, обработка агентств в `ThreadPoolExecutor` (`generation_concurrency`, ошибка одного агентства не останавливает остальных), для каждого сообщения `_generate_unit` (генерация → Humanize → проверка → максимум одна перегенерация), черновики: правка, approve / bulk approve, удаление (отправленные не удаляются), перегенерация.
- [partner_prompt.py](../../../backend/app/services/partner_prompt.py) — шаблон промпта и правила по умолчанию (`DEFAULT_GENERAL_RULES`, `DEFAULT_CHANNEL_RULES`), JSON-схема ответа, `check_message` (типографика, тема, строка отказа, подпись, ссылки, длина записки и письма, `self_description`, нарушения правил текста); блокирующие предупреждения — `note_too_long`, `missing_subject`, `empty_body`.
- [partner_humanize.py](../../../backend/app/services/partner_humanize.py) — Humanize-проход: запрос (`build_request`), модель (`humanize_model`), проверка результата (`guard`).
- [partner_text.py](../../../backend/app/services/partner_text.py) — жёсткие правила текста: `fix_typography`, `text_violations`, список запрещённых фраз по умолчанию, подпись (`signature_for`, `apply_signature`), `word_count`.
- [partner_offers.py](../../../backend/app/services/partner_offers.py) — форматы сотрудничества по умолчанию (white_label; referral с `percent` 10, `months` 12, `payout_days` 14), блок `{{partnership}}` для промпта, режимы Offer (`auto`, `all`, ключ формата), `AUTO_GUIDANCE`, `offer_emphasis`.

**API** (`/api/v1/partner-agencies`):
- [api/partner_agencies.py](../../../backend/app/api/partner_agencies.py) — `GET /meta`, список и `/ids`, CSV `export/csv` / `import/csv`, `bulk/stage`, `bulk/delete`, CRUD `/{id}`, `/{id}/stage`, `/{id}/events`, контакты `/{id}/contacts`, `/contacts/{id}`.
- [api/partner_outreach.py](../../../backend/app/api/partner_outreach.py) (подключён раньше, чтобы фиксированные пути не попадали в `/{id}`) — `GET/PUT /settings`, `GET /models`, `POST /generation/preview`, `/generation-jobs` (создание, список, статус), `/messages` (список, `models`, bulk approve/delete, PATCH, approve, unapprove, regenerate, delete).
- Аутентификации у API нет.

**Фоновая работа:** Celery-задача `pomlead.run_partner_generation_job` — [backend/app/tasks/partner_agencies.py](../../../backend/app/tasks/partner_agencies.py). celery-beat и периодических задач для раздела нет.

**Агенты:**
- Claude Code — внутренний контейнер `pomlead-claude-worker` ([claude-worker/server.mjs](../../../claude-worker/server.mjs), аргументы CLI в `args.mjs`), порт 8098, наружу не публикуется, промпты и токены не логирует. Провайдер на стороне backend — [claude_code_provider.py](../../../backend/app/ai/providers/claude_code_provider.py): модели только `haiku`, `sonnet`, `opus`; без модели запуск отклоняется (`model_required`).
- Cursor — контейнер `pomlead-cursor-worker`, провайдер `cursor_provider.py`.
- Конфигурации агентов (ключи шифруются Fernet, [core/secrets.py](../../../backend/app/core/secrets.py)) — Settings → AI Agents.

**Настройки Partner Outreach** — страница [frontend/src/app/settings/partner-outreach/page.tsx](../../../frontend/src/app/settings/partner-outreach/page.tsx); ключи `config`: `restricted_email_countries`, `default_provider`, `generation_concurrency`, `offer`, `prompt_template`, `general_rules`, `channel_rules`, `opt_out_line`, `default_models`, `partnership_models`, `humanize_enabled` (по умолчанию true), `humanize_models` (`{"claude_code": "sonnet", "cursor": ""}`), `signature` (пусто = Sender name), `banned_phrases` (нет ключа = список по умолчанию), `follow_up_intervals` (`{"follow_up_1": 5, "follow_up_2": 7}` дней). Пустое значение = встроенное по умолчанию.

**Фронтенд:**
- Страницы: [partner-agencies/page.tsx](../../../frontend/src/app/partner-agencies/page.tsx) (таблица, фильтры, массовые действия), [partner-agencies/[id]/page.tsx](../../../frontend/src/app/partner-agencies/[id]/page.tsx) (карточка, контакты, сообщения, лента), [partner-agencies/drafts/page.tsx](../../../frontend/src/app/partner-agencies/drafts/page.tsx) (Review drafts).
- Компоненты — [frontend/src/components/partner/](../../../frontend/src/components/partner/): `AgencyForm`, `GenerateModal`, `MessageCard`, `PartnershipPanel`, `PartnershipModelsEditor`, `ActivityFeed`, `Markdown`, `StageBadge`, `useJobPoll`.
- Логика без React — [frontend/src/lib/partner-logic.ts](../../../frontend/src/lib/partner-logic.ts), типы и API — [frontend/src/lib/partner.ts](../../../frontend/src/lib/partner.ts).

**Тесты:**
- Backend: `cd backend && PYTHONPATH=. .venv/bin/pytest -q` (раздел — `tests/test_partner_agencies.py`, `tests/test_partner_generation.py`, `tests/test_partner_humanize.py`).
- claude-worker: `cd claude-worker && node --test` (аргументы CLI, в том числе `--append-system-prompt-file`). После правок `server.mjs` / `args.mjs` контейнер нужно пересобрать: `docker compose up -d --build pomlead-claude-worker`.
- Frontend: `cd frontend && node --test tests/` (`tests/partner-logic.test.mjs`).
- Typecheck и lint надёжнее запускать в контейнере: `docker exec pomlead-frontend npx tsc --noEmit -p .` и `npm run lint`; после `tsc` вернуть `frontend/tsconfig.tsbuildinfo` через `git checkout`.
- Порты: frontend 4317, backend 4318.
