from dataclasses import replace

import pytest

from cheesery.application.simulation import SimulationService
from cheesery.domain.models import ProcessStatus
from cheesery.domain.recipes import clone_recipe


def test_start_tick_and_stage_transition():
    stages = clone_recipe("Гауда (Gouda)")
    stages[0] = replace(stages[0], duration_min=0.1)
    simulation = SimulationService("Test", stages)
    assert simulation.start() is True
    simulation.tick(0.1)
    assert simulation.current_stage_idx == 1
    assert simulation.status == ProcessStatus.RUNNING
    assert any("Завершён этап" in event.message for event in simulation.events)


def test_pause_and_resume():
    simulation = SimulationService("Test", clone_recipe("Гауда (Gouda)"))
    assert simulation.start()
    assert simulation.pause()
    assert simulation.status == ProcessStatus.PAUSED
    assert simulation.start()
    assert simulation.status == ProcessStatus.RUNNING


def test_emergency_stop_deenergizes_actuators():
    simulation = SimulationService("Test", clone_recipe("Гауда (Gouda)"))
    simulation.start()
    simulation.vat.heater.turn_on()
    simulation.chamber.humidifier.turn_on()
    simulation.emergency_stop()
    assert simulation.status == ProcessStatus.EMERGENCY
    assert not simulation.vat.heater.is_active
    assert not simulation.chamber.humidifier.is_active


def test_temperature_interlock_does_not_run_heater_and_cooler_together():
    simulation = SimulationService("Test", clone_recipe("Гауда (Gouda)"))
    simulation.vat.temp = 18.0
    simulation.vat.refresh_sensors()
    simulation.start()
    simulation.tick(0.05)
    assert not (simulation.vat.heater.is_active and simulation.vat.cooler.is_active)


def test_chamber_humidity_controller():
    stages = clone_recipe("Гауда (Gouda)")
    chamber_stage = replace(stages[-1], duration_min=100)
    simulation = SimulationService("Test", [chamber_stage])
    simulation.chamber.humidity = 60.0
    simulation.chamber.refresh_sensors()
    simulation.start()
    simulation.tick(0.05)
    assert simulation.chamber.humidifier.is_active
    assert not simulation.chamber.dehumidifier.is_active


def test_recipe_cannot_change_while_running():
    stages = clone_recipe("Гауда (Gouda)")
    simulation = SimulationService("Test", stages)
    simulation.start()
    with pytest.raises(RuntimeError):
        simulation.set_recipe("Other", stages)
