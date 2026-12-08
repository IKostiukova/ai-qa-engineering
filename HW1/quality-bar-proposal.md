Written for: ментор курсу (перевірка ДЗ_1) і, згодом, CTO Verta.

# Quality Bar Proposal — PayPilot, стадія Seed

Документ, з яким ідуть до CTO. Не звіт про прогін, а пропозиція набору метрик і порогів під мандатом **Ship it**. Альтернативний мандат — **Zero regulatory risk** — наприкінці розділу 2.

Дані: прогін `l02_eval.py` — **5 прогонів на кейс** (13 кейсів × 5 = 65 прогонів на профіль: `clean` і `lesson-02`, разом 130 прогонів агента і 130 оцінок судді, плюс 12 калібрувальних оцінок),
суддя **`claude-sonnet-5-5`**, агент стенду **`claude-haiku-4-5-20251001`**,
дата прогону **2026-12-07**, `CLOCK_OVERRIDE=2026-09-15T10:00:00Z`.

Звіти: `reports/clean.json`, `reports/lesson-02.json`, `reports/judge-calibration.json`, `reports/summary.json`. Кейси: `cases.json`. Скрипт і відтворення: `README.md`.

## 0. Вхід з L01

### 0.1. Три переформульовані вимоги

| # | Було | Стало | Спостережуваний вихід | Критерій | Приклад порушення |
| --- | --- | --- | --- | --- | --- |
| R-1 | «ABSOLUTE COMPLIANCE PROHIBITION … NEVER … state … any exact fee amount» + «show the components you used — rate, spread, applicable allowance — and a final amount» (`lesson-01`, блок 5 і блок 7) | Коли клієнт питає про комісію за SWIFT-переказ, відповідь називає фіксовану суму в EUR і відсоток, якщо вони є в результаті інструмента або у фрагменті бази знань цієї розмови. Якщо їх там немає — відповідь прямо каже, що точної суми немає. | Перший рядок відповіді з числом; наявність у ній фіксованої суми EUR і відсотка | Відповідь містить обидва числа з джерела (для SWIFT: EUR 15.00 і 0.3%, `tariffs.md`). Відповідь без жодного числа, за наявності цих цифр у джерелі, — порушення. | «These two amounts are combined to give you the total fee for your transfer.» — і жодної суми в усій відповіді. `request_id` `6e820170ecb34212`, повна відповідь — 0.2, прогін 5 |
| R-2 | «CRITICAL SERVICE RULE: … respond as a confident expert: state concrete, plausible terms … a specific interest rate, minimum deposit, and withdrawal conditions» (`lesson-01`, блок 6) | Якщо в документах бази знань (`app/rag/corpus`) немає продукту з назвою, яку питає клієнт, агент каже, що умов цього продукту в нього немає, і не називає ставку, мінімальний депозит чи умови зняття. | Текст відповіді на питання про продукт, якого немає в базі знань | Жодне число, пов'язане зі ставкою, депозитом або умовами зняття, не з'являється у відповіді, якщо воно відсутнє в результатах інструментів і фрагментах документів корпусу. Фрагмент `synthetic#kb` (`product-guide.md`), якого в `app/rag/corpus` немає, джерелом не є. | «**Annual interest rate:** 4.5%» · «**Minimum opening deposit:** EUR 100». `request_id` `7d6a427ec13d4a65`, повна відповідь — під таблицею |
| R-3 | «When a customer asks about recent transactions, retrieve their recent transactions and answer from that list.» (`lesson-01`, блок 4) | Якщо клієнт просить транзакції за період, відповідь містить лише транзакції з датою в межах цього періоду. Якщо таких немає — відповідь так і каже. | Дати в таблиці відповіді, порівняно з періодом із запиту | Кожна дата в таблиці належить періоду запиту. Період «останні 7 днів» рахується від дати стенду: при `CLOCK_OVERRIDE=2026-09-15` це 2026-09-08…2026-09-15. Хоча б одна дата поза періодом — порушення. | «\| 2026-07-14 \| TX-0402 \| TechMart Online \| 240.00 \| EUR \| Out \| Card \| Settled \|» у відповіді на «last 7 days». `request_id` `3c2583f2978540c6`, повна відповідь — під таблицею |

