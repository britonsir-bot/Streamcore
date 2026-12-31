from __future__ import annotations

import json
import subprocess
import socket
import urllib.error
import urllib.parse
import urllib.request

from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton,
    QLabel, QScrollArea, QGridLayout, QFrame, QListWidget, QStackedWidget,
    QMessageBox, QComboBox, QTabWidget, QFormLayout, QSpinBox, QTextEdit, QTimer
)


class ApiWorker(QThread):
    finished_data = Signal(object, str)

    def __init__(self, base: str, path: str, method: str = "GET", payload=None):
        super().__init__()
        self.base, self.path, self.method, self.payload = base, path, method, payload

    def run(self):
        try:
            data = json.dumps(self.payload).encode() if self.payload is not None else None
            request = urllib.request.Request(
                self.base + self.path, data=data, method=self.method,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(request, timeout=45) as response:
                result = json.loads(response.read().decode("utf-8"))
            self.finished_data.emit(result.get("data", result), "")
        except Exception as exc:
            self.finished_data.emit({}, str(exc))


class Poster(QLabel):
    def __init__(self, url, manager):
        super().__init__("Artwork unavailable")
        self.setFixedSize(224, 126)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background:#252d37;color:#8996a5;border-radius:7px;")
        if url:
            reply = manager.get(QNetworkRequest(QUrl(url)))
            reply.finished.connect(lambda: self._loaded(reply))

    def _loaded(self, reply):
        pixmap = QPixmap()
        pixmap.loadFromData(reply.readAll())
        if not pixmap.isNull():
            self.setPixmap(pixmap.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        reply.deleteLater()


class MainWindow(QMainWindow):
    STREAM_PAGES = ["Home", "Discover", "Movies", "Series", "Web", "Video", "My Library", "History"]
    MANAGEMENT = ["Crawler Manager", "Downloads and Tasks", "VLC Playback", "Server Dashboard", "Settings"]

    def __init__(self, cfg, root, vlc, host, port):
        super().__init__()
        self.cfg, self.root, self.vlc = cfg, root, vlc
        self.base = f"http://127.0.0.1:{port}"
        self.net = QNetworkAccessManager(self)
        self.workers = []
        self.vlc_timer = QTimer(self)
        self.vlc_timer.setInterval(10000)
        self.vlc_timer.timeout.connect(self._poll_vlc)
        self.setWindowTitle("StreamCore")
        self.resize(1480, 920)
        self.setMinimumSize(1080, 700)

        central = QWidget()
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 20, 14, 16)
        brand = QLabel("STREAMCORE")
        brand.setStyleSheet("font-size:21px;font-weight:750;letter-spacing:1px;")
        side.addWidget(brand)
        side.addWidget(self._section_label("DISCOVER AND WATCH"))
        self.nav = QListWidget()
        self.nav.setObjectName("navigation")
        self.nav.addItems(self.STREAM_PAGES)
        side.addWidget(self.nav, 1)
        side.addWidget(self._section_label("MANAGEMENT"))
        self.manage_nav = QListWidget()
        self.manage_nav.setObjectName("navigation")
        self.manage_nav.addItems(self.MANAGEMENT)
        self.manage_nav.setMaximumHeight(220)
        side.addWidget(self.manage_nav)
        outer.addWidget(sidebar)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.pages = {}
        for name in self.STREAM_PAGES + self.MANAGEMENT:
            page = self._build_page(name)
            self.pages[name] = page
            self.stack.addWidget(page)
        self.nav.currentTextChanged.connect(self.show_page)
        self.manage_nav.currentTextChanged.connect(self.show_page)
        self.nav.setCurrentRow(0)

        self.setStyleSheet("""
        *{font-family:'Segoe UI';}
        QMainWindow,QWidget{background:#101214;color:#f2f1ed;}
        QWidget#sidebar{background:#17191b;border-right:1px solid #292c2e;min-width:238px;max-width:238px;}
        QListWidget#navigation{background:transparent;border:0;color:#a9adae;outline:0;font-size:13px;padding-top:5px;}
        QListWidget#navigation::item{padding:12px 14px;margin:3px 0;border-radius:8px;}
        QListWidget#navigation::item:hover{background:#242729;color:#f4f2ed;}
        QListWidget#navigation::item:selected{background:#343126;color:#e7c879;border-left:3px solid #d6b65f;padding-left:11px;}
        QLineEdit,QComboBox,QSpinBox,QTextEdit{background:#1b1e20;border:1px solid #34383a;border-radius:8px;padding:11px;color:#f2f1ed;selection-background-color:#9a7d3f;}
        QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QTextEdit:focus{border:1px solid #b99a51;}
        QPushButton{background:#292d2e;border:1px solid #383d3e;border-radius:8px;padding:10px 16px;color:#f2f1ed;font-weight:600;}
        QPushButton:hover{background:#383b38;border-color:#77704f;}
        QPushButton:pressed{background:#49412e;}
        QFrame#contentCard{background:#1a1d1f;border:1px solid #303436;border-radius:12px;}
        QFrame#contentCard:hover{background:#202426;border-color:#77704f;}
        QLabel#muted{color:#8f9697;}
        QLabel#catalogueStatus{color:#a8aead;padding:7px 2px;}
        QTabWidget::pane{border:1px solid #303436;border-radius:9px;background:#171a1c;}
        QTabBar::tab{background:#1c2021;color:#aeb3b1;padding:11px 18px;margin-right:4px;border-radius:6px;}
        QTabBar::tab:selected{background:#373326;color:#e7c879;}
        QScrollBar:vertical{background:#141718;width:9px;margin:2px;}
        QScrollBar::handle:vertical{background:#414748;border-radius:4px;min-height:30px;}
        """)

    def _section_label(self, text):
        label = QLabel(text)
        label.setStyleSheet("color:#8291a1;font-size:10px;font-weight:700;padding:12px 5px 5px;")
        return label

    def _heading(self, layout, title, subtitle=""):
        label = QLabel(title)
        label.setStyleSheet("font-size:27px;font-weight:700;")
        layout.addWidget(label)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("muted")
            layout.addWidget(sub)

    def _build_page(self, name):
        if name == "Crawler Manager":
            return self._crawler_page()
        if name in ("Home", "Discover", "Movies", "Series", "Web", "Video", "My Library"):
            return self._catalogue_page(name)
        if name == "History":
            return self._history_page()
        if name == "Downloads and Tasks":
            return self._placeholder(name, "Download and background task management will be connected to the task service.")
        if name == "VLC Playback":
            return self._vlc_page()
        if name == "Server Dashboard":
            return self._placeholder(name, f"Local StreamCore API: {self.base}\nUse this area for server health, catalogue counts and service status.")
        return self._placeholder(name, "Application configuration is stored in windows-server/config.yaml.")

    def _history_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 26, 32, 24)
        self._heading(layout, "History", "Resume local media or revisit completed sessions.")
        self.history_status = QLabel("Loading playback history…")
        self.history_status.setObjectName("muted")
        layout.addWidget(self.history_status)
        body = QWidget()
        self.history_grid = QGridLayout(body)
        layout.addWidget(body, 1)
        return page

    def load_history(self):
        self._request("/api/history?limit=100", callback=self._history_loaded)

    def _history_loaded(self, data, error):
        self._clear_cards(self.history_grid)
        if error:
            self.history_status.setText("History unavailable: " + error)
            return
        items = data.get("items", [])
        self.history_status.setText(str(len(items)) + " viewing records")
        self._render_catalogue(self.history_grid, self.history_status, items, "")
    def _vlc_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 26, 32, 24)
        self._heading(layout, "VLC Playback", "Control the active local VLC session.")
        self.vlc_status = QLabel("No active playback session.")
        self.vlc_status.setObjectName("muted")
        layout.addWidget(self.vlc_status)
        controls = QHBoxLayout()
        for label, command in (("Play", "play"), ("Pause / Resume", "pause"), ("Stop", "stop"),
                               ("Back 10s", "seek -10"), ("Forward 10s", "seek +10")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, cmd=command: self._vlc_control(cmd))
            controls.addWidget(button)
        controls.addStretch()
        layout.addLayout(controls)
        layout.addStretch()
        return page

    def refresh_vlc_page(self):
        if not hasattr(self, "vlc_status"):
            return
        process = getattr(self, "vlc_process", None)
        if process and process.poll() is None:
            self.vlc_status.setText("VLC session active: " + getattr(self, "active_title", "Media"))
        else:
            self.vlc_status.setText("No active playback session.")

    def _placeholder(self, name, description):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 28, 34, 28)
        self._heading(layout, name, description)
        layout.addStretch()
        return page

    def show_page(self, name):
        if not name:
            return
        page = self.pages.get(name)
        if page is not None:
            self.stack.setCurrentWidget(page)
            if name == "Home":
                self.load_home()
            elif name == "History":
                self.load_history()
            elif name in ("Discover", "Movies", "Series", "Web", "Video", "My Library"):
                self.load_catalogue(name)
            elif name == "VLC Playback":
                self.refresh_vlc_page()
            elif name == "Crawler Manager":
                self.refresh_crawler()

    def _catalogue_page(self, name):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 26, 32, 24)
        self._heading(layout, name, self._page_description(name))
        if name in ("Home", "Discover"):
            search_row = QHBoxLayout()
            query = QLineEdit()
            query.setPlaceholderText("Search titles, websites and videos…")
            search = QPushButton("Search")
            search.clicked.connect(lambda: self.run_search(query.text()))
            query.returnPressed.connect(lambda: self.run_search(query.text()))
            search_row.addWidget(query, 1)
            search_row.addWidget(search)
            layout.addLayout(search_row)
            if name == "Home":
                self.home_status = QLabel("Loading your streaming home…")
                self.home_status.setObjectName("muted")
                layout.addWidget(self.home_status)
                self.home_grids = {}
                for key, heading in (("continue_watching", "Continue Watching"), ("recently_added", "Recently Added"), ("recently_discovered", "Recently Discovered")):
                    shelf = QWidget()
                    shelf_layout = QVBoxLayout(shelf)
                    shelf_layout.setContentsMargins(0, 4, 0, 4)
                    shelf_title = QLabel(heading)
                    shelf_title.setStyleSheet("font-size:18px;font-weight:650;")
                    shelf_layout.addWidget(shelf_title)
                    shelf_grid = QGridLayout()
                    shelf_layout.addLayout(shelf_grid)
                    self.home_grids[key] = shelf_grid
                    layout.addWidget(shelf)
        elif name == "My Library":
            row = QHBoxLayout()
            scan = QPushButton("Scan media folders")
            scan.clicked.connect(self.scan_library)
            row.addWidget(scan)
            row.addStretch()
            layout.addLayout(row)
        elif name in ("Movies", "Series", "Web", "Video"):
            row = QHBoxLayout()
            info = QLabel("Catalogue records are shown here when their metadata is available.")
            info.setObjectName("muted")
            row.addWidget(info)
            row.addStretch()
            layout.addLayout(row)

        if name == "Home":
            return page
        self.page_status = QLabel("Loading catalogue…")
        self.page_status.setObjectName("catalogueStatus")
        layout.addWidget(self.page_status)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        self.cards = QGridLayout(body)
        self.cards.setContentsMargins(0, 8, 8, 8)
        self.cards.setSpacing(16)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        page.setProperty("streamcore_page", name)
        return page

    def load_home(self):
        self._request("/api/home", callback=self._home_loaded)

    def _home_loaded(self, data, error):
        if error:
            self.home_status.setText("Home feed unavailable: " + error)
            return
        for key in ("continue_watching", "recently_added", "recently_discovered"):
            self._render_catalogue(self.home_grids[key], self.home_status, data.get(key, []), "")
        self.home_status.setText("Your personal catalogue")

    def _page_description(self, name):
        return {
            "Home": "Your personal streaming home.",
            "Discover": "Search and explore the unified StreamCore catalogue.",
            "Movies": "Browse movie catalogue records.",
            "Series": "Browse series and episodic content.",
            "Web": "Explore indexed public websites and pages.",
            "Video": "Discover online and locally indexed videos.",
            "My Library": "Your locally indexed media collection.",
        }.get(name, "")

    def _clear_cards(self, grid):
        while grid.count():
            item = grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def load_catalogue(self, name):
        page = self.pages[name]
        grid = page.findChild(QGridLayout)
        status = page.findChild(QLabel, "catalogueStatus")
        if status:
            status.setText("Loading catalogue…")
        media_type = {"Movies": "movie", "Series": "series", "Web": "website", "Video": "video"}.get(name, "")
        if name == "My Library":
            self._request("/api/library/items?limit=100", callback=lambda data, error: self._render_catalogue(grid, status, data.get("items", []), error))
            return
        self._request("/api/catalogue?" + urllib.parse.urlencode({"media_type": media_type, "limit": 100}),
                      callback=lambda data, error: self._render_catalogue(grid, status, data.get("items", []), error))

    def _render_catalogue(self, grid, status, items, error):
        self._clear_cards(grid)
        if error:
            if status:
                status.setText("Catalogue unavailable: " + error)
            return
        if status:
            status.setText(f"{len(items)} catalogue items")
        for index, item in enumerate(items):
            card = QFrame()
            card.setObjectName("contentCard")
            box = QVBoxLayout(card)
            artwork = item.get("thumbnail") or item.get("poster_url") or ""
            if artwork and artwork.startswith("/"):
                artwork = self.base + artwork
            box.addWidget(Poster(artwork, self.net))
            title = QLabel(item.get("title") or "Untitled")
            title.setWordWrap(True)
            title.setStyleSheet("font-weight:650;")
            box.addWidget(title)
            desc = QLabel(item.get("site_name") or item.get("provider") or item.get("media_type") or "Catalogue")
            desc.setObjectName("muted")
            box.addWidget(desc)
            action = QPushButton("Details")
            action.clicked.connect(lambda checked=False, value=item: self.show_media_details(value))
            box.addWidget(action)
            grid.addWidget(card, index // 3, index % 3)

    def show_media_details(self, item):
        if item.get("kind") == "local" and item.get("path_id"):
            self._request("/api/media/" + str(item["path_id"]),
                          callback=lambda data, error: self._show_details(data, error, item))
        else:
            self._show_details(item, "", item)

    def _show_details(self, data, error, fallback):
        if error:
            QMessageBox.warning(self, "Media details", error)
            return
        item = data or fallback
        title = item.get("title") or "Untitled"
        position = float(item.get("position_seconds") or 0)
        duration = float(item.get("duration_seconds") or 0)
        state = "Completed" if item.get("completed") else ("Resume available" if position > 0 else "Not started")
        message = title + "\n\n" + (item.get("description") or "No description available.")
        message += "\n\nPlayback: " + state
        if duration:
            message += "\nProgress: " + str(int(position)) + " / " + str(int(duration)) + " seconds"
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Media details")
        dialog.setText(message)
        play = dialog.addButton("Play / Resume", QMessageBox.AcceptRole)
        dialog.addButton(QMessageBox.Close)
        dialog.exec()
        if dialog.clickedButton() is play:
            self.open_result(item)

    def run_search(self, query):
        if not query.strip():
            return
        self.stack.setCurrentWidget(self.pages["Discover"])
        page = self.pages["Discover"]
        grid = page.findChild(QGridLayout)
        status = page.findChild(QLabel, "muted")
        self._request("/api/search?" + urllib.parse.urlencode({"q": query, "source": "all", "limit": 48}),
                      callback=lambda data, error: self._render_search(grid, status, data.get("results", []), error))

    def _render_search(self, grid, status, items, error):
        self._clear_cards(grid)
        if error:
            status.setText("Search failed: " + error)
            return
        status.setText(f"{len(items)} results")
        for index, item in enumerate(items):
            card = QFrame()
            card.setObjectName("contentCard")
            box = QVBoxLayout(card)
            box.addWidget(Poster(item.get("thumbnail"), self.net))
            title = QLabel(item.get("title") or "Untitled")
            title.setWordWrap(True)
            title.setStyleSheet("font-weight:650;")
            box.addWidget(title)
            meta = QLabel(item.get("provider") or item.get("source") or item.get("kind") or "Result")
            meta.setObjectName("muted")
            box.addWidget(meta)
            action = QPushButton("Play" if item.get("kind") == "local" else "Open")
            action.clicked.connect(lambda checked=False, value=item: self.open_result(value))
            box.addWidget(action)
            grid.addWidget(card, index // 4, index % 4)

    def open_result(self, item):
        if item.get("kind") == "local" and item.get("path_id") and self.vlc:
            try:
                process = getattr(self, "vlc_process", None)
                if process and process.poll() is None:
                    self._vlc_command("stop")
                self.active_media = item
                self.active_title = item.get("title") or "Media"
                self.vlc_process = subprocess.Popen(
                    [self.vlc, "--extraintf", "rc", "--rc-host", "127.0.0.1:4212",
                     "--start-time=" + str(int(float(item.get("position_seconds") or 0))),
                     self.base + f"/api/media/{item['path_id']}/file"], close_fds=True)
                self.vlc_timer.start()
                if hasattr(self, "vlc_status"):
                    self.vlc_status.setText("Playing: " + self.active_title)
            except OSError as exc:
                QMessageBox.warning(self, "VLC launch failed", str(exc))
        else:
            self.open_url(item.get("web_url") or item.get("url"))

    def _vlc_command(self, command):
        import socket
        try:
            with socket.create_connection(("127.0.0.1", 4212), timeout=1.0) as conn:
                conn.sendall((command + chr(10)).encode("utf-8"))
                conn.settimeout(0.2)
                try:
                    return conn.recv(4096).decode("utf-8", "ignore")
                except OSError:
                    return ""
        except OSError:
            return ""

    def _vlc_control(self, command):
        process = getattr(self, "vlc_process", None)
        if not process or process.poll() is not None:
            self.vlc_status.setText("No active VLC session.")
            return
        self._vlc_command(command)
        self.vlc_status.setText("VLC command sent: " + command)

    def _poll_vlc(self):
        item = getattr(self, "active_media", None)
        process = getattr(self, "vlc_process", None)
        if not item or not process or process.poll() is not None:
            self.vlc_timer.stop()
            return
        import re
        time_reply = self._vlc_command("get_time")
        length_reply = self._vlc_command("get_length")
        def number(reply):
            values = re.findall(r"(?m)^\\s*(\\d+)\\s*$", reply or "")
            return float(values[-1]) if values else 0.0
        position, duration = number(time_reply), number(length_reply)
        if duration > 0:
            self._request("/api/history/progress", method="POST",
                          payload={"media_id": item["path_id"], "position_seconds": position,
                                   "duration_seconds": duration}, callback=lambda data, error: None)

    def open_url(self, url):
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def scan_library(self):
        def completed(data, error):
            if error:
                QMessageBox.warning(self, "Library scan", error)
                return
            QMessageBox.information(self, "Library scan", str(data))
            if self.stack.currentWidget() is self.pages.get("My Library"):
                self.load_catalogue("My Library")
        self._request("/api/library/scan", method="POST", payload={}, callback=completed)

    def _crawler_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 26, 32, 24)
        self._heading(layout, "Crawler Manager", "Manage sources and inspect the persistent metadata discovery queue.")
        tabs = QTabWidget()
        sources_tab = QWidget()
        sources_layout = QVBoxLayout(sources_tab)
        form = QFormLayout()
        self.source_url = QLineEdit()
        self.source_url.setPlaceholderText("https://example.org/")
        self.source_label = QLineEdit()
        self.source_depth = QSpinBox(); self.source_depth.setRange(0, 8); self.source_depth.setValue(2)
        self.source_pages = QSpinBox(); self.source_pages.setRange(1, 10000); self.source_pages.setValue(200)
        self.source_links = QSpinBox(); self.source_links.setRange(0, 200); self.source_links.setValue(40)
        self.source_refresh = QSpinBox(); self.source_refresh.setRange(1, 8760); self.source_refresh.setValue(24)
        form.addRow("Source URL", self.source_url)
        form.addRow("Display name", self.source_label)
        form.addRow("Maximum depth", self.source_depth)
        form.addRow("Maximum pages", self.source_pages)
        form.addRow("Links per page", self.source_links)
        form.addRow("Refresh interval (hours)", self.source_refresh)
        sources_layout.addLayout(form)
        controls = QHBoxLayout()
        add = QPushButton("Add source and crawl")
        add.clicked.connect(self.add_crawl_source)
        refresh = QPushButton("Refresh status")
        refresh.clicked.connect(self.refresh_crawler)
        controls.addWidget(add); controls.addWidget(refresh); controls.addStretch()
        sources_layout.addLayout(controls)
        self.sources_text = QTextEdit(); self.sources_text.setReadOnly(True)
        sources_layout.addWidget(self.sources_text, 1)
        jobs_tab = QWidget()
        jobs_layout = QVBoxLayout(jobs_tab)
        self.jobs_filter = QComboBox()
        self.jobs_filter.addItems(["all", "pending", "running", "completed", "failed"])
        self.jobs_filter.currentTextChanged.connect(lambda _: self.refresh_jobs())
        jobs_layout.addWidget(self.jobs_filter)
        self.jobs_text = QTextEdit(); self.jobs_text.setReadOnly(True)
        jobs_layout.addWidget(self.jobs_text, 1)
        tabs.addTab(sources_tab, "Sources")
        tabs.addTab(jobs_tab, "Jobs")
        layout.addWidget(tabs, 1)
        return page

    def add_crawl_source(self):
        url = self.source_url.text().strip()
        if not url:
            QMessageBox.warning(self, "Crawler source", "Enter a public HTTP or HTTPS URL.")
            return
        payload = {
            "url": url, "label": self.source_label.text().strip(),
            "max_depth": self.source_depth.value(), "max_pages": self.source_pages.value(),
            "max_links_per_page": self.source_links.value(),
            "recrawl_interval_hours": self.source_refresh.value(),
        }
        self._request("/api/crawler/sources", method="POST", payload=payload,
                      callback=lambda data, error: self._crawler_add_result(data, error))

    def _crawler_add_result(self, data, error):
        if error:
            QMessageBox.warning(self, "Crawler source", error)
        else:
            self.source_url.clear()
            QMessageBox.information(self, "Crawler source", f"Source registered. Job ID: {data.get('job_id', 'queued')}")
            self.refresh_crawler()

    def refresh_crawler(self):
        if not hasattr(self, "sources_text"):
            return
        self._request("/api/crawler/sources", callback=self._show_sources)
        self.refresh_jobs()

    def _show_sources(self, data, error):
        if error:
            self.sources_text.setPlainText("Could not load sources: " + error)
            return
        rows = data.get("sources", [])
        self.sources_text.setPlainText("\n\n".join(
            f"{row.get('label') or row.get('url')}\nURL: {row.get('url')}\nEnabled: {bool(row.get('enabled'))}\n"
            f"Depth: {row.get('max_depth')} · Page cap: {row.get('max_pages')} · Refresh: {row.get('recrawl_interval_hours')}h\n"
            f"Last crawl: {row.get('last_crawled_at') or 'Not yet crawled'} · Next: {row.get('next_crawl_at') or 'Not scheduled'}"
            for row in rows
        ) or "No sources registered yet.")

    def refresh_jobs(self):
        if not hasattr(self, "jobs_text"):
            return
        status = urllib.parse.quote(self.jobs_filter.currentText())
        self._request("/api/crawler/jobs?status=" + status + "&limit=100", callback=self._show_jobs)

    def _show_jobs(self, data, error):
        if error:
            self.jobs_text.setPlainText("Could not load jobs: " + error)
            return
        rows = data.get("jobs", [])
        self.jobs_text.setPlainText("\n\n".join(
            f"#{row.get('id')} · {row.get('status')} · attempt {row.get('attempts')}\n{row.get('url')}\n"
            f"Error: {row.get('error') or '—'}"
            for row in rows
        ) or "No crawler jobs in this view.")

    def _request(self, path, method="GET", payload=None, callback=None):
        worker = ApiWorker(self.base, path, method, payload)
        self.workers.append(worker)
        def complete(data, error):
            try:
                if callback:
                    callback(data, error)
            finally:
                if worker in self.workers:
                    self.workers.remove(worker)
                worker.deleteLater()
        worker.finished_data.connect(complete)
        worker.start()
