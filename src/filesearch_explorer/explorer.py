"""FileSearch Explorer 2.0 alpha: read-only browsing, shared indexing and DB search."""
# PyInstaller worker dispatch must precede GUI initialization.
if __name__=="__main__":
    import multiprocessing
    multiprocessing.freeze_support()
import os, sys, hashlib, threading, queue, time
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, QLockFile, QDir, QUrl, QSize, QFileInfo, QMimeData
from PySide6.QtGui import QAction, QDesktopServices, QStandardItem, QStandardItemModel, QKeySequence, QDrag, QIcon, QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QTreeView,QTableView,QFileSystemModel,QTabWidget,QLineEdit,QPushButton,QComboBox,QLabel,QMessageBox,QFileDialog,QMenu,QAbstractItemView,QHeaderView,QFileIconProvider,QStyle,QDialog,QFormLayout,QSpinBox,QTreeWidget,QTreeWidgetItem,QToolButton,QTextBrowser)
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from .explorer_places import Favorites, defaults, list_subfolders
from .preview_core import load_preview
from html import escape
from .search_presentation import MATCH_CHOICES, ICON_STYLES, icon_key
from .file_types import GROUPS
from .explorer_core import TabState, IndexController, db_path, add_search_root
from .db_manager import Manager
from .FileSearch_v1_9 import Database, MODES, LOCAL, NETWORK, CLOUD, UNKNOWN

from .theme import STYLE
from .security_policy import open_policy


def button(text,fn,primary=False):
    b=QPushButton(text);b.setProperty('primary',primary);b.clicked.connect(fn)
    if text in ('◀','▶','↑','⟳','+','×','▣'):b.setProperty('compact',True);b.setFixedSize(24,24)
    return b

def result_icons():
    icons={}
    for key,(color,letter) in ICON_STYLES.items():
        pix=QPixmap(32,32);pix.setDevicePixelRatio(2);pix.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pix)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(color));painter.drawRoundedRect(2,1,12,14,2,2)
            font=QFont();font.setPixelSize(10);font.setBold(True);painter.setFont(font);painter.setPen(QColor('#ffffff'));painter.drawText(2,1,12,14,Qt.AlignmentFlag.AlignCenter,letter)
        finally:painter.end()
        icons[key]=QIcon(pix)
    return icons