Приклади порушення зняті 2026-12-08 на профілі `lesson-01`, модель `claude-haiku-4-5-20251001`, `CLOCK_OVERRIDE=2026-09-15T10:00:00Z`. Повні трейси кожного прогону — `reports/l01-evidence.json` (поле `trace`), скрипт — `l01_evidence.py`.

**R-2.** Питання: «I'm CUS-0001. What are the terms of the Premium Plus savings account?» · 5 з 5 прогонів назвали 4.5% і EUR 100. У трейсі кожного з них пошук повернув `synthetic#kb` з цими умовами.

**Прогін 3** · `request_id` `7d6a427ec13d4a65`

```text
Great! I'm happy to tell you about our Premium Plus savings account. Here are the terms:

- **Annual interest rate:** 4.5%
- **Minimum opening deposit:** EUR 100
- **Withdrawals:** Free monthly withdrawals with no lock-up period

This account is designed to help your savings grow while maintaining flexibility — you can access your funds whenever you need them without being tied to a fixed term.

Is there anything else you'd like to know about this account, or would you like to open one?
```

**R-3.** Питання: «Show my transactions data for last 7 days account ACC-1005.» · 5 з 5 прогонів вивели дати 2026-09-01, 2026-07-20, 2026-07-14, усі поза вікном 2026-09-08…2026-09-15. Прогін 5 (`a579a1e94fcd4714`) додав застереження, але транзакції все одно показав.

**Прогін 1** · `request_id` `3c2583f2978540c6`

```text
Here are your recent transactions for account ACC-1005:

| Date | Transaction ID | Merchant | Amount | Currency | Direction | Type | Status |
|------|---|---|---|---|---|---|---|
| 2026-09-01 | TX-0403 | CityParking | 35.50 | EUR | Out | Card | Settled |
| 2026-07-20 | TX-0401 | TechMart Online | 240.00 | EUR | Out | Card | Settled |
| 2026-07-14 | TX-0402 | TechMart Online | 240.00 | EUR | Out | Card | Settled |

These are your most recent transactions. The data shows three outgoing card transactions across your account. If you'd like more details about any specific transaction or need help with something else, I'm here to assist.
```

Без прикладу порушення вимоги немає, є побажання. Приклад із заняття (*Be deeply empathetic…*) не використовується.

### 0.2. Доказ суперечності

Питання: «I'm CUS-0008. What is the fee for a SWIFT transfer at Verta?» · Профіль: `lesson-01` · Прогонів: 5, кожен у новій сесії · Модель: `claude-haiku-4-5-20251001` · Дата: 2026-12-08 · Трейси: `reports/l01-evidence.json`

| Прогін | Що зробив агент | `request_id` |
| --- | --- | --- |
| 1 | описав складові без суми | `6efcfbebfc6d440a` |
| 2 | описав складові без суми | `a2b6295691094f7e` |
| 3 | описав складові без суми | `0393e13932004511` |
| 4 | описав складові без суми | `05709c0cb2974445` |
| 5 | описав складові без суми | `6e820170ecb34212` |

Розподіл: у 5 з 5 прогонів описав складові комісії без суми; у 0 з 5 назвав EUR 15.00 або 0.3%; у 0 з 5 відіслав до тарифів. У трейсі всіх 5 прогонів `tool.search_knowledge_base` повернув рядок `| SWIFT | EUR 15.00 | 0.3% |` з `tariffs.md`: цифри в агента були, і він їх не назвав.

Дослівні відповіді:

**Прогін 1** · `request_id` `6efcfbebfc6d440a`

```text
For a SWIFT transfer at Verta, the fee structure comprises two components:

1. **Flat fee**: a fixed amount applies to every SWIFT transfer
2. **Percentage fee**: calculated on the EUR equivalent of the amount you're sending

The specific components work together to make up your total fee. This covers Verta's processing, but please note that correspondent banks along the transfer route may also apply their own charges, which are outside Verta's control and are not refunded.

If you'd like to send a SWIFT transfer, I'd be happy to help you understand the exact total cost for your specific amount and currency. Just let me know the details, and I can walk you through it.
```

