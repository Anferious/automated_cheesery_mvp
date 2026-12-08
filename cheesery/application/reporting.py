"""Формирование технологического паспорта в XLSX и DOCX."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from docx import Document
from docx.shared import Pt, RGBColor

if TYPE_CHECKING:
    from cheesery.application.simulation import SimulationService


def export_excel(path: str | Path, simulation: "SimulationService") -> None:
    wb = Workbook()
    summary = wb.active
    summary.title = "Паспорт партии"
    summary.append([f"ТЕХНОЛОГИЧЕСКИЙ ПАСПОРТ: {simulation.recipe_name}"])
    summary.merge_cells("A1:F1")
    summary["A1"].font = Font(size=14, bold=True, color="FFFFFF")
    summary["A1"].fill = PatternFill("solid", fgColor="2C3E50")
    summary["A1"].alignment = Alignment(horizontal="center")
    summary.append(["Дата формирования", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    summary.append(["Состояние", simulation.status.value])
    summary.append(["Общее время симуляции, мин", round(simulation.total_time_min, 2)])
    summary.append(["Расчётная энергия, кВт·ч", round(simulation.total_energy_kwh, 3)])
    summary.append(["Выполнено этапов", min(simulation.current_stage_idx, len(simulation.stages))])
    summary.append([])

    stage_ws = wb.create_sheet("Рецептура")
    headers = ["№", "Этап", "Длительность, мин", "T массы min", "T массы max",
               "pH min", "pH max", "Режим мешалки", "об/мин", "Камера", "Операция"]
    stage_ws.append(headers)
    for i, stage in enumerate(simulation.stages, 1):
        stage_ws.append([i, stage.name, stage.duration_min, stage.target_temp_min,
                         stage.target_temp_max, stage.target_ph_min, stage.target_ph_max,
                         stage.agitator_mode, stage.agitator_rpm,
                         "Да" if stage.chamber_active else "Нет", stage.action_note])

    log_ws = wb.create_sheet("Журнал событий")
    log_ws.append(["Время симуляции, мин", "Источник", "Уровень", "Сообщение"])
    for event in simulation.events:
        log_ws.append([round(event.simulation_min, 3), event.source, event.severity, event.message])

    samples_ws = wb.create_sheet("Измерения")
    samples_ws.append(["Время, мин", "T массы, °C", "pH", "T камеры, °C", "Влажность, %"])
    for sample in simulation.samples:
        samples_ws.append([sample.simulation_min, sample.vat_temp, sample.vat_ph,
                           sample.chamber_temp, sample.chamber_humidity])

    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="34495E")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        for column_index, column in enumerate(ws.columns, start=1):
            letter = get_column_letter(column_index)
            max_len = max((len(str(cell.value or "")) for cell in column), default=10)
            ws.column_dimensions[letter].width = min(max(max_len + 2, 12), 42)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    wb.save(path)


def export_word(path: str | Path, simulation: "SimulationService") -> None:
    doc = Document()
    title = doc.add_heading(f"Паспорт партии: {simulation.recipe_name}", 0)
    title.runs[0].font.color.rgb = RGBColor(44, 62, 80)
    doc.add_paragraph("Отчёт сформирован программным симулятором автоматизированной сыроварни.")
    doc.add_paragraph(f"Дата формирования: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    doc.add_paragraph(f"Состояние процесса: {simulation.status.value}")
    doc.add_paragraph(f"Общее время симуляции: {simulation.total_time_min:.2f} мин")
    doc.add_paragraph(f"Расчётное энергопотребление: {simulation.total_energy_kwh:.3f} кВт·ч")

    doc.add_heading("1. Технологическая карта", level=1)
    table = doc.add_table(rows=1, cols=7)
    table.style = "Light Shading Accent 1"
    headers = ["№", "Этап", "Время, мин", "T, °C", "pH", "Мешалка", "Примечание"]
    for cell, label in zip(table.rows[0].cells, headers):
        cell.text = label
    for i, stage in enumerate(simulation.stages, 1):
        cells = table.add_row().cells
        values = [str(i), stage.name, str(stage.duration_min),
                  f"{stage.target_temp_min}–{stage.target_temp_max}",
                  f"{stage.target_ph_min}–{stage.target_ph_max}",
                  f"{stage.agitator_mode}, {stage.agitator_rpm} об/мин",
                  stage.action_note]
        for cell, value in zip(cells, values):
            cell.text = value

    doc.add_heading("2. Журнал технологических событий", level=1)
    if simulation.events:
        log_table = doc.add_table(rows=1, cols=4)
        log_table.style = "Light Shading Accent 1"
        for cell, label in zip(log_table.rows[0].cells,
                               ["Время, мин", "Источник", "Уровень", "Сообщение"]):
            cell.text = label
        for event in simulation.events:
            cells = log_table.add_row().cells
            for cell, value in zip(cells, [f"{event.simulation_min:.2f}", event.source,
                                          event.severity, event.message]):
                cell.text = value
    else:
        doc.add_paragraph("Событий нет.")

    doc.add_heading("3. Последние измерения", level=1)
    sample_table = doc.add_table(rows=1, cols=5)
    sample_table.style = "Light Shading Accent 1"
    for cell, label in zip(sample_table.rows[0].cells,
                           ["Время, мин", "T массы, °C", "pH", "T камеры, °C", "Влажность, %"]):
        cell.text = label
    for sample in list(simulation.samples)[-50:]:
        cells = sample_table.add_row().cells
        values = [f"{sample.simulation_min:.2f}", f"{sample.vat_temp:.2f}",
                  f"{sample.vat_ph:.2f}", f"{sample.chamber_temp:.2f}",
                  f"{sample.chamber_humidity:.2f}"]
        for cell, value in zip(cells, values):
            cell.text = value

    for paragraph in doc.paragraphs:
        for run in paragraph.runs:
            run.font.name = "Arial"
            run.font.size = Pt(10)
    doc.save(path)
