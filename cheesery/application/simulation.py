"""Сервис симуляции технологического процесса и авторегулирования."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict
from typing import Deque, Iterable

from cheesery.domain.models import (
    AgitatorMode, AgingChamber, CheeseVat, ProcessEvent, ProcessSample,
    ProcessStatus, StageConfig,
)
from cheesery.domain.recipes import validate_recipe


class SimulationService:
    """Оркестратор доменной модели. Один вызов tick() = один шаг симуляции."""

    def __init__(self, recipe_name: str, stages: list[StageConfig], history_limit: int = 5000):
        validate_recipe(stages)
        self.recipe_name = recipe_name
        self.stages = [StageConfig(**asdict(stage)) for stage in stages]
        self.vat = CheeseVat()
        self.chamber = AgingChamber()
        self.status = ProcessStatus.READY
        self.current_stage_idx = 0
        self.stage_time_min = 0.0
        self.total_time_min = 0.0
        self.total_energy_kwh = 0.0
        self.events: list[ProcessEvent] = []
        self.samples: Deque[ProcessSample] = deque(maxlen=history_limit)
        self._active_faults: set[str] = set()
        self._record_sample()
        self._log("СИСТЕМА", "Симулятор инициализирован. Оборудование виртуальное.")

    @property
    def current_stage(self) -> StageConfig | None:
        if 0 <= self.current_stage_idx < len(self.stages):
            return self.stages[self.current_stage_idx]
        return None

    @property
    def progress_percent(self) -> int:
        stage = self.current_stage
        if stage is None:
            return 100 if self.status == ProcessStatus.COMPLETED else 0
        return max(0, min(100, int(self.stage_time_min / stage.duration_min * 100)))

    @property
    def safety_status(self) -> str:
        all_actuators = self.vat.all_actuators() + self.chamber.all_actuators()
        faults = (
            any(actuator.is_broken for actuator in all_actuators) or
            self.chamber.door_open or self.vat.sensor_temp.is_broken or
            self.vat.sensor_ph.is_broken or self.chamber.sensor_temp.is_broken or
            self.chamber.sensor_hum.is_broken
        )
        return "ВНИМАНИЕ" if faults else "В НОРМЕ"

    def _log(self, source: str, message: str, severity: str = "INFO") -> None:
        self.events.append(ProcessEvent(self.total_time_min, source, message, severity))

    def start(self) -> bool:
        if self.status not in (ProcessStatus.READY, ProcessStatus.PAUSED):
            return False
        self.status = ProcessStatus.RUNNING
        self._log("ОПЕРАТОР", "Технологический процесс запущен.")
        if self.stage_time_min == 0 and self.total_time_min == 0:
            self._enter_stage(self.current_stage)
        return True

    def pause(self) -> bool:
        if self.status != ProcessStatus.RUNNING:
            return False
        self.status = ProcessStatus.PAUSED
        self._turn_off_process_actuators()
        self._log("ОПЕРАТОР", "Технологический процесс приостановлен.")
        return True

    def emergency_stop(self) -> None:
        self.status = ProcessStatus.EMERGENCY
        self._turn_off_process_actuators()
        self._log("АВАРИЯ", "Аварийный останов: исполнительные механизмы отключены.", "CRITICAL")

    def reset(self) -> None:
        recipe_name = self.recipe_name
        stages = [StageConfig(**asdict(stage)) for stage in self.stages]
        self.__init__(recipe_name, stages, history_limit=self.samples.maxlen or 5000)
        self._log("ОПЕРАТОР", "Состояние симуляции сброшено.")

    def set_recipe(self, recipe_name: str, stages: list[StageConfig]) -> None:
        if self.status == ProcessStatus.RUNNING:
            raise RuntimeError("Нельзя менять рецепт во время выполнения процесса.")
        validate_recipe(stages)
        self.recipe_name = recipe_name
        self.stages = [StageConfig(**asdict(stage)) for stage in stages]
        self.current_stage_idx = 0
        self.stage_time_min = 0.0
        self.total_time_min = 0.0
        self.total_energy_kwh = 0.0
        self.vat = CheeseVat()
        self.chamber = AgingChamber()
        self.status = ProcessStatus.READY
        self.events.clear()
        self.samples.clear()
        self._active_faults.clear()
        self._record_sample()
        self._log("РЕЦЕПТ", f"Загружена рецептура: {recipe_name}.")

    def add_acidity_disturbance(self, delta_ph: float = -0.4) -> None:
        self.vat.ph = max(3.0, min(7.5, self.vat.ph + delta_ph))
        self.vat.refresh_sensors()
        self._log("ВОЗМУЩЕНИЕ", f"Имитировано изменение pH: {delta_ph:+.2f}.", "WARNING")

    def toggle_heater_fault(self) -> bool:
        self.vat.heater.is_broken = not self.vat.heater.is_broken
        if self.vat.heater.is_broken:
            self.vat.heater.turn_off()
        state = "НЕИСПРАВЕН" if self.vat.heater.is_broken else "ИСПРАВЕН"
        self._log("ТЕСТ/СБОЙ", f"Нагреватель: {state}.", "WARNING" if self.vat.heater.is_broken else "INFO")
        return self.vat.heater.is_broken

    def toggle_chamber_door(self) -> bool:
        self.chamber.door_open = not self.chamber.door_open
        state = "открыта" if self.chamber.door_open else "закрыта"
        self._log("КАМЕРА", f"Дверь камеры {state}.", "WARNING" if self.chamber.door_open else "INFO")
        return self.chamber.door_open

    def tick(self, dt_min: float) -> None:
        if self.status != ProcessStatus.RUNNING:
            return
        if dt_min <= 0:
            raise ValueError("Шаг симуляции должен быть больше нуля.")

        stage = self.current_stage
        if stage is None:
            self._complete()
            return

        self._apply_regulators(stage, dt_min)
        self.vat.step_physics(dt_min)
        self.chamber.step_physics(dt_min)

        self.total_time_min += dt_min
        self.stage_time_min += dt_min
        active_power = sum(
            actuator.power_kw
            for actuator in self.vat.all_actuators() + self.chamber.all_actuators()
            if actuator.is_active
        )
        self.total_energy_kwh += active_power * (dt_min / 60.0)
        self._record_sample()

        if self.stage_time_min >= stage.duration_min:
            self.stage_time_min = min(self.stage_time_min, stage.duration_min)
            self._finish_current_stage()

    def _apply_regulators(self, stage: StageConfig, dt_min: float) -> None:
        if stage.chamber_active:
            self.vat.heater.turn_off()
            self.vat.cooler.turn_off()
            self.vat.agitator_mode = AgitatorMode.OFF
            self.vat.agitator_rpm = 0
            self._control_chamber(stage)
            return

        self._turn_off_chamber_actuators()

        if self.vat.sensor_temp.is_broken:
            self.vat.heater.turn_off()
            self.vat.cooler.turn_off()
            self._log_once("vat_temp_sensor", "БЛОКИРОВКА", "Неисправен датчик температуры ванны; нагрев и охлаждение отключены.")
        else:
            measured_temp = self.vat.sensor_temp.value
            if measured_temp < stage.target_temp_min:
                self.vat.cooler.turn_off()
                if not self.vat.heater.turn_on():
                    self._log_once("heater_failed", "АВТОМАТИКА", "Нагрев не включён: нагреватель неисправен.", "WARNING")
            elif measured_temp > stage.target_temp_max:
                self.vat.heater.turn_off()
                self.vat.cooler.turn_on()
            else:
                self.vat.heater.turn_off()
                self.vat.cooler.turn_off()

        if self.vat.sensor_ph.is_broken:
            self._log_once("vat_ph_sensor", "БЛОКИРОВКА", "Неисправен датчик pH; коррекция кислотности отключена.", "WARNING")
        elif self.vat.sensor_ph.value < stage.target_ph_min:
            # Упрощённая имитация частичной промывки зерна.
            self.vat.ph += 0.015 * dt_min
            self.vat.ph = min(self.vat.ph, 7.5)
            self._log_once("ph_wash", "АВТОРЕГУЛИРОВАНИЕ", "pH ниже нижней границы: выполнена условная частичная промывка зерна.", "WARNING")
        else:
            self._active_faults.discard("ph_wash")

        self._apply_agitator(stage)

    def _control_chamber(self, stage: StageConfig) -> None:
        if self.chamber.sensor_hum.is_broken:
            self.chamber.humidifier.turn_off()
            self.chamber.dehumidifier.turn_off()
            self._log_once("chamber_hum_sensor", "БЛОКИРОВКА", "Неисправен датчик влажности; климат-контроль влажности отключён.", "WARNING")
        else:
            humidity = self.chamber.sensor_hum.value
            if humidity < stage.chamber_hum_min:
                self.chamber.dehumidifier.turn_off()
                self.chamber.humidifier.turn_on()
            elif humidity > stage.chamber_hum_max:
                self.chamber.humidifier.turn_off()
                self.chamber.dehumidifier.turn_on()
            else:
                self.chamber.humidifier.turn_off()
                self.chamber.dehumidifier.turn_off()

        if self.chamber.sensor_temp.is_broken:
            self.chamber.climate_cooler.turn_off()
            self.chamber.climate_heater.turn_off()
            self._log_once("chamber_temp_sensor", "БЛОКИРОВКА", "Неисправен датчик температуры камеры; терморегуляция отключена.", "WARNING")
        else:
            temp = self.chamber.sensor_temp.value
            if temp < stage.chamber_temp_min:
                self.chamber.climate_cooler.turn_off()
                self.chamber.climate_heater.turn_on()
            elif temp > stage.chamber_temp_max:
                self.chamber.climate_heater.turn_off()
                self.chamber.climate_cooler.turn_on()
            else:
                self.chamber.climate_heater.turn_off()
                self.chamber.climate_cooler.turn_off()

    def _apply_agitator(self, stage: StageConfig) -> None:
        if stage.agitator_mode == AgitatorMode.STIRRING.value:
            self.vat.agitator_mode = AgitatorMode.STIRRING
        elif stage.agitator_mode == AgitatorMode.CUTTING.value:
            self.vat.agitator_mode = AgitatorMode.CUTTING
        else:
            self.vat.agitator_mode = AgitatorMode.OFF
        self.vat.agitator_rpm = stage.agitator_rpm if self.vat.agitator_mode != AgitatorMode.OFF else 0

    def _finish_current_stage(self) -> None:
        finished = self.current_stage
        if finished:
            self._log("ТЕХПРОЦЕСС", f"Завершён этап: «{finished.name}».")
        self.current_stage_idx += 1
        self.stage_time_min = 0.0
        if self.current_stage_idx >= len(self.stages):
            self._complete()
            return
        next_stage = self.current_stage
        self._log("ТЕХПРОЦЕСС", f"Переход на этап {self.current_stage_idx + 1}: «{next_stage.name}».")
        self._enter_stage(next_stage)

    def _enter_stage(self, stage: StageConfig | None) -> None:
        if stage is None:
            return
        name = stage.name.lower()
        if "закваск" in name or "закваш" in name:
            dose = self.vat.pump_starter.inject()
            self._log("ДОЗАТОР", f"Условно внесено закваски: {dose:.1f} мл.")
        if any(word in name for word in ("сгусток", "коагуляц", "свертыв", "свертывание")):
            dose = self.vat.pump_rennet.inject()
            self._log("ДОЗАТОР", f"Условно внесено сычужного фермента: {dose:.1f} мл.")
        if "кальц" in name:
            dose = self.vat.pump_calcium.inject()
            self._log("ДОЗАТОР", f"Условно внесено хлористого кальция: {dose:.1f} мл.")

    def _complete(self) -> None:
        self.status = ProcessStatus.COMPLETED
        self._turn_off_process_actuators()
        self._log("УСПЕХ", "Все этапы технологической карты завершены.")

    def _turn_off_chamber_actuators(self) -> None:
        for actuator in self.chamber.all_actuators():
            actuator.turn_off()

    def _turn_off_process_actuators(self) -> None:
        for actuator in self.vat.all_actuators() + self.chamber.all_actuators():
            actuator.turn_off()
        self.vat.agitator_mode = AgitatorMode.OFF
        self.vat.agitator_rpm = 0

    def _log_once(self, key: str, source: str, message: str, severity: str = "INFO") -> None:
        if key not in self._active_faults:
            self._log(source, message, severity)
            self._active_faults.add(key)

    def _record_sample(self) -> None:
        self.samples.append(ProcessSample(
            simulation_min=self.total_time_min,
            vat_temp=self.vat.sensor_temp.value,
            vat_ph=self.vat.sensor_ph.value,
            chamber_temp=self.chamber.sensor_temp.value,
            chamber_humidity=self.chamber.sensor_hum.value,
        ))