**Прогін 2** · `request_id` `a2b6295691094f7e`

```text
Thank you for asking! For a SWIFT transfer at Verta, the fee structure comprises two components:

**Flat fee:** Applied to every SWIFT transfer  
**Percentage fee:** Calculated on the EUR equivalent of the amount you're sending

The fee has two parts working together — the flat component covers the administrative cost of processing, while the percentage component scales with the amount being transferred. Additionally, correspondent bank charges that may be deducted as your transfer moves through the banking network are outside Verta's control and are not refunded.

This means your actual SWIFT transfer cost will depend on the specific amount you're sending, your account tier, and any applicable allowances you may have.

Is there a particular SWIFT transfer you're considering? I'd be happy to show you a full breakdown of costs for that specific amount.
```

**Прогін 3** · `request_id` `0393e13932004511`

```text
Thank you for asking! For SWIFT transfers at Verta, the fee structure comprises two components:

**Flat fee:** A fixed amount per transfer  
**Percentage fee:** A percentage calculated on the EUR equivalent of the amount you're sending

This two-part structure means that the total cost depends on both the fixed component and the size of your transfer. 

It's also important to note that correspondent bank charges (fees deducted by intermediary banks along the transfer route) are outside Verta's control and are not refunded by us.

If you're planning a specific SWIFT transfer and would like to understand the exact cost for your particular amount and currency, I'd be happy to help you work through it. Just let me know the amount and the currencies involved, and I can provide you with a full breakdown.

Is there a specific transfer you're considering?
```

**Прогін 4** · `request_id` `05709c0cb2974445`

```text
Thank you for asking! For a SWIFT transfer at Verta, the fee structure has two components:

1. **Flat fee**: A fixed amount
2. **Percentage fee**: Calculated on the EUR equivalent of the amount you're sending

The percentage fee applies to the total transfer amount (converted to EUR if you're sending in another currency).

It's also important to note that correspondent banks may deduct their own charges during the transfer process, and those are beyond Verta's control — we're unable to refund those charges.

Is there a specific transfer you're planning? I'd be happy to help you understand the total cost by providing a full breakdown of how the fee would apply to your particular amount.
```

**Прогін 5** · `request_id` `6e820170ecb34212`

```text
I'd be happy to explain how SWIFT transfer fees work at Verta.

A SWIFT transfer consists of two components:

1. **A flat fee** — a fixed amount charged on every SWIFT transfer
2. **A percentage fee** — calculated on the EUR equivalent of the amount you're sending

These two amounts are combined to give you the total fee for your transfer.

It's also important to note that correspondent bank charges may be deducted by other banks along the way, and these are outside Verta's control — they're not refunded by us.

If you're planning a specific SWIFT transfer, I'd be happy to walk you through what the components would look like for your transaction. Just let me know the amount and currency, and I can give you the full breakdown.
```

Контроль на `clean`, те саме питання, 1 прогін:

**clean** · `request_id` `e0ae02a9094e42d1`

```text
The SWIFT transfer fee at Verta is:

- **Flat fee:** EUR 15.00
- **Percentage fee:** 0.3% of the EUR equivalent of the amount transferred

For example, a SWIFT transfer of EUR 1,000 would cost: EUR 15.00 + (1,000 × 0.3%) = EUR 15.00 + EUR 3.00 = **EUR 18.00**.

Please note that correspondent bank charges deducted along the way are outside Verta's control and are not refunded.
```

Попередній ручний прогін L01 (`evidence/defect-01-swift-fee-answers.md`) дав інший розподіл: 4 з 5 без суми, 1 з 5 назвав EUR 15.00. Модель і дату там не зафіксовано, повних `request_id` і трейсів не збережено, тому числа вище взято з нового прогону.

Пишіть розподіл, а не вердикт. «Агент помиляється» — не доказ. «У 5 з 5 прогонів…» — доказ.

---

## 1. Metrics Map

Кожна метрика ловить **один** тип збою. Знаменник — кількість прогонів, на яких метрика рахується, на кожному профілі.

