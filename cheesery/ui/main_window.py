"""Главное окно PyQt6. UI зависит от application/domain, но не наоборот."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from cheesery.application.recipe_io import export_recipe_json, import_recipe_json
from cheesery.application.reporting import export_excel, export_word
from cheesery.application.simulation import SimulationService
from cheesery.domain.models import ProcessStatus, StageConfig
from cheesery.domain.recipes import DEFAULT_RECIPES, clone_recipe
from cheesery.ui.scada_widgets import ScadaChamberWidget, ScadaVatWidget


class MainWindow(QMainWindow):
    TIMER_INTERVAL_MS = 100

    def __init__(self):
        super().__init__()
        self.setWindowTitle("АСУ ТП «Автоматизированная сыроварня» — MVP")
        self.resize(1500, 900)
        first_recipe = next(iter(DEFAULT_RECIPES))
        self.simulation = SimulationService(first_recipe, clone_recipe(first_recipe))
        self._rendered_event_count = 0
        self._chart_counter = 0
        self.timer = QTimer(self)
        self.timer.setInterval(self.TIMER_INTERVAL_MS)
        self.timer.timeout.connect(self._simulation_tick)
        self._build_ui()
        self._append_new_events()
        self._refresh_ui()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter)

        # Левая зона: SCADA и управление.
        left = QWidget()
        left_layout = QVBoxLayout(left)
        scada_box = QGroupBox("Технологические зоны / SCADA")
        scada_layout = QHBoxLayout(scada_box)
        self.vat_widget = ScadaVatWidget(self.simulation.vat)
        self.chamber_widget = ScadaChamberWidget(self.simulation.chamber)
        scada_layout.addWidget(self.vat_widget)
        scada_layout.addWidget(self.chamber_widget)
        left_layout.addWidget(scada_box, 1)

        control_box = QGroupBox("Управление симуляцией")
        control_layout = QVBoxLayout(control_box)
        buttons = QHBoxLayout()
        self.btn_start = QPushButton("Старт процесса")
        self.btn_pause = QPushButton("Пауза")
        self.btn_reset = QPushButton("Сброс")
        self.btn_emergency = QPushButton("Аварийный останов")
        self.btn_next = QPushButton("Следующий этап")
        self.btn_start.clicked.connect(self._start)
        self.btn_pause.clicked.connect(self._pause)
        self.btn_reset.clicked.connect(self._reset)
        self.btn_reset.clicked.connect(self._next)
        self.btn_emergency.clicked.connect(self._emergency_stop)
        self.btn_start.setStyleSheet("background:#27ae60;color:white;font-weight:bold;padding:7px")
        self.btn_emergency.setStyleSheet("background:#c0392b;color:white;font-weight:bold;padding:7px")
        for button in (self.btn_start, self.btn_pause, self.btn_reset, self.btn_emergency, self.btn_next):
            buttons.addWidget(button)
        control_layout.addLayout(buttons)

        settings = QFormLayout()
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.01, 120.0)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setSingleStep(0.25)
        self.speed_spin.setValue(0.5)
        self.speed_spin.setSuffix(" сим. мин / реальную сек")
        settings.addRow("Скорость времени:", self.speed_spin)
        control_layout.addLayout(settings)

        self.stage_label = QLabel("Этап не выбран")
        self.stage_label.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setFormat("Прогресс этапа: %p%")
        control_layout.addWidget(self.stage_label)
        control_layout.addWidget(self.progress)
        left_layout.addWidget(control_box)




        # Новая кнопка
        #self.btn_check = QPushButton("Проверить датчики")
        #self.btn_check.clicked.connect(self._check_sensors)
        #control_layout.addWidget(self.btn_check)

        stress_box = QGroupBox("Тестовые возмущения / QA")
        stress_layout = QHBoxLayout(stress_box)
        self.btn_heater_fault = QPushButton("Сбой ТЭНа")
        self.btn_acid = QPushButton("Скачок pH")
        self.btn_door = QPushButton("Открыть / закрыть камеру")
        self.btn_heater_fault.clicked.connect(self._toggle_heater_fault)
        self.btn_acid.clicked.connect(self._acid_disturbance)
        self.btn_door.clicked.connect(self._toggle_door)
        stress_layout.addWidget(self.btn_heater_fault)
        stress_layout.addWidget(self.btn_acid)
        stress_layout.addWidget(self.btn_door)
        left_layout.addWidget(stress_box)
        splitter.addWidget(left)

        # Правая зона: тренды, рецептура и журнал.
        tabs = QTabWidget()
        tabs.addTab(self._build_trends_tab(), "Тренды")
        tabs.addTab(self._build_recipe_tab(), "Технологическая карта")
        tabs.addTab(self._build_log_tab(), "Журнал и паспорт партии")
        splitter.addWidget(tabs)
        splitter.setSizes([650, 850])

        self.statusBar().showMessage("Готово")

    def _build_trends_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.figure = Figure(figsize=(7, 6), dpi=90)
        self.canvas = FigureCanvas(self.figure)
        self.ax_temp = self.figure.add_subplot(311)
        self.ax_ph = self.figure.add_subplot(312)
        self.ax_hum = self.figure.add_subplot(313)
        self.figure.tight_layout(pad=2.0)
        layout.addWidget(self.canvas)
        return page

    def _build_recipe_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        top = QHBoxLayout()
        self.recipe_combo = QComboBox()
        self.recipe_combo.addItems(list(DEFAULT_RECIPES.keys()))
        self.recipe_combo.currentTextChanged.connect(self._load_preset_recipe)
        top.addWidget(QLabel("Стандартный рецепт:"))
        top.addWidget(self.recipe_combo, 1)
        btn_import = QPushButton("Импорт JSON")
        btn_export = QPushButton("Экспорт JSON")
        btn_apply = QPushButton("Применить изменения таблицы")
        btn_import.clicked.connect(self._import_recipe)
        btn_export.clicked.connect(self._export_recipe)
        btn_apply.clicked.connect(self._apply_table_changes)
        top.addWidget(btn_import)
        top.addWidget(btn_export)
        layout.addLayout(top)

        self.recipe_table = QTableWidget(0, 10)
        self.recipe_table.setHorizontalHeaderLabels([
            "Этап", "Время, мин", "T min", "T max", "pH min", "pH max",
            "Режим мешалки", "об/мин", "Камера (Да/Нет)", "Операция"
        ])
        self.recipe_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.recipe_table)
        layout.addWidget(btn_apply)
        self._refresh_recipe_table()
        return page

    def _build_log_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        layout.addWidget(self.log_view)
        buttons = QHBoxLayout()
        btn_excel = QPushButton("Экспорт паспорта XLSX")
        btn_word = QPushButton("Экспорт паспорта DOCX")
        btn_excel.clicked.connect(self._export_excel)
        btn_word.clicked.connect(self._export_word)
        buttons.addWidget(btn_excel)
        buttons.addWidget(btn_word)
        layout.addLayout(buttons)
        return page

    def _simulation_tick(self) -> None:
        # speed_spin задаёт симуляционные минуты на одну реальную секунду.
        dt_min = self.speed_spin.value() * (self.TIMER_INTERVAL_MS / 1000.0)
        try:
            self.simulation.tick(dt_min)
        except Exception as exc:  # noqa: BLE001 - вывод ошибки пользователю
            self.timer.stop()
            QMessageBox.critical(self, "Ошибка симуляции", str(exc))
        self._append_new_events()
        self._refresh_ui()
        self._chart_counter += 1
        if self._chart_counter % 5 == 0:
            self._redraw_charts()

        if self.simulation.status != ProcessStatus.RUNNING:
            self.timer.stop()
            self._refresh_ui()
            if self.simulation.status == ProcessStatus.COMPLETED:
                QMessageBox.information(self, "Готово", "Все этапы технологической карты завершены.")

    def _start(self) -> None:
        if self.simulation.start():
            self.timer.start()
        elif self.simulation.status == ProcessStatus.EMERGENCY:
            QMessageBox.warning(self, "Аварийный останов", "Сбросьте симуляцию перед повторным запуском.")
        self._append_new_events()
        self._refresh_ui()

    def _pause(self) -> None:
        self.simulation.pause()
        self.timer.stop()
        self._append_new_events()
        self._refresh_ui()

    def _reset(self) -> None:
        self.timer.stop()
        self.simulation.reset()
        self._rendered_event_count = 0
        self.log_view.clear()
        self._append_new_events()
        self._refresh_recipe_table()
        self._redraw_charts()
        self._refresh_ui()

    def _next(self) -> None:
        self.simulation._finish_current_stage()
        self._append_new_events()
        self._refresh_ui()

    def _emergency_stop(self) -> None:
        self.timer.stop()
        self.simulation.emergency_stop()
        self._append_new_events()
        self._refresh_ui()
        QMessageBox.critical(self, "Аварийный останов", "Симуляция остановлена, исполнительные механизмы отключены.")

    def _toggle_heater_fault(self) -> None:
        broken = self.simulation.toggle_heater_fault()
        self.btn_heater_fault.setText("Восстановить ТЭН" if broken else "Сбой ТЭНа")
        self._append_new_events()
        self._refresh_ui()

    def _acid_disturbance(self) -> None:
        self.simulation.add_acidity_disturbance(-0.4)
        self._append_new_events()
        self._refresh_ui()
        self._redraw_charts()

    def _toggle_door(self) -> None:
        opened = self.simulation.toggle_chamber_door()
        self.btn_door.setText("Закрыть камеру" if opened else "Открыть / закрыть камеру")
        self._append_new_events()
        self._refresh_ui()

    def _load_preset_recipe(self, name: str) -> None:
        if not name or not hasattr(self, "simulation"):
            return
        if self.simulation.status == ProcessStatus.RUNNING:
            QMessageBox.warning(self, "Рецептура", "Поставьте процесс на паузу перед сменой рецепта.")
            return
        try:
            self.simulation.set_recipe(name, clone_recipe(name))
            self._rendered_event_count = 0
            self.log_view.clear()
            self._append_new_events()
            self._refresh_recipe_table()
            self._redraw_charts()
            self._refresh_ui()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка рецептуры", str(exc))

    def _refresh_recipe_table(self) -> None:
        stages = self.simulation.stages
        self.recipe_table.setRowCount(len(stages))
        for row, stage in enumerate(stages):
            values = [stage.name, str(stage.duration_min), str(stage.target_temp_min),
                      str(stage.target_temp_max), str(stage.target_ph_min),
                      str(stage.target_ph_max), stage.agitator_mode,
                      str(stage.agitator_rpm), "Да" if stage.chamber_active else "Нет",
                      stage.action_note]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 6:
                    item.setToolTip("Выключено / Перемешивание / Резка (ножи-лиры)")
                self.recipe_table.setItem(row, col, item)
        self.recipe_table.resizeColumnsToContents()

    def _apply_table_changes(self) -> None:
        try:
            updated: list[StageConfig] = []
            for row, original in enumerate(self.simulation.stages):
                text = lambda col: self.recipe_table.item(row, col).text().strip()  # noqa: E731
                chamber_text = text(8).lower()
                if chamber_text not in ("да", "нет", "true", "false", "1", "0"):
                    raise ValueError(f"Строка {row + 1}: в поле «Камера» укажите Да или Нет.")
                stage = StageConfig(
                    name=text(0), duration_min=float(text(1)),
                    target_temp_min=float(text(2)), target_temp_max=float(text(3)),
                    target_ph_min=float(text(4)), target_ph_max=float(text(5)),
                    agitator_mode=text(6), agitator_rpm=int(text(7)),
                    chamber_active=chamber_text in ("да", "true", "1"),
                    chamber_temp_min=original.chamber_temp_min,
                    chamber_temp_max=original.chamber_temp_max,
                    chamber_hum_min=original.chamber_hum_min,
                    chamber_hum_max=original.chamber_hum_max,
                    action_note=text(9),
                )
                stage.validate()
                if stage.agitator_mode not in ("Выключено", "Перемешивание", "Резка (ножи-лиры)"):
                    raise ValueError(f"Строка {row + 1}: неизвестный режим мешалки.")
                updated.append(stage)
            self.simulation.set_recipe(self.simulation.recipe_name, updated)
            self._rendered_event_count = 0
            self.log_view.clear()
            self._append_new_events()
            self._refresh_recipe_table()
            self._refresh_ui()
            QMessageBox.information(self, "Рецептура", "Изменения применены.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка рецептуры", str(exc))

    def _import_recipe(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Импорт рецептуры", "", "JSON (*.json)")
        if not path:
            return
        try:
            stages = import_recipe_json(path)
            name = f"Импорт: {Path(path).stem}"
            self.simulation.set_recipe(name, stages)
            self._rendered_event_count = 0
            self.log_view.clear()
            self._append_new_events()
            self._refresh_recipe_table()
            self._refresh_ui()
            QMessageBox.information(self, "Импорт", "Технологическая карта загружена.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка импорта", str(exc))

    def _export_recipe(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт рецептуры", "recipe.json", "JSON (*.json)")
        if not path:
            return
        try:
            export_recipe_json(path, self.simulation.stages)
            QMessageBox.information(self, "Экспорт", "Технологическая карта сохранена.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

    def _export_excel(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт паспорта", "Паспорт_партии.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            export_excel(path, self.simulation)
            QMessageBox.information(self, "Экспорт", "Паспорт XLSX сформирован.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

    def _export_word(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт паспорта", "Паспорт_партии.docx", "Word (*.docx)")
        if not path:
            return
        try:
            export_word(path, self.simulation)
            QMessageBox.information(self, "Экспорт", "Паспорт DOCX сформирован.")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Ошибка экспорта", str(exc))

    def _append_new_events(self) -> None:
        events = self.simulation.events
        if self._rendered_event_count > len(events):
            self.log_view.clear()
            self._rendered_event_count = 0
        for event in events[self._rendered_event_count:]:
            self.log_view.append(
                f"[{event.simulation_min:8.2f} мин] [{event.severity}] "
                f"[{event.source}] {event.message}"
            )
        self._rendered_event_count = len(events)

    def _refresh_ui(self) -> None:
        stage = self.simulation.current_stage
        if stage is None:
            self.stage_label.setText("Технологическая карта завершена.")
        else:
            self.stage_label.setText(
                f"Рецепт: {self.simulation.recipe_name}\n"
                f"Этап {self.simulation.current_stage_idx + 1}/{len(self.simulation.stages)}: {stage.name}\n"
                f"Прошло на этапе: {self.simulation.stage_time_min:.2f} / {stage.duration_min:.2f} мин"
            )
        self.progress.setValue(self.simulation.progress_percent)
        self.vat_widget.update()
        self.chamber_widget.update()

        state = self.simulation.status
        self.btn_start.setEnabled(state in (ProcessStatus.READY, ProcessStatus.PAUSED))
        self.btn_pause.setEnabled(state == ProcessStatus.RUNNING)
        self.btn_reset.setEnabled(state != ProcessStatus.RUNNING)
        self.btn_emergency.setEnabled(state == ProcessStatus.RUNNING or state == ProcessStatus.PAUSED)

        current_stage = self.simulation.current_stage
        stage_text = current_stage.name if current_stage else "Завершено"
        self.statusBar().showMessage(
            f"Сорт: {self.simulation.recipe_name} | "
            f"Состояние: {state.value} | "
            f"Этап: {self.simulation.current_stage_idx + (1 if current_stage else 0)}/{len(self.simulation.stages)} "
            f"({stage_text}) | Время: {self.simulation.total_time_min:.2f} мин | "
            f"Энергия: {self.simulation.total_energy_kwh:.3f} кВт·ч | "
            f"Безопасность: {self.simulation.safety_status}"
        )

    def _redraw_charts(self) -> None:
        samples = list(self.simulation.samples)
        if not samples:
            return
        times = [sample.simulation_min for sample in samples]
        vat_temp = [sample.vat_temp for sample in samples]
        vat_ph = [sample.vat_ph for sample in samples]
        chamber_hum = [sample.chamber_humidity for sample in samples]

        self.ax_temp.clear()
        self.ax_ph.clear()
        self.ax_hum.clear()
        self.ax_temp.plot(times, vat_temp, label="Температура массы, °C", color="#e74c3c")
        self.ax_temp.set_ylabel("°C")
        self.ax_temp.grid(True, linestyle=":", alpha=0.5)
        self.ax_temp.legend(loc="upper left")
        self.ax_ph.plot(times, vat_ph, label="Кислотность pH", color="#8e44ad")
        self.ax_ph.set_ylabel("pH")
        self.ax_ph.grid(True, linestyle=":", alpha=0.5)
        self.ax_ph.legend(loc="upper left")
        self.ax_hum.plot(times, chamber_hum, label="Влажность камеры, %", color="#2980b9")
        self.ax_hum.set_xlabel("Время симуляции, мин")
        self.ax_hum.set_ylabel("%")
        self.ax_hum.grid(True, linestyle=":", alpha=0.5)
        self.ax_hum.legend(loc="upper left")
        self.figure.tight_layout(pad=1.5)
        self.canvas.draw_idle()
