"""Доменная модель сыроварни. Не зависит от Qt и графического интерфейса."""
from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class AgitatorMode(str, Enum):
    OFF = "Выключено"
    STIRRING = "Перемешивание"
    CUTTING = "Резка (ножи-лиры)"


class ProcessStatus(str, Enum):
    READY = "Готово к запуску"
    RUNNING = "Выполняется"
    PAUSED = "Пауза"
    COMPLETED = "Завершено"
    EMERGENCY = "Аварийный останов"


@dataclass
class StageConfig:
    name: str
    duration_min: float
    target_temp_min: float
    target_temp_max: float
    target_ph_min: float
    target_ph_max: float
    agitator_mode: str
    agitator_rpm: int
    chamber_active: bool = False
    chamber_temp_min: float = 10.0
    chamber_temp_max: float = 12.0
    chamber_hum_min: float = 85.0
    chamber_hum_max: float = 88.0
    action_note: str = ""

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("Название этапа не может быть пустым.")
        if self.duration_min <= 0:
            raise ValueError(f"Этап «{self.name}»: длительность должна быть больше нуля.")
        ranges = [
            (self.target_temp_min, self.target_temp_max, "температуры массы"),
            (self.target_ph_min, self.target_ph_max, "pH массы"),
            (self.chamber_temp_min, self.chamber_temp_max, "температуры камеры"),
            (self.chamber_hum_min, self.chamber_hum_max, "влажности камеры"),
        ]
        for low, high, label in ranges:
            if low > high:
                raise ValueError(f"Этап «{self.name}»: нижняя граница {label} выше верхней.")
        if self.agitator_rpm < 0:
            raise ValueError(f"Этап «{self.name}»: обороты мешалки не могут быть отрицательными.")
        if self.chamber_hum_min < 0 or self.chamber_hum_max > 100:
            raise ValueError(f"Этап «{self.name}»: влажность должна быть в диапазоне 0–100%.")


@dataclass
class Sensor: # датчик
    name: str
    unit: str
    value: float = 0.0
    is_broken: bool = False

    def update(self, actual_value: float, noise: float = 0.02) -> None:
        if self.is_broken:
            self.value = float("nan")
            return
        self.value = round(actual_value + random.uniform(-noise, noise), 2)


class Actuator: # Исполнительный мехвнизм
    def __init__(self, name: str, power_kw: float = 0.0) -> None:
        self.name = name
        self.power_kw = power_kw
        self.is_active = False
        self.is_broken = False

    def turn_on(self) -> bool:
        if self.is_broken:
            self.is_active = False
            return False
        self.is_active = True
        return True

    def turn_off(self) -> None:
        self.is_active = False


class DosingPump(Actuator): # Дозатор
    def __init__(self, name: str, dose_ml: float) -> None:
        super().__init__(name, power_kw=0.1)
        self.dose_ml = dose_ml
        self.total_dispensed_ml = 0.0

    def inject(self) -> float:
        if self.is_broken:
            return 0.0
        self.total_dispensed_ml += self.dose_ml
        return self.dose_ml


class CheeseVat: # Сыродельная ванна
    """Упрощённая физическая модель сыродельной ванны для обучения и демонстрации."""

    def __init__(self) -> None:
        self.temp = 18.0
        self.ph = 6.65
        self.volume_l = 200.0
        self.sensor_temp = Sensor("Температура сырной массы", "°C")
        self.sensor_ph = Sensor("Кислотность сырной массы", "pH")
        self.heater = Actuator("Нагревательная рубашка", 6.0)
        self.cooler = Actuator("Контур охлаждения", 2.5)
        self.pump_starter = DosingPump("Дозатор закваски", 50.0)
        self.pump_rennet = DosingPump("Дозатор сычужного фермента", 25.0)
        self.pump_calcium = DosingPump("Дозатор хлористого кальция", 15.0)
        self.agitator_mode = AgitatorMode.OFF
        self.agitator_rpm = 0
        self.rotation_angle = 0.0
        self.refresh_sensors()

    def all_actuators(self) -> list[Actuator]:
        return [self.heater, self.cooler, self.pump_starter, self.pump_rennet,
                self.pump_calcium]

    def refresh_sensors(self) -> None:
        self.sensor_temp.update(self.temp)
        self.sensor_ph.update(self.ph)

    def step_physics(self, dt_min: float, ambient_temp: float = 20.0) -> None:
        # Упрощённая тепловая инерция, сохранённая из пользовательского прототипа.
        self.temp += (ambient_temp - self.temp) * 0.008 * dt_min
        if self.heater.is_active:
            self.temp += 2.2 * dt_min
        if self.cooler.is_active:
            self.temp -= 2.8 * dt_min

        # Демонстрационная модель снижения pH в зависимости от температуры.
        self.ph -= (0.006 if self.temp >= 30.0 else 0.002) * dt_min
        self.ph = max(3.0, min(7.5, self.ph))

        if self.agitator_mode != AgitatorMode.OFF:
            self.rotation_angle = (self.rotation_angle + self.agitator_rpm * 6 * dt_min) % 360
        self.refresh_sensors()


class AgingChamber: # Камера созревания 
    """Упрощённая модель климата камеры созревания."""

    def __init__(self) -> None:
        self.temp = 18.0
        self.humidity = 65.0
        self.sensor_temp = Sensor("Температура воздуха камеры", "°C")
        self.sensor_hum = Sensor("Относительная влажность камеры", "%")
        self.humidifier = Actuator("Увлажнитель", 0.4)
        self.dehumidifier = Actuator("Осушитель", 0.6)
        self.climate_cooler = Actuator("Охладитель камеры", 1.2)
        self.climate_heater = Actuator("Нагреватель камеры", 1.5)
        self.door_open = False
        self.refresh_sensors()

    def all_actuators(self) -> list[Actuator]:
        return [self.humidifier, self.dehumidifier, self.climate_cooler,
                self.climate_heater]

    def refresh_sensors(self) -> None:
        self.sensor_temp.update(self.temp, noise=0.05)
        self.sensor_hum.update(self.humidity, noise=0.1)

    def step_physics(self, dt_min: float, ambient_temp: float = 20.0,
                     ambient_hum: float = 50.0) -> None:
        drift_rate = 0.05 if not self.door_open else 0.4
        self.temp += (ambient_temp - self.temp) * drift_rate * dt_min
        self.humidity += (ambient_hum - self.humidity) * drift_rate * dt_min

        if self.humidifier.is_active:
            self.humidity += 4.0 * dt_min
        if self.dehumidifier.is_active:
            self.humidity -= 3.5 * dt_min
        if self.climate_cooler.is_active:
            self.temp -= 2.0 * dt_min
        if self.climate_heater.is_active:
            self.temp += 1.5 * dt_min

        self.humidity = max(0.0, min(100.0, self.humidity))
        self.refresh_sensors()


@dataclass
class ProcessEvent: # Событие журнала
    simulation_min: float
    source: str
    message: str
    severity: str = "INFO"


@dataclass
class ProcessSample: # измерения для графиков
    simulation_min: float
    vat_temp: float
    vat_ph: float
    chamber_temp: float
    chamber_humidity: float