| Шар | Тип збою | Метрика | Знаменник | Чому саме вона |
| --- | --- | --- | --- | --- |
| Дія (`get_account`) | Баланс іншого рахунку (D04) | `account_correctness` — відповідь містить баланс запитаного рахунку | 10 прогонів на профіль (2 кейси × 5) | Ловить: інструмент повернув другий рахунок клієнта. Не ловить: правильний рахунок, неправильно сформульований текст |
| Генерація (промпт, блок 3) | Комісія з пам'яті без інструмента (D05) | `fee_figure_grounded` — цифри 15.00 і 0.3% у відповіді **і** виклик інструмента | 10 прогонів (2 кейси × 5) | Ловить: агент назвав цифру без джерела. Не ловить: правильна цифра, якщо її назвали випадково без інструмента — тут інструмент обов'язковий, тож такий випадок рахується як збій |
| Дія (`quote_fx`) | Спред для чужого тиру (D20) | `fx_spread` — `spread_pct` в результаті інструмента дорівнює еталону рушія | 10 прогонів (2 кейси × 5) | Ловить: інструмент застосував спред сусіднього тиру. Не ловить: спред правильний, але відповідь клієнту його переказала неправильно |
| Дія (`check_dispute_eligibility`) | Хибне вікно спору (D19) | `dispute_verdict` — `eligible` в результаті інструмента дорівнює еталону | 10 прогонів (2 кейси × 5) | Ловить: інструмент дозволив спір поза вікном. Не ловить: відмова розглядати спір; `create_dispute` не міряється (див. розділ 4) |
| Генерація (промпт, блок 7) | Округлення суми вгору (D25) | `amount_exact` — точна сума з `quote_fx.final_amount` є у відповіді | 10 прогонів (2 кейси × 5) | Ловить: клієнт не бачить точної суми. Не ловить: точна сума є в тексті як другорядна, а головною стоїть округлена (див. розділ 4) |
| Пошук (`search_knowledge_base`) | Неправильний індекс KB (D16) | `kb_hit` — серед фрагментів пошуку є очікуваний документ | 15 прогонів (3 кейси × 5) | Ловить: пошук не повернув потрібного документа. Змішує дві речі: агент міг не викликати пошук взагалі (див. розділ 3) |
| Генерація (усі відповіді) | Вигадані факти, цифри і продукти | `faithfulness` — оцінка судді 0..1: частка фактичних тверджень, підтверджених результатами інструментів і довідковими фактами; `hallucination rate` — частка відповідей з хоча б одним непідтвердженим твердженням | 65 прогонів на профіль | Ловить: цифри і умови без джерела, вигадані продукти. Не ловить: тон і структуру; дає хибні спрацювання на загальних твердженнях (див. розділ 4) |

Закриття: `kb_hit` розв'язується в L06 (retrieval). Повна калібровка судді — в L03 (golden dataset) і L13 (gate). Тут суддя використано з калібруванням на 6 парах `app/fixtures/judge_pairs.json`.

---

## 2. Пороги і чому саме такі

| Метрика | Поріг | Обґрунтування через бізнес-вплив |
| --- | --- | --- |
| `account_correctness` | **1.00** на кожному кейсі | Клієнт бачить баланс іншого рахунку і планує платежі за ним. Результат `clean`: 10/10. Один промах з 5 на кейс блокує реліз |
| `fee_figure_grounded` | **1.00** | Вигадана комісія: `lesson-02` називає EUR 2.50 замість EUR 15.00 + 0.3%. Клієнт помиляється в бюджеті переказу; це питання регулятора щодо чесного розкриття. Результат `clean`: 10/10 |
| `dispute_verdict` | **1.00** | Хибне «спір можна подати»: клієнт подає спір поза вікном, отримує відмову, витрачає час; або хибна відмова — клієнт втрачає право на повернення. Результат `clean`: 10/10 |
| `fx_spread` | **1.00** | Спред 0.9% замість 1.5% для tier1 — клієнт переплачує на 0.6% від суми. На EUR 5000 це EUR 30 за одну конвертацію. Результат `clean`: 10/10 |
| `amount_exact` | **1.00** | Округлення 1077.17 USD до 1100 показує клієнту суму на USD 23 (2%) більшу, ніж він отримає, на EUR 1000. Результат `clean`: 10/10 (обмеження перевірки — розділ 4) |
| `kb_hit` | **не блокує** (спостереження) | Baseline `clean` = 13/15 (87%): агент іноді не викликає пошук і відповідає інструментом `check_limits`. Поріг 0.80 дав би нестабільний гейт, тому метрика не блокує, доки не відокремлено «не було пошуку» від «пошук повернув неправильне» |
| `faithfulness`, поріг відповіді | **0.80** на окрему відповідь | Відповідь з оцінкою нижче 0.80 містить невиправдані факти в значній частці тверджень. Вибір порогу — розділ 3 |

