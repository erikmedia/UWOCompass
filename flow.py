"""Layouts that adapt to a narrow window."""
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QSplitter


class Splitter(QSplitter):
    """Side by side when there is room, stacked when there is not."""

    NARROW = 650

    def resizeEvent(self, event):
        wanted = Qt.Vertical if event.size().width() < self.NARROW else Qt.Horizontal
        if wanted != self.orientation():
            self.setOrientation(wanted)
        super().resizeEvent(event)


class FlowLayout(QLayout):
    """Items keep their preferred width; Expanding ones also share what is left of their row."""

    def __init__(self, spacing=8):
        super().__init__()
        self.items = []
        self.setSpacing(spacing)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, True)

    def sizeHint(self):  # everything on one row
        hints = [i.sizeHint() for i in self.items if not i.isEmpty()]
        margins = self.contentsMargins()
        return QSize(sum(h.width() for h in hints) + self.spacing() * max(0, len(hints) - 1)
                     + margins.left() + margins.right(),
                     max((h.height() for h in hints), default=0) + margins.top() + margins.bottom())

    def minimumSize(self):  # only as wide as the widest item
        size = QSize()
        for item in self.items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _arrange(self, rect, move):
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        rows, row, used = [], [], 0
        for item in self.items:
            if item.isEmpty():  # hidden
                continue
            width = min(item.sizeHint().width(), area.width())
            if row and used + self.spacing() + width > area.width():
                rows.append((row, used))
                row, used = [], 0
            used += (self.spacing() if row else 0) + width
            row.append((item, width))
        if row:
            rows.append((row, used))
        y, gap = area.top(), min(self.spacing(), 8)  # between rows
        for row, used in rows:
            greedy = sum(1 for item, _ in row if item.expandingDirections() & Qt.Horizontal)
            spare = max(0, area.width() - used) // greedy if greedy else 0
            row = [(item, width + spare if item.expandingDirections() & Qt.Horizontal else width)
                   for item, width in row]
            height = max(item.heightForWidth(width) if item.hasHeightForWidth() else item.sizeHint().height()
                         for item, width in row)  # wrapped text grows taller
            x = area.left()
            for item, width in row:
                if move:
                    item.setGeometry(QRect(QPoint(x, y), QSize(width, height)))
                x += width + self.spacing()
            y += height + gap
        return y - (gap if rows else 0) - rect.top() + margins.bottom()
