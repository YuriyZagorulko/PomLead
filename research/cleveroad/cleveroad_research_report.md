# Cleveroad: бывшие клиенты с веб-разработкой

Дата среза: 18 ноября 2026. Исследование собрано из публичных страниц. Пропуски оставлены пустыми. Названия компаний, имена, должности, email и телефоны не восстанавливались по шаблону и не выводились из косвенных признаков, если источник скрыл клиента.

Файлы:

- `research/cleveroad/cleveroad_clients.xlsx` и `cleveroad_clients.csv` — одна строка на компанию или на отдельный анонимный проект
- `research/cleveroad/cleveroad_projects.xlsx` — все разобранные проекты, включая mobile-only и внутренние демо Cleveroad
- `research/cleveroad/cleveroad_clutch_reviews.xlsx` — 82 отзыва
- этот отчёт

## Как собирались данные

Портфолио Cleveroad — это Gatsby-сайт. Сетка проектов лежит в `page-data` страницы `/portfolio/`, а не подгружается отдельными страницами после кнопки Load more. В этом JSON **53 карточки**. Сумма фильтров по странам — 52; одна карточка (field service по какао) не имеет страны в тегах. Это совпадает с полным набором карточек на странице портфолио.

В sitemap дополнительно нашлись две английские страницы, которых не было в JSON сетки. Они скачаны отдельно:

- Parthenon Management Group
- OptimallyMe

Итого **55 английских case-study URL**. Норвежские, немецкие и испанские URL — переводы тех же кейсов. Исключение: `photo-fi` есть только в локализованных sitemap и в это исследование не входил.

У трёх кейсов `page-data` пришёл пустым (`pageContext: {}`):

- IoT EKG — текст восстановлен из HTML страницы
- e-learning для сертификации — классификация только по тегам карточки (Web, Node, React, Flutter), тело кейса не прочитано
- IoT hydration — по тегам нет веб-стека, тело не прочитано, проект исключён как mobile-only

На части карточек короткое description-поле перепутано с другим кейсом (TMS содержит текст Crossfader, Just Play — текст Certihire, короткие описания AVFX и Row Nation — текст Ayio). Для классификации использовался блок About, а не это поле.

Clutch отдаёт отзывы страницами `?page=0` … `?page=9`. Страница 2 совпала со страницей 1 и была схлопнута. Уникальных отзывов **82**, как в счётчике профиля. Отдельный permalink отзыва в выгрузке не отдаётся: в таблице стоит URL страницы профиля с номером page. Имена рецензентов, которые Clutch прячет за должностью, не додумывались. Блок Connections внизу профиля (Aegeantic, Gadre Infotech, Quickupp Softech, Set 2 Close) не содержит описания проекта, поэтому эти четыре названия в клиентскую базу не попали. Betabox, Integrator Housing Solutions и MINT в этом блоке дублируют уже разобранные отзывы.

Почты проверялись только как факт публикации на сайте или в карточке компании. SMTP- или Hunter-проверки не было. Статус всех найденных адресов — `UNKNOWN`. Личные адреса по шаблону `first.last@domain` не строились.

NDA не снимался. У инвестиционного кейса на карточке есть номер FCA; по нему компанию не искали.

## Счётчики

| Показатель | Число |
|---|---|
| Английских страниц портфолио | 55 |
| Из них с веб-компонентом или с пометкой NEEDS VERIFICATION, попали в основную таблицу | 47 |
| Исключены как mobile-only | 5 (Just Play, hydration IoT, NLS, Safaqat, Voomie) |
| Не клиенты: внутренний инструмент и два open-source демо | 3 (CR Meeting, ColorDetection, AR Face Detection) |
| Портфельных проектов без названия клиента | 21, из них 20 в основной таблице и 1 mobile-only (hydration) |
| Кейсы только в блоге, не в этих 55 URL | 5 (SnapWash, Penneo, Piceasoft, безымянный conversational provider search, безымянный defect detection) |
| `photo-fi` | не разобран |
| Отзывов Clutch | 82 |
| Из них с явным web / SaaS / e-commerce / website в заголовке или услугах | 37 |
| Строк в основной таблице | 83 |
| Именованных компаний | 41 (33 CONFIRMED, 8 PROBABLE) |
| Анонимных строк | 42 |
| Компании, у которых заполнены и кейс Cleveroad, и отзыв Clutch | 14 |
| Из этих 14 название прямо совпадает в обоих источниках | 11 |
| Совпадение вероятное: тот же сюжет, но Clutch не печатает имя | 3 (Prime Path Medtech, Law Squared, i2 Ministries) |
| Именованных компаний с подтверждённым сайтом | 15 |
| С страницей компании в LinkedIn | 4 |
| С персональным LinkedIn в таблице | 0 |
| С рабочим email | 6, все корпоративные, ни один не верифицирован |
| С именем контактного лица | 14 |
| С событием 2024–2026 (отзыв, запуск, финансирование, сделка, смена CEO) | 15 именованных компаний основной таблицы |