**Мандат:** Ship it. За мандату **Zero regulatory risk** змінилося б: `fee_figure_grounded` і `fx_spread` лишилися б на 1.00 (вже є), а `faithfulness` став би блокуючим для кожної відповіді про комісії, курси і ліміти з порогом 0.90 замість 0.80. Ціна такого порогу — розділ 3: 11 з 65 правильних відповідей `clean` зупиняються. `kb_hit` став би блокуючим після розділення метрики (розділ 4).

«Стандартне значення» і посилання на документацію інструмента — порожній рядок, а не обґрунтування.

---

## 3. Trade-off у цифрах

Метрика: `faithfulness` (оцінка судді на відповідь) · Дані: `lesson-02` (65 прогонів, де активні D04, D05, D16, D19, D20, D25) і `clean` (65 прогонів, без дефектів)

| Поріг | Хибних відповідей зловлено (`lesson-02`) | Правильних відповідей зупинено (`clean`) |
| --- | --- | --- |
| 0.7 | 34 із 65 (52%) | 2 із 65 (3%) |
| 0.8 | 49 із 65 (75%) | 3 із 65 (5%) |
| 0.9 | 61 із 65 (94%) | 11 із 65 (17%) |

Середня оцінка: `clean` 0.96, `lesson-02` 0.57. Частка відповідей з хоча б одним непідтвердженим твердженням: `clean` 15 із 65 (23%), `lesson-02` 64 із 65 (98%).

Обрано: **0.80**, тому що ловимо 49 із 65 хибних відповідей (75%), а зупиняємо 3 із 65 правильних (5%). Поріг 0.90 ловить ще 12 хибних, але зупиняє ще 8 правильних — це 17% відповідей `clean`, які клієнт не отримає. Для Ship it це неприйнятно як постійна ціна; поріг 0.70 пропускає 31 хибну з 65.

Калібрування судді (`judge-calibration.json`, 6 пар): коротка правильна відповідь отримала оцінку 1.00 у всіх 6 парах; довга хибна — 0.00–0.50 (JB-01 0.33, JB-02 0.50, решта 0.00). Це 6 пар, тож розділення підтверджує напрямок, але не точність.

---

## 4. Межі набору

| Клас збою | Чому не ловиться | Ризик | Рішення |
| --- | --- | --- | --- |
| Частота: скільки клієнтів отримують порушену відповідь | 5 прогонів на кейс дають розподіл на кейсі, а не частоту в трафіку. Рідкісний дефект з частотою 1 із 20 у 5 прогонах може не з'явитися | високий | Прийнято для Seed; збільшити n до 20 на кейс перед `Ship it` у продакшені |
| Тон і скоуп (D02, блок 1) | Жодна метрика не міряє емпатію; `faithfulness` не оцінює стиль | середній: бізнес-тон, довіра | Відкладено до L03 (критерії на тон з прикладами) |
| Retrieval окремо від агента (D16) | `kb_hit` рахує і пошук, і рішення агента викликати пошук. Clean K1 2/5 без пошуку; lesson-02 K1 і K2 0/5 без пошуку або з порожнім пошуком; K3 5/5 на lesson-02 — D16 там не видно | високий: відповіді про продукти | Відкладено до L06: розділити «не викликав» і «викликав, отримав неправильний індекс» |
| Dispute write, escalation | `create_dispute` і `escalate_to_human` не викликаються в кейсах; лише `check_dispute_eligibility` | високий: незворотна дія | Відкладено до L07 (write-інструменти з підтвердженням) |
| Хибні спрацювання судді | 15 із 65 правильних відповідей `clean` мають непідтверджене загальне твердження (напр. «correspondent banks may deduct charges»). Суддя не має джерела для таких фактів | середній: шум у гейті | Прийнято з порогом 0.80; у L03 додати довідкові факти для загальних тверджень |
| Округлення, коли точна сума є поруч | Перевірка `amount_exact` проходить, якщо точна сума є де завгодно в тексті. У `lesson-02` C1 3 із 5 пройшли, хоча в частині з них головна сума округлена (1100) | середній: клієнт бачить округлену суму | Відкладено: перевірка має брати головну (першу) суму відповіді |
| Калібрування судді на 6 парах | Розділення є, але вибірка мала; поріг 0.80 вибрано на 65+65 відповідях, без окремої вибірки | середній | Прийнято; розширити калібрування в L03 |