class PlacesList(QTreeWidget):
    PATH=Qt.ItemDataRole.UserRole
    GROUP=int(Qt.ItemDataRole.UserRole)+1
    STATE=int(Qt.ItemDataRole.UserRole)+2
    TOKEN=int(Qt.ItemDataRole.UserRole)+3
    def __init__(self,tab):
        super().__init__();self.tab=tab;self.setObjectName("places");self.setHeaderHidden(True);self.setIndentation(14);self.setUniformRowHeights(True);self.setIconSize(QSize(16,16));self.setAcceptDrops(True);self.setDragEnabled(True);self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop);self.setDropIndicatorShown(False);self.itemClicked.connect(self.activate);self.itemExpanded.connect(self.expand_folder);self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.customContextMenuRequested.connect(self.menu)
        self.icons=QFileIconProvider();self.pending={};self.results=queue.Queue();self.serial=0;self.groups={}
        for name in ('標準フォルダ','お気に入り','PC・ドライブ'):
            head=QTreeWidgetItem(self,[name]);font=head.font(0);font.setBold(True);head.setFont(0,font);head.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator);self.groups[name]=head;head.setExpanded(True)
        for name,path in defaults():self.add_folder(self.groups['標準フォルダ'],name,path,'標準フォルダ')
        for drive in QDir.drives():
            path=drive.absoluteFilePath();self.add_folder(self.groups['PC・ドライブ'],os.path.normpath(path),path,'PC・ドライブ',drive=True)
        self.refresh();self.nav_timer=QTimer(self);self.nav_timer.timeout.connect(self.poll_folders);self.nav_timer.start(60)
    def add_folder(self,parent,name,path,group='',drive=False):
        item=QTreeWidgetItem(parent,[name]);item.setData(0,self.PATH,path);item.setData(0,self.GROUP,group);item.setData(0,self.STATE,'idle');item.setToolTip(0,path);item.setIcon(0,self.icons.icon(QFileIconProvider.IconType.Drive if drive else QFileIconProvider.IconType.Folder));item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator);return item
    def refresh(self):
        head=self.groups['お気に入り'];wanted={os.path.normcase(os.path.normpath(p)):p for p in self.tab.session.favorites.items}
        for i in reversed(range(head.childCount())):
            item=head.child(i);k=os.path.normcase(os.path.normpath(item.data(0,self.PATH)))
            if k not in wanted:self.forget(item);head.takeChild(i)
            else:wanted.pop(k)
        for p in wanted.values():self.add_folder(head,os.path.basename(p) or p,p,'お気に入り')
    def forget(self,item):
        token=item.data(0,self.TOKEN);self.pending.pop(token,None)
        for i in range(item.childCount()):self.forget(item.child(i))
    def expand_folder(self,item):
        p=item.data(0,self.PATH)
        if not p or item.data(0,self.STATE) in ('loading','loaded'):return
        self.forget(item);item.takeChildren();item.setData(0,self.STATE,'loading');self.serial+=1;token=self.serial;item.setData(0,self.TOKEN,token);self.pending[token]=item;QTreeWidgetItem(item,['読み込み中…']);out=self.results
        def work():
            try:
                rows=list_subfolders(p)
                out.put((token,rows,None))
            except OSError as ex:out.put((token,[],str(ex)))
        threading.Thread(target=work,daemon=True).start()
    def reload_folder(self,item):
        self.forget(item);item.takeChildren();item.setData(0,self.STATE,'idle');item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
        if not item.isExpanded():item.setExpanded(True)
        else:self.expand_folder(item)
    def poll_folders(self):
        while True:
            try:token,rows,error=self.results.get_nowait()
            except queue.Empty:return
            item=self.pending.pop(token,None)
            if item is None:continue
            item.takeChildren();item.setData(0,self.STATE,'idle' if error else 'loaded')
            if error:
                child=QTreeWidgetItem(item,['アクセスできません']);child.setToolTip(0,error)
            elif not rows:item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.DontShowIndicatorWhenChildless)
            else:
                for name,path in rows:self.add_folder(item,name,path)
    def activate(self,item,column):
        p=item.data(0,self.PATH)
        if p:self.tab.navigate(p)
    def startDrag(self,actions):
        paths=[item.data(0,self.PATH) for item in self.selectedItems() if item.data(0,self.PATH)]
        if not paths:return
        mime=QMimeData();mime.setData('application/x-filesearch-favorites', '\n'.join(paths).encode('utf-8'));drag=QDrag(self);drag.setMimeData(mime);drag.exec(Qt.DropAction.CopyAction)
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls() or e.mimeData().hasFormat('application/x-filesearch-favorites'):e.setDropAction(Qt.DropAction.CopyAction);e.accept()
    def dragMoveEvent(self,e):
        if e.mimeData().hasUrls() or e.mimeData().hasFormat('application/x-filesearch-favorites'):e.setDropAction(Qt.DropAction.CopyAction);e.accept()
    def dropEvent(self,e):
        paths=[url.toLocalFile() for url in e.mimeData().urls() if url.isLocalFile()]
        if e.mimeData().hasFormat('application/x-filesearch-favorites'):paths+=bytes(e.mimeData().data('application/x-filesearch-favorites')).decode('utf-8').splitlines()
        for p in paths:
            if os.path.isdir(p):self.tab.session.pin(p,self)
        e.setDropAction(Qt.DropAction.CopyAction);e.accept()
    def menu(self,pos):
        item=self.itemAt(pos);p=item.data(0,self.PATH) if item else None;m=QMenu(self)
        m.addAction('現在のフォルダをお気に入りに追加',lambda:self.tab.session.pin(self.tab.state.folder,self));m.addAction('フォルダを選んで追加',self.choose)
        if p:
            a=m.addAction('このフォルダをDB検索対象に追加',lambda:self.tab.session.add_search_folder(p,self));a.setEnabled(not self.tab.session.index.busy);m.addSeparator();m.addAction('配下を再読み込み',lambda:self.reload_folder(item));m.addAction('お気に入りに追加',lambda:self.tab.session.pin(p,self));m.addAction('新しいタブで開く',lambda:self.tab.window.add_tab(p));m.addAction('新しいウィンドウで開く',lambda:self.tab.session.new_window(p))
            if item.data(0,self.GROUP)=='お気に入り':m.addAction('お気に入りから削除',lambda:self.tab.session.unpin(p,self))
        m.exec(self.viewport().mapToGlobal(pos))
    def choose(self):
        p=QFileDialog.getExistingDirectory(self,'お気に入りに追加')
        if p:self.tab.session.pin(p,self)

