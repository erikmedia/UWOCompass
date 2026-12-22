"""Two small charts, drawn here so no charting library is needed."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

DONE, REST = QColor("#2f8fd8"), QColor(150, 160, 175, 90)


class DonutChart(QWidget):
    """Share done, as a ring with the percentage in the middle."""

    def __init__(self):
        super().__init__()
        self.done = self.total = 0
        self.setMinimumSize(150, 150)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self):
        return self.minimumSize()

    def set_values(self, done, total):
        self.done, self.total = done, total
        self.setAccessibleName("Overall progress")
        self.setAccessibleDescription("{} of {} done".format(done, total))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        thick = 18
        side = min(self.width(), self.height()) - thick - 2
        ring = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        share = self.done / self.total if self.total else 0
        painter.setPen(QPen(REST, thick, Qt.SolidLine, Qt.FlatCap))
        painter.drawArc(ring, 0, 360 * 16)
        if share:
            painter.setPen(QPen(DONE, thick, Qt.SolidLine, Qt.FlatCap))
            painter.drawArc(ring, 90 * 16, -round(min(share, 0.9999) * 360 * 16))
        painter.setPen(self.palette().windowText().color())
        big = QFont(self.font())
        big.setPointSizeF(big.pointSizeF() * 1.8)
        big.setBold(True)
        painter.setFont(big)
        painter.drawText(ring.adjusted(0, -10, 0, -10), Qt.AlignCenter, "{:.0f}%".format(share * 100))
        painter.setFont(self.font())
        painter.drawText(ring.adjusted(0, 26, 0, 26), Qt.AlignCenter, "{:,} of {:,}".format(self.done, self.total))


class BarChart(QWidget):
    """One bar per row, filled to the share done."""

    ROW = 24

    def __init__(self):
        super().__init__()
        self.rows = []  # (label, done, total)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(220)

    def set_rows(self, rows):
        self.rows = rows
        self.setAccessibleName("Progress by kind")
        self.setAccessibleDescription("; ".join("{}: {} of {}".format(*row) for row in rows))
        self.setFixedHeight(max(1, len(rows)) * self.ROW)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        metrics = painter.fontMetrics()
        label_w = max((metrics.horizontalAdvance(r[0]) for r in self.rows), default=0) + 10
        percent_w = metrics.horizontalAdvance("100%") + 8
        for number, (label, done, total) in enumerate(self.rows):
            top = number * self.ROW
            share = done / total if total else 0
            painter.setPen(self.palette().windowText().color())
            painter.drawText(QRectF(0, top, label_w - 6, self.ROW), Qt.AlignVCenter | Qt.AlignRight, label)
            track = QRectF(label_w, top + 5, max(10, self.width() - label_w - percent_w), self.ROW - 10)
            painter.setPen(Qt.NoPen)
            painter.setBrush(REST)
            painter.drawRoundedRect(track, 4, 4)
            if share:
                painter.setBrush(DONE)
                painter.drawRoundedRect(QRectF(track.left(), track.top(), max(6.0, track.width() * share),
                                               track.height()), 4, 4)
            painter.setPen(self.palette().windowText().color())
            painter.drawText(QRectF(track.right() + 4, top, percent_w, self.ROW), Qt.AlignVCenter,
                             "{:.0f}%".format(share * 100))