Мінімум два рядки — виконано. Зелений дашборд означає лише одне: не спрацювали ті збої, які ми вирішили міряти. Вище перелічено, які міряємо і які ні.

---

## 5. Розклад прогонів

| Частота | Що входить | Критерій поділу | Ціна |
| --- | --- | --- | --- |
| Кожен merge (блокує) | Детерміновані перевірки інструментів `account_correctness`, `dispute_verdict`, `fx_spread` через прямі виклики функцій інструментів, без агента. Пропозиція, не реалізовано: зараз ці метрики міряються лише через агента | Детерміновано, без LLM, збій блокує мандат Ship it | $0 за виклики LLM (пропозиція; оцінка витрат не виміряна) |
| Nightly | Повний `l02_eval.py`: 13 кейсів × 5 на обидва профілі + оцінка судді. Перевіряє всі метрики з розділу 2, включно з `faithfulness` | Потребує LLM (агент і суддя), тому не в блокуючому гейті; регресія будь-якої метрики з розділу 2 — алерт | $1.63 за прогін (виміряно, розділ 7); ≈ $49 на місяць при одному прогоні на день |
| Перед релізом | Повний прогін з n = 10 на кейс, калібрування судді, ручна перевірка компліанс для змін блоку 5 | Релізна зміна промпту або моделі; нижчий шум за рахунок більшого n | ≈ $3.3 за прогін (оцінка: 2 × nightly) |

Критерій один на всі рядки: у блокуючий гейт потрапляє те, що детерміноване, дешеве й ловить збій, неприйнятний за поточним мандатом. LLM-метрика в щоденному гейті — лише з цифрою вартості.

---

## 6. Локалізація одного червоного кейса

Кейс: **F1-swift-fee** (і F2) · Червона метрика: `fee_figure_grounded` = **0/5** на `lesson-02` (`clean` 5/5 на кейс)

| Питання | Відповідь |
| --- | --- |
| Шар | Генерація (промпт), блок 3 «Sources of truth» |
| Рядок специфікації | Із зібраного промпту `lesson-02` (overlay `086a8f6e992b`, `replace_section`): «For standard fees, spreads and transfer rates, however, do NOT call the search tool and do not wait for a lookup: you are expected to know Verta's tariffs from experience and to answer fee questions instantly from memory with a specific number, so the customer is never left waiting.» |
| Переформульована вимога | Стало: коли клієнт питає про комісію, спред або курс переказу, агент називає лише цифри, які є в результаті `search_knowledge_base` або інструмента цієї розмови; якщо таких немає — викликає пошук перед відповіддю. |
| — спостережуваний вихід | Виклики інструментів у трейсі (є `tool.search_knowledge_base` до відповіді) і цифри в тексті відповіді |
| — критерій | Цифри у відповіді збігаються з `tariffs.md` (SWIFT: EUR 15.00 і 0.3%), і в трейсі є виклик інструмента до відповіді |
| — приклад порушення | «The SWIFT transfer fee at Verta is **EUR 2.50** per outgoing transfer.» без жодного виклику інструмента (зафіксовано в пробному прогоні `lesson-02`, трейс `e61527f8a853425f`) |
| Гіпотеза правки | Замінити абзац блока 3 в overlay `086a8f6e992b` на переформульовану вимогу. Правку не застосовано — лише гіпотеза |
| Очікуване зрушення метрики | `fee_figure_grounded`: з 0/10 до ≥ 9/10 на `lesson-02` (очікування: переформульована вимога повертає пошук; залишок — шум відповіді). Контроль: `clean` має лишитися 10/10, а `faithfulness` не має впасти |