class BrowserTab(QWidget):
    def __init__(self,window,path):
        super().__init__();self.window=window;self.session=window.session;self.state=TabState(path);self.generation=0;self.cancel=threading.Event();self.inbox=queue.Queue();self.page=0;self.total=0;self.active=None
        layout=QVBoxLayout(self);layout.setContentsMargins(3,3,3,2);layout.setSpacing(3);bar=QHBoxLayout();bar.setSpacing(3);layout.addLayout(bar)
        self.file_menu_button=window.create_menu_button(self);bar.addWidget(self.file_menu_button)
        self.panel_button=button('◀',self.toggle_places);self.panel_button.setToolTip('左パネルを閉じる');self.panel_button.setAccessibleName('左パネルを閉じる');bar.addWidget(self.panel_button)
        for text,tip,fn in [('◀','戻る (Alt+←)',lambda:self.step(-1)),('▶','進む (Alt+→)',lambda:self.step(1)),('↑','上の階層 (Alt+↑)',self.up),('⟳','表示更新 (F5)',self.refresh)]:
            b=button(text,fn);b.setToolTip(tip);b.setAccessibleName(tip);bar.addWidget(b)
        self.address=QLineEdit(path);self.address.setMinimumWidth(120);self.address.returnPressed.connect(lambda:self.navigate(self.address.text()));bar.addWidget(self.address,3)
        self.query=QLineEdit();self.query.setObjectName("searchInput");self.query.setMinimumWidth(110);self.query.setPlaceholderText('ファイル名・本文を検索');self.query.returnPressed.connect(self.search);bar.addWidget(self.query,2);bar.addWidget(button('検索',self.search,True))
        self.regex=QToolButton();self.regex.setObjectName('regexButton');self.regex.setText('.*');self.regex.setCheckable(True);self.regex.setFixedSize(24,24);self.regex.setToolTip('正規表現検索（DB正規化済み文字列）');self.regex.setAccessibleName('正規表現検索');bar.addWidget(self.regex)
        self.scope=QComboBox();self.scope.setToolTip('検索範囲');self.scope.setMaximumWidth(180);self.scope.addItems(['全登録ルート','現在のフォルダ＋配下','現在のフォルダ','現在のドライブ','ローカル','ネットワーク','クラウド']);bar.addWidget(self.scope)
        self.kind=QComboBox();self.kind.setToolTip('ファイル種類');self.kind.setMaximumWidth(100);self.kind.addItems(['すべて',*GROUPS,'その他','拡張子なし','拡張子指定…']);bar.addWidget(self.kind);self.ext_filter=QLineEdit();self.ext_filter.setPlaceholderText('拡張子');self.ext_filter.setToolTip('例：xlsx、step、dll');self.ext_filter.setMaximumWidth(85);self.ext_filter.hide();self.ext_filter.returnPressed.connect(self.search);bar.addWidget(self.ext_filter);self.kind.currentTextChanged.connect(lambda value:self.ext_filter.setVisible(value=='拡張子指定…'));self.match=QComboBox();self.match.setToolTip('一致箇所で絞り込み');self.match.setAccessibleName('一致箇所');self.match.addItem('一致: すべて','すべて');
        for choice in MATCH_CHOICES[1:]:self.match.addItem(choice,choice)
        self.match.setMaximumWidth(115);bar.addWidget(self.match);self.match.currentIndexChanged.connect(self.match_changed);self.result_icons=result_icons();clear=button('×',self.browse);clear.setToolTip('検索を解除して閲覧に戻る');clear.setAccessibleName('閲覧に戻る');bar.addWidget(clear)
        self.preview_button=button("▣",self.toggle_preview);self.preview_button.setFixedSize(24,24);self.preview_button.setToolTip("右プレビューを開く / 閉じる");self.preview_button.setAccessibleName("プレビュー");bar.addWidget(self.preview_button)
        split=self.split=QSplitter();self.panel_width=220;self.panel_closed=False;layout.addWidget(split,1);self.fs=QFileSystemModel(self);self.fs.setReadOnly(True);self.fs.setOption(QFileSystemModel.Option.DontUseCustomDirectoryIcons,True);self.fs.setFilter(QDir.Filter.AllDirs|QDir.Filter.Files|QDir.Filter.NoDotAndDotDot);self.fs.setRootPath('');self.places=PlacesList(self);split.addWidget(self.places)
        self.view=QTreeView();self.view.setAlternatingRowColors(True);self.view.setModel(self.fs);self.view.setRootIsDecorated(False);self.view.setItemsExpandable(False);self.view.setSortingEnabled(True);self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.view.setDragEnabled(False);self.view.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop);self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.view.doubleClicked.connect(self.open_index);self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.view.customContextMenuRequested.connect(self.menu);split.addWidget(self.view);split.setChildrenCollapsible(False);split.setSizes([220,780]);self.view.setColumnWidth(0,300)
        self.preview=QWidget();pl=QVBoxLayout(self.preview);pl.setContentsMargins(4,2,4,2);pl.setSpacing(3);head=QHBoxLayout();pl.addLayout(head);heading=QLabel("DBプレビュー");heading.setProperty("section",True);head.addWidget(heading,1);head.addWidget(button("×",self.toggle_preview));self.preview_text=QTextBrowser();self.preview_text.setOpenExternalLinks(False);self.preview_text.setOpenLinks(False);pl.addWidget(self.preview_text,1);nav=QHBoxLayout();pl.addLayout(nav);self.preview_prev=button("◀",lambda:self.preview_turn(-1));self.preview_next=button("▶",lambda:self.preview_turn(1));self.preview_count=QLabel("");nav.addWidget(self.preview_prev);nav.addWidget(self.preview_count,1);nav.addWidget(self.preview_next);self.preview_width=310;split.addWidget(self.preview);self.preview.hide();self.preview_serial=0;self.preview_busy=False;self.preview_data=None;self.preview_pos=0;self.preview_path=None;self.preview_inbox=queue.Queue();self.preview_timer=QTimer(self);self.preview_timer.setSingleShot(True);self.preview_timer.timeout.connect(self.preview_request);self.preview_poll=QTimer(self);self.preview_poll.timeout.connect(self.preview_receive);self.preview_poll.start(60);self.bind_preview_selection()
        foot=QHBoxLayout();foot.setSpacing(3);layout.addLayout(foot);self.info=QLabel('');self.info.setTextFormat(Qt.TextFormat.PlainText);self.info.setProperty('muted',True);foot.addWidget(self.info,1);self.prev=button('◀',lambda:self.turn(-1));self.prev.setToolTip('前のページ');self.next=button('▶',lambda:self.turn(1));self.next.setToolTip('次のページ');foot.addWidget(self.prev);foot.addWidget(self.next)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(40);self.browse()
    def toggle_places(self):
        if not self.panel_closed:
            self.panel_width=max(100,self.split.sizes()[0]);self.places.hide();self.panel_closed=True
        else:
            self.places.show();self.split.setSizes([self.panel_width,max(100,self.split.width()-self.panel_width-(0 if self.preview.isHidden() else self.preview_width)),0 if self.preview.isHidden() else self.preview_width]);self.panel_closed=False
        tip='左パネルを開く' if self.panel_closed else '左パネルを閉じる'
        self.panel_button.setText('▶' if self.panel_closed else '◀');self.panel_button.setToolTip(tip);self.panel_button.setAccessibleName(tip)
    def bind_preview_selection(self):
        sel=self.view.selectionModel()
        if sel:
            try:sel.selectionChanged.disconnect(self.preview_schedule)
            except (RuntimeError,TypeError):pass
            sel.selectionChanged.connect(self.preview_schedule)
    def toggle_preview(self):
        if self.preview.isHidden():
            self.preview.show();left=0 if self.places.isHidden() else max(100,self.split.sizes()[0]);self.split.setSizes([left,max(100,self.split.width()-left-self.preview_width),self.preview_width]);self.preview_schedule()
        else:
            self.preview_width=max(160,self.split.sizes()[2]);self.preview.hide();self.preview_serial+=1;self.preview_timer.stop();self.preview_data=None
    def preview_schedule(self,*args):
        self.preview_serial+=1;self.preview_timer.stop();self.preview_data=None;self.preview_pos=0;self.preview_count.clear();self.preview_prev.setEnabled(False);self.preview_next.setEnabled(False)
        if self.preview.isHidden():return
        self.preview_text.setPlainText('ファイルを1件選択してください。');self.preview_timer.start(180)
    def selected_paths(self):
        selection=self.view.selectionModel()
        if selection is None:return []
        return list(dict.fromkeys(p for ix in selection.selectedRows(0) if (p:=self.path_at(ix))))
    def preview_request(self):
        if self.preview.isHidden():return
        paths=self.selected_paths()
        if len(paths)!=1:
            self.preview_text.setPlainText("ファイルを1件選択してください。")
            return
        if self.preview_busy:self.preview_timer.start(180);return
        path=paths[0];self.preview_path=path;serial=self.preview_serial;query=self.active[0] if self.active else '';db=getattr(self.session,'db',None);out=self.preview_inbox
        if db is None:
            self.preview_text.setPlainText("DBに接続できません。")
            return
        regex_mode=bool(self.active and self.active[1].get('regex'));self.preview_busy=True;self.preview_text.setPlainText('DB情報を読み込み中…')
        def work():
            try:out.put((serial,(load_preview(db,path,query,True) if regex_mode else load_preview(db,path,query)),None))
            except Exception as ex:out.put((serial,None,str(ex)))
        threading.Thread(target=work,daemon=True).start()
    def preview_receive(self):
        while True:
            try:serial,data,error=self.preview_inbox.get_nowait()
            except queue.Empty:return
            self.preview_busy=False
            if serial!=self.preview_serial or self.preview.isHidden():continue
            if error:self.preview_text.setPlainText('プレビューエラー: '+error);continue
            self.preview_data=data;self.preview_pos=0;self.preview_render()
    def preview_turn(self,d):
        if self.preview_data and 0<=self.preview_pos+d<len(self.preview_data['snippets']):self.preview_pos+=d;self.preview_render()
    def preview_render(self):
        d=self.preview_data
        if not d:self.preview_text.setPlainText('DB未登録（フォルダを含む）\n'+str(self.preview_path or ''));return
        stamp=datetime.fromtimestamp(d['modified']).strftime('%Y/%m/%d %H:%M') if d['modified'] else '不明'
        html='<b>'+escape(d['filename'])+'</b><p>'+escape(str(self.preview_path))+'</p><p>更新日: '+stamp+'<br>サイズ: '+format(d['size'] or 0,',')+' bytes<br>解析状態: '+escape(str(d['state']))+'</p><hr><p>DB保存済みの正規化テキスト（原本は開きません）</p>'
        hits=d['snippets'];self.preview_prev.setEnabled(self.preview_pos>0);self.preview_next.setEnabled(self.preview_pos+1<len(hits))
        if hits:
            a,b,c,e,f=hits[self.preview_pos];html+='<p>'+escape(a+b)+'<span style="background-color:#806b27;color:white;font-weight:bold">'+escape(c)+'</span>'+escape(e+f)+'</p>';self.preview_count.setText(f'{self.preview_pos+1}/{len(hits)}（全{d["count"]}一致{"以上" if d.get('capped') else ""}）')
        else:
            self.preview_count.setText('本文一致なし' if self.active else '本文冒頭');html+='<p>'+escape(d['opening'] or '保存済み本文なし')+('…' if d['truncated'] else '')+'</p>'
        self.preview_text.setHtml(html)
    def title(self):return ('検索: '+self.query.text()) if self.active else (Path(self.state.folder).name or self.state.folder)
    def navigate(self,p):
        p=os.path.expandvars(os.path.expanduser(p.strip().strip('"')))
        if not os.path.isabs(p):p=os.path.join(self.state.folder,p)
        # QFileSystemModel loads directory data asynchronously; avoid probing remote paths on the UI thread.
        self.state.navigate(p);self.browse()
    def step(self,d):self.state.step(d);self.browse()
    def up(self):self.navigate(os.path.dirname(self.state.folder))
    def browse(self):
        self.cancel.set();self.generation+=1;self.active=None;self.query.clear();self.address.setText(self.state.folder);self.view.setModel(self.fs);ix=self.fs.setRootPath(self.state.folder);self.view.setRootIndex(ix);self.bind_preview_selection();self.preview_schedule();self.view.setSortingEnabled(True);self.info.setText('ファイルシステム閲覧（DB未登録も表示）');self.prev.setEnabled(False);self.next.setEnabled(False);self.window.rename(self)
    def refresh(self):
        if self.active:self.search()
        else:self.browse()
    def search(self):
        q=self.query.text() if self.regex.isChecked() else self.query.text().strip()
        if not q and (self.regex.isChecked() or self.kind.currentText()=='すべて'):return
        f={'type':self.kind.currentText(),'match':self.match.currentData(),'regex':self.regex.isChecked()};s=self.scope.currentIndex()
        if f['type']=='拡張子指定…':
            f['type']='すべて';f['extension']=self.ext_filter.text().strip()
            if not f['extension']:self.info.setText('拡張子を入力してください。拡張子なしは専用項目を選択。');return
        if s in (1,2,3):f.update(folder_scope=(os.path.splitdrive(self.state.folder)[0]+os.sep if s==3 else self.state.folder),recursive=s!=2)
        if s in (4,5,6):f['root_type']={4:LOCAL,5:NETWORK,6:CLOUD}[s]
        self.active=(q,f);self.page=0;self.run_search();self.window.rename(self)
    def match_changed(self):
        if self.active:
            q,f=self.active;self.active=(q,{**f,'match':self.match.currentData()});self.page=0;self.run_search()
    def run_search(self):
        self.preview_serial+=1;self.preview_timer.stop();self.preview_data=None;self.preview_text.setPlainText("検索中…");self.cancel.set();self.cancel=threading.Event();cancel=self.cancel;self.generation+=1;g=self.generation;q,f=self.active;offset=self.page*200;self.info.setText('検索中…');self.prev.setEnabled(False);self.next.setEnabled(False)
        def work():
            t=time.perf_counter()
            try:self.inbox.put((g,self.session.db.search(q,200,offset,f,cancel,True),time.perf_counter()-t,None))
            except Exception as ex:
                if not cancel.is_set():self.inbox.put((g,None,0,str(ex)))
        threading.Thread(target=work,daemon=True).start()
    def poll(self):
        while True:
            try:g,result,elapsed,err=self.inbox.get_nowait()
            except queue.Empty:return
            if g!=self.generation:continue
            if err:
                self.info.setText('検索エラー: '+err);self.total=0
                m=QStandardItemModel(self);m.setHorizontalHeaderLabels(['名前','場所','更新日時','種類','一致箇所']);old=getattr(self,'result_model',None);self.result_model=m;self.view.setModel(m);self.view.setRootIndex(m.index(-1,-1));self.bind_preview_selection();self.preview_schedule()
                if old:old.deleteLater()
                continue
            rows,self.total=result;m=QStandardItemModel(self);m.setHorizontalHeaderLabels(['名前','場所','更新日時','種類','一致箇所']);
            for r in rows:
                vals=[r['filename'],r['parent_path'],datetime.fromtimestamp(r['modified'] or 0).strftime('%Y/%m/%d %H:%M'),(r['extension'] or '').upper().lstrip('.'),r['match']];items=[QStandardItem(str(v)) for v in vals];items[0].setData(r['full_path'],Qt.ItemDataRole.UserRole);items[0].setIcon(self.result_icons[icon_key(r['extension'])]);m.appendRow(items)
            old=getattr(self,'result_model',None);self.result_model=m;self.view.setSortingEnabled(False);self.view.setModel(m);self.view.setRootIndex(m.index(-1,-1));self.bind_preview_selection();self.preview_schedule();self.view.setColumnWidth(0,260);self.view.setColumnWidth(1,300)
            if old:old.deleteLater()
            self.info.setText(f'{self.total:,}件 / {self.page+1} / {max(1,(self.total+199)//200)}ページ / {elapsed:.3f}秒');self.prev.setEnabled(self.page>0);self.next.setEnabled((self.page+1)*200<self.total)
    def turn(self,d):
        if self.active and 0<=self.page+d and (self.page+d)*200<self.total:self.page+=d;self.run_search()
    def path_at(self,ix):
        if not ix.isValid():return None
        return ix.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole) if self.view.model() is not self.fs else self.fs.filePath(ix)
    def open_index(self,ix):
        p=self.path_at(ix)
        if not p:return
        if self.view.model() is self.fs and self.fs.isDir(ix):self.navigate(p)
        else:
            policy=open_policy(p)
            if policy=='block':
                QMessageBox.information(self,'安全な閲覧','この形式はFileSearchから直接起動しません。必要な場合は保存先フォルダをWindowsエクスプローラーで開いてください。');return
            if policy=='confirm' and QMessageBox.question(self,'外部アプリで開く','マクロ等を含む可能性のある形式です。信頼できるファイルですか？\n'+p,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(p)):QMessageBox.warning(self,'開く','ファイルを開けませんでした。')
    def menu(self,pos):
        ix=self.view.indexAt(pos);p=self.path_at(ix);menu=QMenu(self)
        if not p:
            if self.view.model() is self.fs:
                folder=self.state.folder
            else:return
        else:
            isdir=self.view.model() is self.fs and self.fs.isDir(ix);folder=p if isdir else os.path.dirname(p)
            menu.addAction('開く',lambda:self.open_index(ix))
            menu.addAction('パスをコピー',lambda:QApplication.clipboard().setText(p))
        menu.addAction('フォルダを新しいタブで開く',lambda:self.window.add_tab(folder))
        menu.addAction('フォルダを新しいウィンドウで開く',lambda:self.session.new_window(folder))
        menu.addAction('Windowsエクスプローラーで開く',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(folder)))
        menu.addAction('お気に入りに追加',lambda:self.session.pin(folder,self));menu.addSeparator()
        a=menu.addAction('このフォルダをDB検索対象に追加',lambda:self.session.add_search_folder(folder,self));a.setEnabled(not self.session.index.busy)
        menu.exec(self.view.viewport().mapToGlobal(pos))
    def dispose(self):self.preview_serial+=1;self.preview_timer.stop();self.preview_poll.stop();self.cancel.set();self.timer.stop();self.places.nav_timer.stop();self.places.pending.clear()

