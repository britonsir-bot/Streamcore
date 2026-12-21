from __future__ import annotations
import json, urllib.parse, urllib.request, subprocess
from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLineEdit,QPushButton,
    QLabel,QScrollArea,QGridLayout,QFrame,QListWidget,QStackedWidget,QMessageBox,QComboBox)

class SearchWorker(QThread):
    done = Signal(list, str)
    def __init__(self, base, query, source):
        super().__init__(); self.base=base; self.query=query; self.source=source
    def run(self):
        try:
            url=self.base+"/api/search?"+urllib.parse.urlencode({"q":self.query,"source":self.source})
            with urllib.request.urlopen(url, timeout=45) as r: data=json.loads(r.read())
            self.done.emit(data.get("data",{}).get("results",[]), "")
        except Exception as e: self.done.emit([], str(e))

class Poster(QLabel):
    def __init__(self, url, manager):
        super().__init__("Thumbnail unavailable")
        self.setFixedSize(240,135); self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background:#252a32;color:#8f9aaa;border-radius:6px")
        if url:
            reply=manager.get(QNetworkRequest(QUrl(url)))
            reply.finished.connect(lambda: self._loaded(reply))
    def _loaded(self, reply):
        pix=QPixmap(); pix.loadFromData(reply.readAll())
        if not pix.isNull(): self.setPixmap(pix.scaled(self.size(),Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation))
        reply.deleteLater()