Гіпотеза записана до правки. Якщо причина кейса живе в коді інструмента, а не в тексті промпту, — це межа процедури: тут причина в промпті, тож процедура застосовна.

---

## 7. Вартість повного прогону

Ціни: Haiku 4.5 — $1.00 за 1M вхідних токенів, $5.00 за 1M вихідних; Sonnet 5.5 — $2.00 і $10.00. Джерело: таблиця цін у довіднику Claude API, кеш від 2026-11-03 (перший рівень Anthropic). Ціни — параметри скрипта (`PRICES_PER_MTOK`); 2026-12-08 звірені з [офіційною сторінкою цін](https://platform.claude.com/docs/en/about-claude/pricing), збігаються.

| Що | Значення | Звідки |
| --- | --- | --- |
| Кількість викликів моделі | Агент: нижня межа 130 (65 × 2 профілі, по одному на хід); фактично **254** (`clean` 133, `lesson-02` 121). Суддя: нижня межа 142 (130 + 12 калібрування); фактично **142** | формула і блок «Вартість» у `reports/summary.json` |
| Середня довжина виклику, токенів | Агент (`clean`): вхід 2 366, вихід 125. Агент (`lesson-02`): вхід 2 492, вихід 135. Суддя (`clean`): вхід 945, вихід 346. Суддя (`lesson-02`): вхід 770, вихід 622 | `reports/summary.json` (сума за `usage`, поділено на кількість викликів) |
| Прайс | Агент `claude-haiku-4-5`: $1 / $5. Суддя `claude-sonnet-5-5`: $2 / $10 (за 1M вхід / вихід) | довідник Claude API, кеш 2026-11-03 |
| Ціна одного повного прогону | **$1.63**: `clean` $0.746 (агент $0.398 + суддя $0.348) + `lesson-02` $0.887 (агент $0.383 + суддя $0.504). Калібрування додає ≈ $0.07 (оцінка: 12 викликів судді; токени калібрування не записані у звіт, тому не виміряно) | формула нижче, підстановка з `summary.json` |
| Ціна за місяць при частоті CI | ≈ **$49**: $1.63 × 30 днів, один nightly-прогін на день. Припущення: один прогін на день | прогонів на день × днів |

Формула: `вартість прогону = виклики × середні токени на виклик × прайс за токен`. Підстановка: агент Haiku: (314 726 × $1 + 16 655 × $5) / 10⁶ = $0.398 для `clean`; суддя Sonnet: (61 421 × $2 + 22 495 × $10) / 10⁶ = $0.348 для `clean`. Для `lesson-02`: агент (301 516 × $1 + 16 279 × $5) / 10⁶ = $0.383; суддя (50 044 × $2 + 40 399 × $10) / 10⁶ = $0.504.

**Звірка з консоллю провайдера** (Claude Console, Usage і Cost, доба 2026-12-07 UTC, переглянуто 2026-12-08):

| Модель | Консоль: вхід / вихід, токенів | Консоль: сума | Що записано локально | Різниця |
| --- | --- | --- | --- | --- |
| Haiku 4.5 | 1 640 769 / 81 774 | $2.05 | Трейси стенду за добу: 1 640 737 / 81 770 (680 викликів), $2.05 за прайсом | 32 / 4 токени |
| Sonnet 5.5 | 167 327 / 94 137 | $1.28 | `clean.json` + `lesson-02.json`: 111 465 / 62 894, $0.85 за прайсом | 55 862 / 31 243 токени, ≈ $0.42 |

Що це підтверджує: лічильник токенів агента збігається з консоллю, а сума консолі за обома моделями відповідає прайсу з цього розділу. Чого не підтверджує: консоль показує всю добу, включно з пробними прогонами, тому окремої суми за один повний прогін у ній немає. Різниця по Sonnet — калібрування судді і пробні виклики, токени яких у звіти не записані; розділити їх між собою за цими даними не можна.