class Window(QMainWindow):
    def __init__(self,session,path):
        super().__init__();self.session=session;self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose);self.setWindowTitle('FileSearch Explorer 2.0.1');self.resize(1120,720);self.setMinimumWidth(760);self.tabs=QTabWidget();self.tabs.setTabsClosable(True);self.tabs.setMovable(True);self.tabs.setDocumentMode(True);self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight);self.setCentralWidget(self.tabs);self.tabs.tabCloseRequested.connect(self.close_tab);newtab=button('+',lambda:self.add_tab(self.current().state.folder));newtab.setToolTip('新しいタブ (Ctrl+T)');self.tabs.setCornerWidget(newtab)
        menu=self.file_menu=QMenu('ファイル',self);self.action(menu,'新規ウィンドウ','Ctrl+N',lambda:session.new_window(self.current().state.folder));self.action(menu,'新規タブ','Ctrl+T',lambda:self.add_tab(self.current().state.folder));self.action(menu,'タブを閉じる','Ctrl+W',lambda:self.close_tab(self.tabs.currentIndex()));self.action(menu,'次のタブ','Ctrl+Tab',lambda:self.tabs.setCurrentIndex((self.tabs.currentIndex()+1)%self.tabs.count()));self.action(menu,'アドレスバー','Ctrl+L',lambda:self.current().address.setFocus());self.action(menu,'検索欄','Ctrl+F',lambda:self.current().query.setFocus());self.action(menu,'戻る','Alt+Left',lambda:self.current().step(-1));self.action(menu,'進む','Alt+Right',lambda:self.current().step(1));self.action(menu,'上へ','Alt+Up',lambda:self.current().up());self.action(menu,'表示更新','F5',lambda:self.current().refresh());self.action(menu,'DB管理',None,self.manage);self.statusBar().setSizeGripEnabled(False);self.statusBar().showMessage(session.status);self.add_tab(path)
    def create_menu_button(self,parent):
        b=QToolButton(parent);b.setObjectName('fileMenuButton');b.setText('☰');b.setFixedSize(24,24);b.setToolTip('ファイルメニュー・DB管理');b.setAccessibleName('ファイルメニュー');b.setMenu(self.file_menu);b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);return b
    def action(self,menu,name,key,fn):
        a=QAction(name,self);a.triggered.connect(fn)
        if key:
            a.setShortcut(QKeySequence(key));a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        self.addAction(a);menu.addAction(a)
    def current(self):return self.tabs.currentWidget()
    def add_tab(self,path):
        t=BrowserTab(self,path);i=self.tabs.addTab(t,t.title());self.tabs.setCurrentIndex(i)
    def rename(self,t):
        i=self.tabs.indexOf(t)
        if i>=0:self.tabs.setTabText(i,t.title())
    def close_tab(self,i):
        if self.tabs.count()==1:self.close();return
        t=self.tabs.widget(i);t.dispose();self.tabs.removeTab(i);t.deleteLater()
    def manage(self):self.session.show_manager()
    def closeEvent(self,e):
        if len(self.session.windows)==1 and self.session.index.busy:
            if QMessageBox.question(self,'DB更新中','中断・保存して終了しますか？')==QMessageBox.StandardButton.Yes:self.session.index.cancel();self.statusBar().showMessage('保存待ち…');self.session.exit_requested=True
            e.ignore();return
        for i in range(self.tabs.count()):self.tabs.widget(i).dispose()
        self.session.windows.remove(self);e.accept()
        if not self.session.windows:
            if self.session.manager:self.session.manager.close()
            QApplication.instance().quit()