PROBABLE означает, что бренд виден в slug или заголовке, а юридическое имя в тексте кейса не написано: DeltaSport, Cere Network, Ayio, OpenStudios, Occaz, Train Away, Move Up, Greenlight.

## Что вошло в основную таблицу

Именованные веб-клиенты, по которым есть прямой источник:

- **Prime Path Medtech** — B2B QMS на React/.NET вместо Quickbase. Сайт живой, CEO Bill Jacqmein, `info@primepathmedtech.com`, телефон 833-812-5885. Флоридское юрлицо PRIME PATH MEDTECH, INC. добровольно ликвидировано 4 октября 2022 (Sunbiz), при этом сайт и интервью Medical Alley продолжают называть Jacqmein CEO. Отзыв Clutch из Блумингтона описывает тот же переход с low-code, но имя Prime Path там не напечатано.
- **Betabox** — веб-платформа STEM-операций и отдельный отзыв о сопровождении. Sean Newman Maroni, Founder & President. Сайт betabox.com, `hello@betabox.com`, (330) 789-3289, Raleigh. На сайте есть CareerStack и ссылка Careers. Конкретные вакансии React/Next.js не открывались.
- **Integrator Housing Solutions** — full-stack аутстафф на их housing SaaS. Mike Hartney, CTO. `enquiries@integrator.solutions`, 0808 133 4567. LinkedIn компании есть. Отзыв от 10 апреля 2026.
- **BCN Global** — свой SaaS LMS BCN360 вместо чужой системы. Ревьюер Luca Milán, Chief Customer Experience. Телефон +56 9 7482 1913. Email на странице был скрыт вёрсткой и не записан. Отзыв 20 марта 2026.
- **AVFX** — веб-система управления презентациями на мероприятиях. Сайт avfx.com, телефон Denver 303-539-3500. Имя директора из отзыва не извлечено. Отзыв 28 февраля 2025.
- **Law Squared / Cubed** — Microsoft 365 SaaS для matter и contract management. Demetrio Zema, Founder и CEO, на cubedlegal.com. Мельбурнский отзыв «Legal Firm» от 29 апреля 2025 совпадает по городу, отрасли и времени, но имя Law Squared в извлечённом тексте отзыва нет.
- **Proprio Cloud Solutions** — Orion на NetSuite и field-service приложение. Luke Abbott назван в кейсе как CTO и co-founder. `info@propriocloud.com`, (947) 345-1416, South Lyon, Michigan. Сайт пишет, что продукт активно развивается. The Org указывает CEO Gabriel Jones и помечает страницу как непроверенную, поэтому в контакт записан Abbott. LinkedIn Marcus Dallacqua говорит, что он co-owner Proprio и VP BD в GSI; этот профиль не поставлен основным контактом.
- **OptimallyMe** — веб HealthTech SaaS. В Startups Magazine основателем и CEO назван Edward van Harmelen. Карточка LinkedIn компании позже указывает Leyla Sertel как CEO и co-founder. В таблицу поставлен Sertel с этой оговоркой. `support@optimallyme.com` взят из карточки LinkedIn как общий ящик. Телефон из агрегатора не копировался. Отзыв владельца 5 апреля 2023, оценка 4.5.
- **Row Nation** — веб и мобильное приложение для indoor rowing. Kathleen Hextell, CEO, на профиле Startupbootcamp; `info@rownation.co`. Там же написано, что это коммерческое направление Rowing Australia. Кейс Cleveroad параллельно называет Australian Rowing Association. Отзыв product manager 6 июля 2023 прямо помечает web и mobile.
- **i2 Ministries** — отзыв COO (имя не опубликовано), услуги включают web development, 6 ноября 2023, оценка 4.5. На сайте организации президент и основатель — Dr. Joshua Lingel. Кейс «social network for believers» похож по теме и году, но имя i2 на странице кейса не напечатано.
- **Koralgo** — веб-поиск путешествий, Сингапур. Sylvain Labattu, founder и CEO, по CB Insights. Домен в этом проходе не подтверждён. Отзыв 10 ноября 2022, оценка 4.5.
- **CertiHire, LLC** — приложения соискателей и веб-портал работодателя, certihire.com. Имя основателя в строке отзыва не попало в выгрузку. Lauderdale Lakes, Florida. Отзыв 26 апреля 2022.
- **Crossfader** — веб-платформа и iOS для DJ-обучения, wearecrossfader.co.uk, Leeds. Имя директора не извлечено. LinkedIn компании есть. Отзыв 30 ноября 2021, оценка 4.0.
- **El Tab Ltd** — приложение и админка для барных абонементов в Лондоне. Clutch помечает работу как mobile, портфолио описывает admin panel на Node и React. Имя директора не опубликовано. Сайт не подтверждён. Отзыв 28 декабря 2020, оценка 4.5.
- **Ayoo AG** — соцсеть танцоров и веб-админка. Nicolai Altwegg, CEO, цитата на странице кейса. Домен не подтверждён. Отзыв 12 сентября 2018.
- **Yourstotell** — семейная соцсеть, веб и мобильная. Имя executive не опубликовано, Essex, Connecticut. Отзыв 21 марта 2025.
- **Parthenon Management Group** — модернизация AMS Pillar. Ревьюер — Director of IT, имя не опубликовано, Brentwood, Tennessee. Отзыв 18 июля 2024. Домен не подтверждён.
- **SnapWash** — маркетплейс химчистки: два Flutter-приложения, веб-приложение прачечных и админка. Основатель Gabriel Sezanayev назван в блоге от 31 августа 2026. Домен не подтверждён.
- **Penneo** — не новая разработка, а DevOps-аугментация существующего AWS SaaS для подписи и KYC. Visma закрыла покупку и сняла компанию с Nasdaq Copenhagen; продукт продолжает работать. Christian Stendevad был managing director на момент сделки и, по Viking Growth, затем выходил из роли. Текущий CEO после этого не установлен.
- **Piceasoft** — выделенная команда для продуктов жизненного цикла устройств, включая веб-платформу PiceaOnline. 24 апреля 2024 CEO Kristian Järnefelt ушёл, interim CEO и CTO — сооснователь Jani Väänänen. Кейс от 6 ноября 2024 не перечисляет конкретные репозитории.
- **tapGP (Tap GP Limited)** — телемедицина, веб и приложение. Сайт tapgp.co.uk, CQC location 1-15117581705, Croydon, инспекция мая 2023, оценка Good. Исполнитель и email не найдены.
- **Blockbuster Nordic** — VOD. Кейс пишет, что датская TDC получила права на бренд. Текущий оператор и домен в этом проходе не проверялись.
- **RetailOps** — американский SaaS склада и инвентаря, кейс 2017. retailops.dk — другая датская монтажная компания и к этому клиенту не относится. Домен американского продукта не подтверждён.
- **Superfam AG**, **Cognate Language Learning**, **Eydeer Solutions Corp.**, **TBS AG (BioManager)**, **Sell pay**, **Advanced Racking Solutions**, **Miller LLC**, **Trainest Inc.**, **DreamCo Design** — имена есть в Clutch. Личные имена рецензентов в извлечённой строке должности не были. У DreamCo работа помечена NEEDS VERIFICATION: клиент — веб-студия, а опубликованная услуга — Flutter-аугментация. Miller LLC слишком общее имя, сайт намеренно не подставлялся. Advanced Racking — пересборка сайта в 2018 году, свежесть не перепроверялась.

