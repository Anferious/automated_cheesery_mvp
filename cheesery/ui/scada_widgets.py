"""Рисуемые SCADA-мнемосхемы ванны и камеры."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from cheesery.domain.models import AgitatorMode, AgingChamber, CheeseVat


class ScadaVatWidget(QWidget):
    def __init__(self, vat: CheeseVat, parent=None):
        super().__init__(parent)
        self.vat = vat
        self.setMinimumSize(270, 250)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        jacket = QColor("#b0b7bf")
        if self.vat.heater.is_active:
            jacket = QColor("#e74c3c")
        elif self.vat.cooler.is_active:
            jacket = QColor("#3498db")

        painter.setPen(QPen(jacket, 12))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(22, 38, w - 44, h - 58, 24, 24)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#f8efc7"))
        painter.drawRoundedRect(30, 46, w - 60, h - 74, 18, 18)

        cx = w // 2
        painter.setPen(QPen(QColor("#505a64"), 4))
        painter.drawLine(cx, 22, cx, h - 72)
        if self.vat.agitator_mode != AgitatorMode.OFF:
            painter.save()
            painter.translate(cx, h - 82)
            painter.rotate(self.vat.rotation_angle)
            if self.vat.agitator_mode == AgitatorMode.CUTTING:
                painter.setPen(QPen(QColor("#c0392b"), 3))
                for offset in (-22, -11, 0, 11, 22):
                    painter.drawLine(offset, -20, offset, 20)
                painter.drawLine(-28, 0, 28, 0)
            else:
                painter.setPen(QPen(QColor("#34495e"), 6))
                painter.drawLine(-42, 0, 42, 0)
            painter.restore()

        painter.setPen(QColor("#263238"))
        painter.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        painter.drawText(38, 66, f"T массы: {self.vat.sensor_temp.value:.1f} °C")
        painter.drawText(38, 86, f"pH: {self.vat.sensor_ph.value:.2f}")
        painter.drawText(38, 106, f"Мешалка: {self.vat.agitator_mode.value}")
        painter.drawText(38, 126, f"Скорость: {self.vat.agitator_rpm} об/мин")
        painter.drawText(28, h - 9, "Рубашка: " + ("НАГРЕВ" if self.vat.heater.is_active
                          else "ОХЛАЖДЕНИЕ" if self.vat.cooler.is_active else "ВЫКЛ"))


class ScadaChamberWidget(QWidget):
    def __init__(self, chamber: AgingChamber, parent=None):
        super().__init__(parent)
        self.chamber = chamber
        self.setMinimumSize(270, 250)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        frame = QColor("#e67e22") if self.chamber.door_open else QColor("#697782")
        painter.setPen(QPen(frame, 7))
        painter.setBrush(QColor("#edf2f4"))
        painter.drawRoundedRect(22, 28, w - 44, h - 48, 8, 8)

        painter.setPen(QPen(QColor("#84939b"), 3))
        painter.drawLine(38, h - 74, w - 38, h - 74)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e7c84a"))
        painter.drawRoundedRect(53, h - 105, 58, 25, 7, 7)
        painter.drawRoundedRect(w - 111, h - 105, 58, 25, 7, 7)

        painter.setPen(QColor("#263238"))
        painter.setFont(QFont("Arial", 9, QFont.Weight.Bold))
        painter.drawText(38, 55, "КАМЕРА СОЗРЕВАНИЯ")
        painter.drawText(38, 80, f"Температура: {self.chamber.sensor_temp.value:.1f} °C")
        painter.drawText(38, 101, f"Влажность: {self.chamber.sensor_hum.value:.1f} %")

        painter.setFont(QFont("Arial", 8))
        self._draw_status(painter, 38, 128, "Увлажнитель", self.chamber.humidifier.is_active, "#2980b9")
        self._draw_status(painter, 38, 146, "Осушитель", self.chamber.dehumidifier.is_active, "#d35400")
        self._draw_status(painter, 38, 164, "Охлаждение", self.chamber.climate_cooler.is_active, "#3498db")
        self._draw_status(painter, 38, 182, "Нагрев", self.chamber.climate_heater.is_active, "#e74c3c")
        painter.setPen(QColor("#c0392b") if self.chamber.door_open else QColor("#2c3e50"))
        painter.drawText(38, h - 12, "ДВЕРЬ ОТКРЫТА" if self.chamber.door_open else "Дверь закрыта")

    @staticmethod
    def _draw_status(painter: QPainter, x: int, y: int, label: str,
                     active: bool, active_color: str) -> None:
        painter.setPen(QColor(active_color if active else "#95a5a6"))
        painter.drawText(x, y, f"● {label}: {'ВКЛ' if active else 'ВЫКЛ'}")
