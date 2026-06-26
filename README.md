# Ad Agent — самооптимизирующий рекламный агент (прототип)

Прототип по ТЗ: агент ведёт рекламу как маркетолог, следит за **показами, CPC, заявками и конверсиями**, сам подкручивает ставки/бюджеты и **учится на метриках**.

Площадки: **Yandex, Google, Instagram, Telegram** — через единый адаптер. Сейчас работает реалистичный мок; live-адаптеры — заглушки под API-ключи.

Подробный разбор «как собирал и почему»: **[BUILD.md](BUILD.md)**

---

## Быстрый старт

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

python cli.py platforms        # список площадок
python cli.py simulate 48      # прогон 12 часов (48 × 15 мин)
python server.py               # → http://127.0.0.1:8000
```

---

## Соответствие ТЗ

| Требование | Реализация |
|------------|------------|
| Любая площадка | `AdPlatformAdapter` + `registry.py` |
| Яндекс / Google / Instagram / Telegram | 5 кампаний в моке + stubs (`yandex.py`, `google.py`, …) |
| CPC, показы, заявки | `impressions`, `cpc`, `leads`, `cpl` |
| Конверсии, выгода | `conversions`, `cpa`, `roas` |
| Самоподкрутка | `optimizer/engine.py` — bid, budget, pause |
| Самообучение | `metrics/store.py` → `campaign_learning` |
| Рабочее ядро, не идеал | мок вместо live API |
| Архитектура | см. ниже |
| Потыкать | CLI + веб-дашборд |

---

## Архитектура

```
┌──────────────────────────────────────────────────────────┐
│                     AdAgent (agent.py)                    │
│        observe → compute → learn → decide → act → log     │
└─────────┬─────────────────┬─────────────────┬────────────┘
          │                 │                 │
   ┌──────▼──────┐   ┌──────▼──────┐   ┌──────▼──────┐
   │  Adapters   │   │   Metrics   │   │  Optimizer  │
   │ mock + stubs│   │ collector + │   │   engine    │
   │             │   │ SQLite store│   │             │
   └─────────────┘   └─────────────┘   └─────────────┘
```

### 1. Адаптеры (`ad_agent/adapters/`)

Единый контракт для любой площадки:

```python
list_campaigns()      # кампании
get_stats()           # показы, клики, расход, заявки, конверсии
set_bid()             # ставка
set_daily_budget()    # бюджет
set_status()          # пауза / старт
```

**Мок** (`mock_platform.py`) — аукцион, скрытое качество аудитории, шум. Агент не знает «какая кампания лучше» — находит экспериментами.

### 2. Метрики (`ad_agent/metrics/`)

Воронка: `показ → клик → заявка → конверсия`

| KPI | Формула |
|-----|---------|
| CPC | spend / clicks |
| CPL | spend / leads (заявка) |
| CPA | spend / conversions |
| CTR | clicks / impressions |
| ROAS | revenue / spend |

История в SQLite: снимки, действия с причинами, обучение (скользящее среднее CPL/CPA/ROAS).

### 3. Самооптимизация (`ad_agent/optimizer/engine.py`)

| Сигнал | Действие |
|--------|----------|
| Расход без заявок | Пауза |
| CPL выше цели | Снизить ставку |
| CPA выше цели | Снизить ставку |
| CPL/CPA ниже цели + ROAS ок | Нарастить ставку |
| CPC выше лимита | Снизить ставку |
| Слабая vs сильная кампания | Перелить 15% бюджета |

**Обучение:** `α = min(0.35, 2/n)` — оптимизатор смешивает текущие метрики с накопленным опытом.

### 4. Цикл агента

```python
stats = platform.get_stats()
metrics = collector.compute(stats)       # CPC, CPL, CPA, ROAS…
store.save(metrics)
learning = store.get_learning()
actions = optimizer.decide(campaigns, metrics, learning)
apply(actions)                           # bid / budget / pause
```

---

## CLI

| Команда | Описание |
|---------|----------|
| `python cli.py platforms` | Список площадок |
| `python cli.py simulate 48` | Симуляция, таблица до/после |
| `python cli.py tick` | Один цикл оптимизации |
| `python cli.py status --warmup 16` | Состояние после прогрева |

Параметры: `--platform mock --target-cpl 200 --target-cpa 500 --target-roas 3.0 --max-cpc 80`

---

## Структура

```
ядро/
├── ad_agent/
│   ├── agent.py                 # оркестратор
│   ├── models.py
│   ├── adapters/                # base, mock, yandex, google, instagram, telegram
│   ├── metrics/                 # collector, store
│   └── optimizer/               # engine
├── cli.py
├── server.py
├── static/index.html
├── BUILD.md                     # как собирал (текст вместо видео)
└── requirements.txt
```

---

## Live API (следующий шаг)

Реализовать `YandexDirectAdapter.get_stats()` через API v5 — ядро агента не меняется.

```bash
# пока нет ключей — понятная ошибка:
python cli.py tick --platform yandex
```
