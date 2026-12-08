# Архитектура MVP

## 1. Архитектурный стиль

MVP построен по упрощённой слоистой архитектуре с направлением зависимостей к доменной модели:

- **UI / Presentation (`cheesery.ui`)** — PyQt6, SCADA-мнемосхемы, таблицы, графики и обработчики пользовательских действий.
- **Application (`cheesery.application`)** — сценарии приложения: шаг симуляции, управление состояниями процесса, авторегуляторы, импорт/экспорт рецептов и генерация отчётов.
- **Domain (`cheesery.domain`)** — сущности и правила предметной области: сыродельная ванна, камера, датчики, исполнительные механизмы, этапы рецептуры и состояния процесса.
- **Infrastructure (в MVP встроен в сервисы приложения)** — файловые адаптеры JSON/XLSX/DOCX. При дальнейшем развитии их стоит вынести в отдельный пакет.

Слой `domain` не импортирует PyQt, Matplotlib или файловые UI-компоненты. Благодаря этому основная логика тестируется независимо от GUI.

## 2. Контекст компонентов

```mermaid
flowchart LR
    Operator[Оператор] --> UI[PyQt6 UI / SCADA]
    UI --> App[Application Services]
    App --> Domain[Domain Model]
    Domain --> Vat[Сыродельная ванна]
    Domain --> Chamber[Камера созревания]
    Domain --> Sensors[Датчики]
    Domain --> Actuators[Исполнительные механизмы]
    App --> JSON[JSON рецептуры]
    App --> XLSX[XLSX отчёт]
    App --> DOCX[DOCX отчёт]
    Domain --> Events[События и измерения]
    Events --> UI
```

## 3. Структура модулей

| Модуль | Ответственность |
|---|---|
| `domain/models.py` | `StageConfig`, `Sensor`, `Actuator`, `DosingPump`, `CheeseVat`, `AgingChamber`, `ProcessEvent`, `ProcessSample`, перечисления |
| `domain/recipes.py` | пресеты рецептов, копирование и валидация этапов |
| `application/simulation.py` | состояние процесса, шаг виртуального времени, физическая эмуляция, авторегуляторы, аварийные действия, события, энергетический расчёт |
| `application/recipe_io.py` | проверяемый импорт/экспорт JSON технологических карт; совместимость со списковой структурой прежнего `main.py` |
| `application/reporting.py` | технологический паспорт и листы измерений/событий в XLSX, отчёт DOCX |
| `ui/scada_widgets.py` | графическое представление ванны и климатической камеры |
| `ui/main_window.py` | сборка экранов, таймер, команды оператора, графики, таблица рецепта, сообщения и диалоги |
| `main.py` | запуск QApplication и главного окна |

## 4. Основные классы и отношения

```mermaid
classDiagram
    class SimulationService {
      +recipe_name: str
      +status: ProcessStatus
      +current_stage_idx: int
      +total_time_min: float
      +total_energy_kwh: float
      +start()
      +pause()
      +reset()
      +emergency_stop()
      +tick(dt_min)
      +set_recipe(name, stages)
    }
    class StageConfig {
      +name: str
      +duration_min: float
      +target_temp_min: float
      +target_temp_max: float
      +target_ph_min: float
      +target_ph_max: float
      +agitator_mode: str
      +agitator_rpm: int
      +chamber_active: bool
      +validate()
    }
    class CheeseVat {
      +temp: float
      +ph: float
      +step_physics(dt_min)
    }
    class AgingChamber {
      +temp: float
      +humidity: float
      +door_open: bool
      +step_physics(dt_min)
    }
    class Sensor {
      +name: str
      +unit: str
      +value: float
      +is_broken: bool
      +update(actual_value)
    }
    class Actuator {
      +name: str
      +power_kw: float
      +is_active: bool
      +is_broken: bool
      +turn_on()
      +turn_off()
    }
    class DosingPump {
      +dose_ml: float
      +total_dispensed_ml: float
      +inject()
    }
    class MainWindow {
      +start()
      +pause()
      +reset()
      +refresh_ui()
    }
    SimulationService *-- CheeseVat
    SimulationService *-- AgingChamber
    SimulationService o-- StageConfig
    CheeseVat *-- Sensor
    AgingChamber *-- Sensor
    CheeseVat *-- Actuator
    AgingChamber *-- Actuator
    Actuator <|-- DosingPump
    MainWindow --> SimulationService
```