Анонимные веб-проекты портфолио (имя не опубликовано, в таблицу вошли отдельными строками): TMS, микроинвестиции Саудовской Аравии, IoT EKG с интернет-магазином, инвестиционная платформа Великобритании, e-learning сертификации, швейцарский e-banking, EMR реабилитационной клиники, broker research, B2C marketplace, last-mile (NEEDS VERIFICATION), remote patient monitoring Германии, назначение визитов на дом, trade finance, норвежский cashback, французский project-management SaaS, field service по какао (NEEDS VERIFICATION), детский habit tracker (NEEDS VERIFICATION), автострахование, онлайн-терапия, школьное приложение (NEEDS VERIFICATION).

Pagato назван прямо в тексте кейса, хотя на карточке стоит флаг NDA. В таблицу попало имя продукта. Юридическое лицо сверх этого имени не написано. Анонимный канадский отзыв «software company» с Pagato не склеивался.

## Что исключено из основной таблицы

Mobile-only или работа без веб-компонента: Just Play, hydration IoT, NLS, Safaqat, Voomie, Mint (ревьюер в блоке Connections — Brian Fernandes Pontes), Ngager Communication Group, Unified Potential, LTMAssets, Oppcar (не склеен с Occaz), Virgin Atlantic (HR-приложение, услуга помечена как mobile), Skibhus Dyreklinik, Weill Media, Osmo Inc., прототип George Tsiolis.

