"""Personal tab: how much you have done, from your ticks on the Quests and Landing Points tabs."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGroupBox, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QVBoxLayout,
                               QWidget)

from charts import BarChart, DonutChart

# (name shown, quest type in the data)
KINDS = (("Adventure", "Adventure Quest"), ("Merchant", "Trade Quest"), ("Maritime", "Maritime Quest"),
         ("Dungeons", "Ruins Dungeon"), ("Treasure Hunt", "Treasure Hunt"), ("Royal Order", "Royal Order Quest"))


class PersonalTab(QScrollArea):
    def __init__(self, quests, land):
        super().__init__()
        self.quests, self.land = quests, land
        self.kind_of = {}  # quest id -> name shown
        wanted = {offer: name for name, offer in KINDS}
        if hasattr(quests, "done"):  # set only once quests.db opened; conn is None when it is missing
            self.kind_of = {i: wanted[o] for i, o in quests.conn.execute("SELECT id, offer FROM quests")
                            if o in wanted}
        self.totals = {name: 0 for name, _ in KINDS}
        for name in self.kind_of.values():
            self.totals[name] += 1

        page = QWidget()
        column = QVBoxLayout(page)
        intro = QLabel("Counts the quests you ticked as Done on the Quests tab and the landing points you "
                       "ticked as Visited. The app cannot tell by itself what you have finished.")
        intro.setWordWrap(True)
        column.addWidget(intro)

        charts = QGroupBox("Overview")
        row = QHBoxLayout(charts)
        self.donut, self.bars = DonutChart(), BarChart()
        row.addWidget(self.donut)
        row.addWidget(self.bars, 1)
        column.addWidget(charts)

        details = QGroupBox("Details")
        self.grid = QVBoxLayout(details)
        self.overall = QLabel()
        self.grid.addWidget(self.overall)
        self.progress = {}
        for name in [n for n, _ in KINDS] + ["Landing points"]:
            self.grid.addWidget(QLabel(name))
            bar = QProgressBar()
            bar.setAccessibleName(name)
            bar.setFormat("%v of %m")
            self.progress[name] = bar
            self.grid.addWidget(bar)
        column.addWidget(details)
        column.addStretch()
        self.setWidget(page)
        self.setWidgetResizable(True)

        for signal in (getattr(quests, "doneChanged", None), getattr(land, "visitedChanged", None)):
            if signal:
                signal.connect(self.refresh)
        self.refresh()

    def counts(self):
        """[(name, done, total)] for the six quest kinds, then the landing points."""
        done = {name: 0 for name, _ in KINDS}
        for quest_id in self.quests.done if hasattr(self.quests, "done") else ():
            if quest_id in self.kind_of:
                done[self.kind_of[quest_id]] += 1
        rows = [(name, done[name], self.totals[name]) for name, _ in KINDS]
        points = {p["name"] for p in self.land.points}
        return rows + [("Landing points", len(points & self.land.visited), len(points))]

    def refresh(self):
        rows = self.counts()
        quest_rows = rows[:-1]
        done, total = sum(r[1] for r in quest_rows), sum(r[2] for r in quest_rows)
        self.donut.set_values(done, total)
        self.bars.set_rows(rows)
        self.overall.setText("Completed overall: {:,} of {:,} quests".format(done, total))
        for name, finished, possible in rows:
            self.progress[name].setRange(0, max(1, possible))
            self.progress[name].setValue(finished)