## 5. Цикл симуляции

```mermaid
sequenceDiagram
    actor Operator as Оператор
    participant UI as MainWindow / QTimer
    participant Sim as SimulationService
    participant Ctrl as Авторегуляторы
    participant Plant as Ванна и камера
    participant Log as Журнал / история
    Operator->>UI: Старт процесса
    UI->>Sim: start()
    loop Каждые 100 мс реального времени
        UI->>Sim: tick(dt_min)
        Sim->>Ctrl: применить целевые диапазоны текущего этапа
        Ctrl->>Plant: включить/отключить актуаторы
        Sim->>Plant: step_physics(dt_min)
        Plant-->>Sim: новые значения датчиков
        Sim->>Log: записать измерения и события
        Sim->>Sim: обновить время, энергию и прогресс
        Sim-->>UI: обновлённое состояние
        UI->>UI: перерисовать мнемосхему и графики
    end
    Operator->>UI: Аварийный останов
    UI->>Sim: emergency_stop()
    Sim->>Plant: отключить исполнительные механизмы
    Sim->>Log: записать событие CRITICAL
```

## 6. Алгоритмы управления MVP

### Ванна

- Если измеренная температура ниже нижней границы этапа — охлаждение отключается, включается нагрев.
- Если выше верхней границы — нагрев отключается, включается охлаждение.
- Внутри диапазона оба контура выключены.
- Одновременная работа нагрева и охлаждения предотвращается логикой переключения.
- Если датчик температуры неисправен, оба контура выключаются.
- pH при выходе ниже целевой нижней границы корректируется условной моделью частичной промывки зерна.
- Режим и обороты мешалки задаются активным этапом.

### Камера

- Влажность ниже минимума — увлажнитель; выше максимума — осушитель; внутри диапазона оба выключены.
- Температура ниже минимума — нагреватель; выше максимума — охладитель; внутри диапазона оба выключены.
- При неисправности соответствующего датчика его климатический контур выключается.
- Открытая дверь увеличивает скорость дрейфа параметров к условиям цеха.

### Переходы состояний процесса

`READY → RUNNING → PAUSED → RUNNING → COMPLETED`.

Из `RUNNING` или `PAUSED` оператор может перейти в `EMERGENCY`. После `COMPLETED` или `EMERGENCY` повторный пуск возможен только после `RESET`.

## 7. Модель данных

- **StageConfig** — настройки одного этапа рецептуры.
- **Recipe** (пока не выделен отдельным классом) — именованный список `StageConfig`.
- **ProcessSample** — точка временного ряда: время, температура ванны, pH, температура камеры, влажность.
- **ProcessEvent** — время симуляции, источник, сообщение, серьёзность.
- **Sensor / Actuator** — виртуальные аппаратные объекты с состоянием исправности.

Персистентная БД в MVP отсутствует. История измерений и события живут в памяти до закрытия приложения; выгрузить их можно в XLSX/DOCX.

## 8. Границы MVP и развитие до промышленной системы

1. Добавить `RecipeRepository`, `BatchRepository` и постоянное хранилище SQLite/PostgreSQL.
2. Вынести экспорт и JSON-адаптеры в `infrastructure`.
3. Ввести интерфейсы `SensorGateway` и `ActuatorGateway`; подключать PLC через отдельный адаптер (например, OPC UA), не связывая UI с оборудованием.
4. Разделить демонстрационные и утверждённые технологом рецептуры, хранить автора, дату и версию каждой редакции.
5. Реализовать аппаратные interlock/safety PLC, подтверждения опасных команд, тревоги и аудит. Программный аварийный останов MVP не заменяет аппаратную защиту.
6. Валидировать динамическую модель по данным реальной установки и технологическим требованиям.

## 9. Допущения при переносе исходного кода

- Пресеты и их временные интервалы перенесены из исходного `main.py` без подмены данными PDF.
- В исходном `main.py` пресет «Гауда» содержит 7 этапов и 31,5 симуляционной минуты; технологический регламент в отдельном PDF содержит 9 этапов и иной масштаб длительностей. Требуется выбрать утверждённый источник рецепта до производственного использования.
- Нагрев камеры добавлен как исполнительный механизм, поскольку он предусмотрен постановкой задачи, но отсутствовал в исходном коде.
- Все коэффициенты динамики — демонстрационные эвристики исходного прототипа, а не расчётные характеристики реального оборудования.