class MainWindow(QMainWindow):
    def __init__(self,cfg,root,vlc,host,port):
        super().__init__(); self.cfg=cfg; self.root=root; self.vlc=vlc
        self.base=f"http://127.0.0.1:{port}"; self.net=QNetworkAccessManager(self)
        self.setWindowTitle("StreamCore — VLC Media Server"); self.resize(1440,900); self.setMinimumSize(1050,680)
        central=QWidget(); outer=QHBoxLayout(central); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        nav=QListWidget(); nav.setFixedWidth(205); nav.addItems(["Home","Search","Library","Server","Settings"])
        self.stack=QStackedWidget()
        self.stack.addWidget(self._home()); self.stack.addWidget(self._search_page())
        self.stack.addWidget(self._simple("Library","Scan configured folders, then search the indexed catalogue."))
        self.stack.addWidget(self._simple("Server","Windows host · VLC: "+(vlc or "Not detected")))
        self.stack.addWidget(self._simple("Settings","Edit config.yaml. Add absolute folders under paths.media_roots, then restart."))
        outer.addWidget(nav); outer.addWidget(self.stack,1); self.setCentralWidget(central)
        nav.currentRowChanged.connect(self.stack.setCurrentIndex); nav.setCurrentRow(0)
        self.setStyleSheet("""
        QMainWindow,QWidget{background:#11151b;color:#edf1f5;font-family:'Segoe UI';}
        QListWidget{background:#191f27;border:0;padding:12px;color:#dce3eb;}
        QListWidget::item{padding:14px;border-radius:6px;} QListWidget::item:selected{background:#303b49;}
        QLineEdit,QComboBox{background:#202833;border:1px solid #394554;border-radius:8px;padding:10px;color:white;}
        QPushButton{background:#2d3947;border:0;border-radius:7px;padding:10px 16px;color:white;}
        QPushButton:hover{background:#405165;}
        QFrame#posterCard{background:#1a2028;border:1px solid #2c3541;border-radius:9px;}
        """)
    def _home(self):
        w=QWidget(); l=QVBoxLayout(w)
        heading=QLabel("STREAMCORE"); heading.setStyleSheet("font-size:30px;font-weight:700"); l.addWidget(heading)
        tagline=QLabel("Your media. One library. Every screen."); tagline.setStyleSheet("color:#9aa8b8;font-size:15px"); l.addWidget(tagline)
        row=QHBoxLayout(); q=QLineEdit(); q.setPlaceholderText("Search movies, videos, channels…"); b=QPushButton("Search")
        b.clicked.connect(lambda:self._run_search(q.text(),"all")); q.returnPressed.connect(lambda:self._run_search(q.text(),"all"))
        row.addWidget(q,1); row.addWidget(b); l.addLayout(row)
        scan=QPushButton("Scan configured media folders"); scan.clicked.connect(self._scan); l.addWidget(scan)
        l.addStretch(); return w
    def _search_page(self):
        w=QWidget(); l=QVBoxLayout(w); top=QHBoxLayout()
        self.query=QLineEdit(); self.query.setPlaceholderText("Search web, videos, images, news and your library…")
        self.source=QComboBox(); self.source.addItems(["All sources","Local library","Web","YouTube","Videos","Images","News"])
        b=QPushButton("Search"); b.clicked.connect(lambda:self._run_search(self.query.text(),["all","library","web","youtube","video","image","news"][self.source.currentIndex()]))
        self.query.returnPressed.connect(lambda:self._run_search(self.query.text(),["all","library","web","youtube","video","image","news"][self.source.currentIndex()]))
        top.addWidget(self.query,1); top.addWidget(self.source); top.addWidget(b); l.addLayout(top)
        self.results=QGridLayout(); self.results.setSpacing(16)
        area=QWidget(); area.setLayout(self.results); scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(area); l.addWidget(scroll)
        self.empty=QLabel("Search to discover videos with poster thumbnails."); l.addWidget(self.empty)
        return w
    def _simple(self,title,desc):
        w=QWidget(); l=QVBoxLayout(w); heading=QLabel(title); heading.setStyleSheet("font-size:26px;font-weight:600")
        l.addWidget(heading); l.addWidget(QLabel(desc)); l.addStretch(); return w
    def _run_search(self,q,source):
        if not q.strip(): return
        self.stack.setCurrentIndex(1); self.query.setText(q); self.empty.setText("Searching…")
        self.worker=SearchWorker(self.base,q,source); self.worker.done.connect(self._show_results); self.worker.start()
    def _show_results(self,items,error):
        while self.results.count():
            item=self.results.takeAt(0); widget=item.widget()
            if widget: widget.deleteLater()
        if error: self.empty.setText("Search failed: "+error); return
        self.empty.setText(f"{len(items)} results")
        for i,item in enumerate(items):
            card=QFrame(); card.setObjectName("posterCard"); v=QVBoxLayout(card)
            v.addWidget(Poster(item.get("thumbnail"),self.net))
            title=QLabel(item.get("title","Untitled")); title.setWordWrap(True); title.setStyleSheet("font-weight:600")
            meta=QLabel(item.get("source","")); meta.setStyleSheet("color:#9aa8b8;font-size:11px")
            v.addWidget(title); v.addWidget(meta)
            btn=QPushButton("Play" if item.get("kind")=="local" else "Open source")
            btn.clicked.connect(lambda checked=False,x=item:self._open_item(x)); v.addWidget(btn)
            self.results.addWidget(card,i//4,i%4)
    def _open_item(self,item):
        if item.get("kind")=="local" and item.get("path_id") and self.vlc:
            url=self.base+f"/api/media/{item['path_id']}/file"
            try: subprocess.Popen([self.vlc,url],close_fds=True)
            except OSError as exc: QMessageBox.warning(self,"VLC launch failed",str(exc))
        elif item.get("provider")=="youtube" and item.get("web_url"):
            if self.vlc:
                try:
                    video_id=item.get("id","").split(":",1)[-1]
                    endpoint=self.base+f"/api/resolve/youtube/{video_id}"
                    with urllib.request.urlopen(endpoint,timeout=45) as response:
                        resolved=json.loads(response.read()).get("data",{}).get("stream_url")
                    if resolved:
                        subprocess.Popen([self.vlc,resolved],close_fds=True)
                        return
                except Exception:
                    pass
            QDesktopServices.openUrl(QUrl(item["web_url"]))
        elif item.get("web_url"):
            QDesktopServices.openUrl(QUrl(item["web_url"]))
        else:
            QMessageBox.information(self,"Playback","This result has no external URL or local playback target.")
    def _scan(self):
        try:
            req=urllib.request.Request(self.base+"/api/library/scan",data=b"",method="POST")
            with urllib.request.urlopen(req,timeout=120) as r: data=json.loads(r.read())
            QMessageBox.information(self,"Library scan",str(data.get("data",{})))
        except Exception as e: QMessageBox.warning(self,"Scan failed",str(e))
