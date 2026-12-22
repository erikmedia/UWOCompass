"""UWOCompass: live map, quest browser, landing points and aide list."""
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMainWindow, QTabWidget

from aides_tab import AidesTab
from builder_tab import BuilderTab
from land_tab import LandTab
from map_tab import MapTab
from personal_tab import PersonalTab
from paths import APP_DIR, find, restore_library_path
from quest_tab import QuestTab
from settings_tab import SettingsTab
from recipes_tab import RecipesTab
from ships_tab import ShipsTab
from updater import Updater, clean_up, latest, target

VERSION = "1.4.0"
REPO = "erikmedia/UWOCompass"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("UWOCompass")
        self.setWindowIcon(QIcon(str(find(APP_DIR, "icon.ico"))))
        self.map = MapTab()
        land = LandTab(find(APP_DIR, "data/land.json"), APP_DIR / "data" / "land_maps",
                       str(APP_DIR / "landing_done.json"))
        self.quests = QuestTab(str(find(APP_DIR, "data/quests.db")), str(APP_DIR / "quests_done.json"), land.points)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.map, "Map")
        self.tabs.addTab(self.quests, "Quests")
        self.tabs.addTab(land, "Landing Points")
        towns = self.quests.places.towns if hasattr(self.quests, "places") else {}
        aides = AidesTab(find(APP_DIR, "data/aides.json"), APP_DIR / "aide_tiers.json", towns)
        self.tabs.addTab(aides, "Aides")
        self.aides = aides
        aides.pinRequested.connect(self.show_pin)
        self.quests.pinRequested.connect(self.show_pin)
        land.pinRequested.connect(self.show_pin)
        self.quests.routeRequested.connect(self.show_route)
        self.map.landRequested.connect(lambda name: (self.tabs.setCurrentWidget(land), land.select_point(name)))
        self.builder = BuilderTab(find(APP_DIR, "data/shipbuild.json"))
        self.tabs.addTab(self.builder, "Ship Builder")
        self.ships = ShipsTab(find(APP_DIR, "data/ships.json"), APP_DIR / "ships.json")
        self.tabs.addTab(self.ships, "Ship List")
        self.recipes = RecipesTab(find(APP_DIR, "data/recipes.json"))
        self.tabs.addTab(self.recipes, "Recipe Books")
        self.tabs.addTab(PersonalTab(self.quests, land), "Personal")
        self.updater = Updater(self, VERSION, REPO)
        self.tabs.addTab(SettingsTab(self.map, VERSION, REPO, self.updater), "Settings")
        self.setCentralWidget(self.tabs)
        self.resize(1100, 700)

    def show_pin(self, label, x, y):
        self.tabs.setCurrentWidget(self.map)
        self.map.set_pin(label, x, y)

    def show_route(self, title, stops, index):
        self.tabs.setCurrentWidget(self.map)
        self.map.start_route(title, stops, index)

    def closeEvent(self, event):
        self.map.shutdown()
        super().closeEvent(event)


if __name__ == "__main__":
    restore_library_path()
    app = QApplication(sys.argv)
    if "--selftest-online" in sys.argv:  # build check: the packed app can reach the releases securely
        try:
            latest(REPO)
        except Exception as e:  # an uncaught error in the windowed exe waits on a dialog
            print(e, file=sys.stderr)
            sys.exit(1)
        sys.exit(0)
    window = MainWindow()
    if "--selftest" in sys.argv:  # build check: packed images load; on Windows, pywin32 is packed
        loaded = (window.tabs.widget(2).points and hasattr(window.quests, "places")
                  and hasattr(window.aides, "table") and hasattr(window.builder, "table")
                  and window.ships.data and hasattr(window.recipes, "table"))  # the packed data opened
        ok = window.map.load_error is None and bool(loaded) and (
            sys.platform != "win32" or window.map.game.backend.problem() is None)
        window.close()
        sys.exit(0 if ok else 1)
    window.show()
    if target():  # a packaged app, not source
        clean_up(target())
    if window.map.wants_update_check():
        window.updater.check(asked=False)
    sys.exit(app.exec())