Не клиенты: CR Meeting (внутреннее приложение Cleveroad), ColorDetection и AR Face Detection (их open source).

Отзыв food marketplace из Бразилии — это wireframes и оценка, оценка 2.5. В основную таблицу как поставленный веб-продукт он не ставился. Негативная оценка зафиксирована в файле отзывов и не трактуется как повод для продажи.

## Контакты

Шесть корпоративных адресов, все `UNKNOWN`:

| Компания | Адрес | Где опубликован |
|---|---|---|
| Prime Path Medtech | info@primepathmedtech.com | сайт |
| Betabox | hello@betabox.com | сайт |
| Integrator Housing Solutions | enquiries@integrator.solutions | страница контактов |
| Proprio Cloud Solutions | info@propriocloud.com | сайт |
| OptimallyMe | support@optimallyme.com | карточка LinkedIn, не личный ящик |
| Row Nation | info@rownation.co | профиль Startupbootcamp |

Персональных рабочих email нет. Проверенных mailbox нет.

LinkedIn компаний: Integrator Housing Solutions, Proprio Cloud Solutions, OptimallyMe, Crossfader. Персональный LinkedIn в таблицу не ставился.

## Коммерческие сигналы 2024–2026

Это факты из источников, не вывод «клиент недоволен Cleveroad».

1. Betabox — отзывы 2025 и 2026, живой CareerStack.
2. Integrator Housing Solutions — отзыв апреля 2026, живой SaaS.
3. BCN Global — отзыв марта 2026, LMS готовили к публичному запуску.
4. AVFX — отзыв февраля 2025, компания работает.
5. Law Squared / Cubed — запуск 2024, сайт продукта живой.
6. Proprio — кейс и блог 2026, сайт пишет, что Orion продолжают выпускать.
7. OptimallyMe — в карточке LinkedIn указан seed от 4 ноября 2024. Имена CEO в прессе и в LinkedIn расходятся.
8. Parthenon Management Group — проект и отзыв 2024.
9. Yourstotell — отзыв марта 2025.
10. Sell pay — отзыв мая 2025.
11. DreamCo Design — отзыв сентября 2025.
12. SnapWash — кейс августа 2026, первый программный продукт основателя.
13. Penneo — покупка Visma завершена, продукт остаётся.
14. Piceasoft — смена CEO в апреле 2024, кейс ноября 2024.
15. Trainest — отзыв апреля 2024, в услугах есть web development.

Вакансии React, Next.js, Node.js, Python и AI/ML по компаниям точечно не снимались. У Betabox на сайте есть раздел Careers, состав вакансий не открывался. У OptimallyMe карточка LinkedIn показывает около 11 человек и снижение численности примерно на 21% за год; это цифра агрегатора, не отчёт компании.

## Ограничения

- Permalink каждого отзыва Clutch не получен.
- `photo-fi` не читался.
- У статьи про defect detection в выгрузке остался индекс кейсов, отдельный URL статьи не зафиксирован.
- Три тела кейсов не приехали в JSON; одно восстановлено из HTML.
- Часть доменов (Koralgo, El Tab, Ayoo, Yourstotell, Parthenon, SnapWash, RetailOps US, Blockbuster Nordic, Superfam и другие clutch-only имена) не подтверждалась визитом на сайт.
- Apollo, Hunter и верификация email не использовались.
- Четыре Clutch connections без текста проекта в базу не включены.