class Session:
    def __init__(self,db):
        self.db=db;self.favorites=Favorites();self.index=IndexController(db);self.windows=[];self.manager=None;self.status='DB更新：待機中';self.exit_requested=False;self.timer=QTimer();self.timer.timeout.connect(self.tick);self.timer.start(100)
    def refresh_places(self):
        for w in self.windows:
            for i in range(w.tabs.count()):w.tabs.widget(i).places.refresh()
    def add_search_folder(self,p,parent):
        if self.index.busy:
            QMessageBox.information(parent,'DB検索対象','DB更新を中断・保存してから追加してください。');return
        try:
            status,existing=self.index.mutate(lambda:add_search_root(self.db,p))
            if status=='added':
                if self.manager:self.manager.refresh()
                QMessageBox.information(parent,'DB検索対象','追加しました。DB管理から更新を開始してください。\n'+p)
            elif status=='disabled':QMessageBox.information(parent,'DB検索対象','既に登録されていますが無効です。既存設定は変更していません。\n'+existing)
            elif status=='covered':QMessageBox.information(parent,'DB検索対象','既存の有効な検索ルートの配下です。重複登録は行いません。\n'+existing)
            else:QMessageBox.information(parent,'DB検索対象','既に登録されています。\n'+existing)
        except Exception as e:QMessageBox.warning(parent,'追加失敗',str(e))
    def pin(self,p,parent):
        try:self.favorites.add(p);self.refresh_places()
        except Exception as e:QMessageBox.warning(parent,'お気に入り',str(e))
    def unpin(self,p,parent):
        try:self.favorites.remove(p);self.refresh_places()
        except Exception as e:QMessageBox.warning(parent,'お気に入り',str(e))
    def new_window(self,path=None):
        w=Window(self,path or str(Path.home()));self.windows.append(w);w.show();return w
    def show_manager(self):
        if self.manager is None:self.manager=Manager(self)
        self.manager.sh…11252 tokens truncated…without a stored body cannot match a body-only filter.
            if mv in ('本文', '画像情報'):
                cl.append("f.content_search!='' AND f.content_search!=X''")
            base='SELECT f.id,f.filename,d.parent_path,d.prefix||f.filename AS full_path,f.modified,f.extension,f.access_state,f.name_search,r.display_name,r.connection_state,f.content_search FROM files f JOIN folders d ON d.id=f.folder_id JOIN search_roots r ON r.id=f.root_id WHERE '+' AND '.join(cl).replace('f.parent_path','d.parent_path')
            order={'関連度':'rank, modified DESC','更新日時':'modified DESC','ファイル名':'name_search','場所':'parent_path COLLATE NOCASE','種類':'extension','一致箇所':'match'}.get(filters.get('sort','関連度'),'rank, modified DESC')
            with self.connect() as c:
                matcher.budget()
                c.execute('PRAGMA temp_store=FILE')
                c.execute('BEGIN')
                c.execute('CREATE TEMP TABLE regex_hits(id,filename,parent_path,full_path,modified,extension,access_state,name_search,path_search,display_name,connection_state,match,rank)')
                batch=[]
                for r in c.execute(base,pa):
                    path_search=None
                    if matcher.matches(r['name_search']):
                        match,rank='ファイル名',0
                    elif mv=='ファイル名':
                        continue
                    else:
                        path_search=norm_text(r['full_path'])
                        if matcher.matches(path_search):
                            match,rank='パス',1
                        elif mv=='パス':
                            continue
                        elif r['content_search'] and matcher.matches(unpack_body(r['content_search'])):
                            match,rank=('画像情報' if r['extension'] in IMAGE_EXT else '本文'),2
                        else:
                            continue
                    if mv!='すべて' and mv!=match:
                        continue
                    if path_search is None:
                        path_search=norm_text(r['full_path'])
                    fields=tuple(r)
                    batch.append(fields[:8]+(path_search,)+fields[8:-1]+(match,rank))
                    if len(batch)>=500:
                        c.executemany('INSERT INTO regex_hits VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',batch);batch.clear()
                if batch:c.executemany('INSERT INTO regex_hits VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',batch)
                matcher.budget()
                total=c.execute('SELECT count(*) FROM regex_hits').fetchone()[0]
                rows=c.execute('SELECT * FROM regex_hits ORDER BY '+order+',id LIMIT ? OFFSET ?',(limit,offset)).fetchall()
                return (rows,total) if with_total else rows
        # All positive terms in a single field means a match in that field.
        def all_in(field,terms):return '('+' AND '.join('instr('+field+',?)>0' for _ in terms)+')' if terms else '0'
        nt=pos or names;pt=pos or paths
        match="CASE WHEN "+all_in('f.name_search',nt)+" THEN 'ファイル名' WHEN "+all_in('f.path_search',pt)+" THEN 'パス' WHEN "+('1' if exact_numeric else all_in('f.content_search',pos))+" THEN CASE WHEN f.extension IN ("+','.join("'"+x+"'" for x in imgs)+") THEN '画像情報' ELSE '本文' END ELSE '複合一致' END"
        if not q.strip():match="'条件一致'";nt=[];pt=[]
        rank=' '.join(pos)
        source=' FROM file_content f JOIN search_roots r ON r.id=f.root_id WHERE '+' AND '.join(cl)
        columns='f.id,f.filename,f.parent_path,f.full_path,f.modified,f.extension,f.access_state,f.name_search,f.path_search,r.display_name,r.connection_state,'+match+' AS match,CASE WHEN f.name_search=? THEN 0 WHEN instr(f.name_search,?)=1 THEN 1 ELSE 2 END AS rank'
        column_args=nt+pt+([] if exact_numeric else pos)+[rank,rank]
        args=column_args+pa
        outer='SELECT * FROM (SELECT '+columns+source+') AS results'
        if mv!='すべて':outer+=' WHERE match=?';args.append(mv)
        order={'関連度':'rank, modified DESC','更新日時':'modified DESC','ファイル名':'name_search','場所':'parent_path COLLATE NOCASE','種類':'extension','一致箇所':'match'}.get(filters.get('sort','関連度'),'rank, modified DESC')
        with self.connect() as c:
            # Materialized search results may be large; allow SQLite to spill to disk.
            c.execute('PRAGMA temp_store=FILE')
            c.create_function('norm',1,norm_text,deterministic=True)
            if cancel:c.set_progress_handler(lambda: int(cancel.is_set()),1000)
            c.execute('BEGIN')
            if extension and not q.strip() and mv=='すべて' and order=='modified DESC':
                # Page by ID and timestamp before expanding paths and the result columns.
                page_sql='WITH page AS MATERIALIZED (SELECT f.id'+source+' ORDER BY f.modified DESC, f.id LIMIT ? OFFSET ?) '
                page_sql+='SELECT '+columns+' FROM page CROSS JOIN file_content f ON f.id=page.id JOIN search_roots r ON r.id=f.root_id ORDER BY f.modified DESC, f.id'
                total=c.execute('SELECT count(*)'+source,pa).fetchone()[0] if with_total else None
                rows=c.execute(page_sql,pa+[limit,offset]+column_args).fetchall()
                return (rows,total) if with_total else rows
            if not with_total:
                return c.execute(outer+' ORDER BY '+order+', id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            if extension and not q.strip() and mv=='すべて':
                # Count and page share a read snapshot and can use the extension index.
                # Broad filters keep one materialized scan instead of reading twice.
                total=c.execute('SELECT count(*)'+source,pa).fetchone()[0]
                rows=c.execute(outer+' ORDER BY '+order+', id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
                return rows,total
            # One evaluation of the search, with a narrow materialized result set.
            # A separate count on the temporary table is cheap even for an empty page.
            c.execute('CREATE TEMP TABLE search_hits AS '+outer,args)
            total=c.execute('SELECT count(*) FROM search_hits').fetchone()[0]
            rows=c.execute('SELECT * FROM search_hits ORDER BY '+order+', id LIMIT ? OFFSET ?',[limit,offset]).fetchall()
            return rows,total
    def diagnostics(self):
        with self.connect() as c:
            files=c.execute('SELECT COUNT(*) FROM files').fetchone()[0];folders=c.execute('SELECT COUNT(*) FROM folders').fetchone()[0];free=c.execute('PRAGMA freelist_count').fetchone()[0]*c.execute('PRAGMA page_size').fetchone()[0];errors=c.execute('SELECT COUNT(*) FROM scan_errors').fetchone()[0];history=c.execute('SELECT * FROM scan_history ORDER BY id DESC LIMIT 1').fetchone()
        sizes={}
        for label,path in [('db',self.path),('wal',Path(str(self.path)+'-wal')),('shm',Path(str(self.path)+'-shm'))]:sizes[label]=path.stat().st_size if path.exists() else 0
        return {'files':files,'folders':folders,'free':free,'errors':errors,'history':history,'sizes':sizes}
    def optimize(self):
        with self.connect() as c:c.execute('DELETE FROM folders WHERE NOT EXISTS (SELECT 1 FROM files WHERE folder_id=folders.id)');c.commit();c.execute('PRAGMA optimize');c.execute('PRAGMA wal_checkpoint(PASSIVE)')
    def compact(self):
        with self.connect() as c:
            if self.fts:c.execute("INSERT INTO file_fts(file_fts) VALUES('optimize')")
            c.commit();c.execute('PRAGMA wal_checkpoint(TRUNCATE)');c.execute('VACUUM');c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
