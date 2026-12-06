"""Database-only administration for the read-only browser."""
import csv, os, tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QStandardItem,QStandardItemModel,QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QTableView,QAbstractItemView,QLabel,QPushButton,QComboBox,QMenu,QFileDialog,QMessageBox,QInputDialog,QSpinBox,QCheckBox,QDialogButtonBox,QTabWidget,QWidget)
from .drive_policy import LABELS,effective_rate
from .registration import MODES,mode_status
from .file_types import GROUPS, PARSE_GROUPS, options

SCAN_FIELDS=[('scan_mbps','速度 MB/s（0=無制限）',2,1000),('scan_minutes','個別時間 分（0=無制限）',60,1440),('scan_maxfiles','個別件数（0=無制限）',0,10000000)]
for m,d in [('delta',15),('exist',5),('discover',40)]:
    SCAN_FIELDS.extend([('scan_'+m+'_minutes',MODES[m]+' 分（0=スキップ）',d,1440),('scan_'+m+'_maxfiles',MODES[m]+' 件数（0=無制限）',0,10000000)])
DETAIL_FIELDS=[('max_content_mb','本文解析上限 MB',100,1000),('max_content_chars','本文文字数上限（0=無制限）',0,100000000)]

from .security_policy import safe_csv

def table(parent):
    t=QTableView(parent);t.setAlternatingRowColors(True);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);return t

def populate(t,headers,rows):
    old=t.model();m=QStandardItemModel(t);m.setHorizontalHeaderLabels(headers)
    for row in rows:m.appendRow([QStandardItem(str(v if v is not None else '未記録')) for v in row])
    t.setModel(m)
    if old:old.deleteLater()
    return m

def btn(lay,text,fn):
    b=QPushButton(text);b.clicked.connect(fn);lay.addWidget(b);return b

class Manager(QDialog):
    def __init__(self,session):
        super().__init__();self.session=session;self.db=session.db;self.index=session.index;self.setWindowTitle('DB管理');self.resize(1060,510);lay=QVBoxLayout(self);self.status=QLabel();self.status.setTextFormat(Qt.TextFormat.PlainText);lay.addWidget(self.status);self.tabs=QTabWidget();lay.addWidget(self.tabs);self.locked=[]
        page=QWidget();v=QVBoxLayout(page);self.tabs.addTab(page,'対象フォルダ');self.roots=table(page);v.addWidget(self.roots);self.roots.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.roots.customContextMenuRequested.connect(self.root_menu);r=QHBoxLayout();v.addLayout(r)
        for label,fn in [('追加',self.add_root),('有効 / 無効',self.toggle),('個別速度',self.speed),('登録モード',self.root_policy),('再走査',self.rescan),('DBから削除',self.delete)]:self.locked.append(btn(r,label,fn))
        btn(r,'再表示',self.refresh);r.addStretch();self.detail_cols=QCheckBox('詳細列');self.detail_cols.toggled.connect(self.show_columns);r.addWidget(self.detail_cols);self.root_info=QLabel();self.root_info.setTextFormat(Qt.TextFormat.PlainText);self.root_info.setWordWrap(True);v.addWidget(self.root_info)
        page=QWidget();v=QVBoxLayout(page);self.tabs.addTab(page,'DB更新');self.mode=QComboBox();self.mode.addItems(list(MODES.values()));self.mode.setCurrentText(MODES['auto']);v.addWidget(self.mode);self.locked.append(self.mode);r=QHBoxLayout();v.addLayout(r);self.locked.append(btn(r,'更新開始',lambda:self.start(next(k for k,v in MODES.items() if v==self.mode.currentText()))));self.pause_btn=btn(r,'一時停止',self.pause);self.stop_btn=btn(r,'中断・保存',self.index.cancel);self.summary=QLabel();self.summary.setTextFormat(Qt.TextFormat.PlainText);self.summary.setWordWrap(True);v.addWidget(self.summary);v.addStretch()
        page=QWidget();v=QVBoxLayout(page);self.tabs.addTab(page,'設定・保守')
        for label,fn in [('登録制限設定',lambda:self.settings(False)),('全ファイル・本文解析設定',self.index_options),('ファイル分類・本文容量集計',self.type_summary),('本文解析・圧縮・バックアップ設定',lambda:self.settings(True)),('診断・整合性確認',lambda:self.start('diagnostics')),('DB圧縮',self.compact),('手動バックアップ',lambda:self.start('backup')),('エラー履歴・再処理',lambda:self.history(False)),('走査除外履歴',lambda:self.history(True)),('解析状態集計',self.parse_summary),('重大エラーログ',self.logs)]:self.locked.append(btn(v,label,fn))
        location=QLabel('DB保存先：'+str(self.db.path));location.setTextFormat(Qt.TextFormat.PlainText);location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);location.setWordWrap(True);v.addWidget(location)
        v.addStretch();self.refresh();self.tick()
    def start(self,mode):
        if not self.index.start(mode):return
        self.session.status='DB処理：準備中';self.tick()
    def selected(self):
        rows=self.roots.selectionModel().selectedRows() if self.roots.selectionModel() else []
        if rows:return self.records[rows[0].row()]
        return None
    def refresh(self):
        old=self.selected() if hasattr(self,'records') else None;self.records=list(self.db.roots())
        with self.db.connect() as c:activity={(a['root_id'],a['mode']):dict(a) for a in c.execute('SELECT * FROM root_activity')}
        rows=[]
        for r in self.records:
            a=[activity.get((r['id'],m),{}) for m in ('discover','delta','exist')];rate=effective_rate(r['root_type'],r['speed_mode'],self.db.geti('scan_mbps',2),self.db.get('scan_auto_local','1')=='1')
            rows.append(['有効' if r['enabled'] else '無効',r['display_name'],r['root_path'],r['root_type'],r['connection_state'],'配下含む' if r['include_subfolders'] else '直下',max((x.get('last_processed') or '' for x in a),default='') or '未記録',*(x.get('last_completed') for x in a),'無制限' if rate==0 else str(rate)+' MB/s',LABELS.get(r['speed_mode'],r['speed_mode']),{'full':'全ファイル＋本文','metadata':'基本情報のみ','selected':'指定分類'}[r['index_mode']]])
        populate(self.roots,['状態','名前','パス','種別','接続','範囲','最終処理','新規完了','差分完了','存在完了','速度','速度設定','登録モード'],rows);self.roots.setColumnWidth(2,320);self.root_rows=rows;self.roots.selectionModel().selectionChanged.connect(self.show_root_info);self.show_columns();self.show_root_info()
        if old:
            for i,r in enumerate(self.records):
                if r['id']==old['id']:self.roots.selectRow(i);break
        self.summary.setText(mode_status(self.db)+f"\n速度：{self.db.geti('scan_mbps',2)} MB/s / 個別：{self.db.geti('scan_minutes',60)}分")
    def show_columns(self,*args):
        for i in (2,5,7,8,9,11):self.roots.setColumnHidden(i,not self.detail_cols.isChecked())
    def show_root_info(self,*args):
        sel=self.roots.selectionModel().selectedRows()
        if not sel:self.root_info.setText('対象フォルダを選択すると詳細を表示します。');return
        r=self.root_rows[sel[0].row()];self.root_info.setText(f'{r[2]}\n新規：{r[7] or "未記録"} / 差分：{r[8] or "未記録"} / 存在：{r[9] or "未記録"} / 速度設定：{r[11]} / 登録：{r[12]}')
    def tick(self):
        busy=self.index.busy;self.status.setText(self.session.status)
        for b in self.locked:b.setEnabled(not busy)
        pausable=busy and self.index.mode not in ('compact','backup','diagnostics') and not (isinstance(self.index.mode,tuple) and self.index.mode[0] in ('delete_root','retry'));self.pause_btn.setEnabled(pausable);self.stop_btn.setEnabled(busy and self.index.mode not in ('compact','backup','diagnostics') and not (isinstance(self.index.mode,tuple) and self.index.mode[0]=='delete_root')); self.pause_btn.setText('再開' if self.index.pause.is_set() else '一時停止')
    def pause(self):
        if self.index.busy:
            if self.index.pause.is_set():self.index.pause.clear()
            else:self.index.pause.set()
    def add_root(self):
        p=QFileDialog.getExistingDirectory(self,'対象フォルダ追加')
        if p:self.session.add_search_folder(p,self)
    def mutate(self,fn):
        try:self.index.mutate(fn);self.refresh();self.refresh_searches()
        except Exception as e:QMessageBox.warning(self,'DB管理',str(e))
    def refresh_searches(self):
        for w in self.session.windows:
            for i in range(w.tabs.count()):
                t=w.tabs.widget(i)
                if t.active:t.page=0;t.run_search()
    def root_menu(self,pos):
        ix=self.roots.indexAt(pos)
        if not ix.isValid():return
        self.roots.selectRow(ix.row());m=QMenu(self)
        for label,fn in [('有効 / 無効',self.toggle),('個別速度',self.speed),('登録モード',self.root_policy),('指定フォルダ再走査',self.rescan),('DB登録情報から削除',self.delete)]:m.addAction(label,fn).setEnabled(not self.index.busy)
        m.exec(self.roots.viewport().mapToGlobal(pos))
    def toggle(self):
        r=self.selected()
        if r:self.mutate(lambda:self.db.toggle(r['id']))
    def delete(self):
        r=self.selected()
        if r and QMessageBox.question(self,'DB登録情報の削除','次のルートの登録情報・索引を削除します。原本は一切削除しません。\n'+r['root_path'],QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:self.start(('delete_root',r['id']))
    def speed(self):
        r=self.selected()
        if not r:return
        labels=list(LABELS.values());v,ok=QInputDialog.getItem(self,'個別速度',r['root_path'],labels,labels.index(LABELS.get(r['speed_mode'],LABELS['auto'])),False)
        if not ok:return
        mode=next(k for k,x in LABELS.items() if x==v)
        if mode=='unlimited' and QMessageBox.question(self,'速度制限','ネットワークでも無制限にしますか？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.mutate(lambda:self.db.set_root_speed(r['id'],mode))
    def root_policy(self):
        r=self.selected()
        if not r:return
        d=QDialog(self);d.setWindowTitle('フォルダ別登録モード');f=QFormLayout(d);mode=QComboBox()
        labels=['全ファイル＋対応本文','全ファイル・基本情報のみ','指定分類のみ（対応本文）'];keys=['full','metadata','selected'];mode.addItems(labels);mode.setCurrentIndex(keys.index(r['index_mode']));f.addRow('登録モード',mode)
        box=QWidget();layout=QVBoxLayout(box);checks={}
        from PySide6.QtWidgets import QGridLayout
        grid=QGridLayout();layout.addLayout(grid)
        for i,name in enumerate([*GROUPS,'その他']):
            w=QCheckBox(name);w.setChecked(name in r['index_groups'].split(',') if r['index_mode']=='selected' else True);grid.addWidget(w,i//3,i%3);checks[name]=w
        f.addRow(box);box.setEnabled(mode.currentIndex()==2);mode.currentIndexChanged.connect(lambda i:box.setEnabled(i==2))
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);b.accepted.connect(d.accept);b.rejected.connect(d.reject);f.addRow(b)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        if QMessageBox.question(self,'登録設定','対象外分類のDB登録情報、無効化した本文を削除します（原本は変更しません）。再有効化後は新規登録・差分更新が必要です。旧バックアップには情報が残ります。変更しますか？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.mutate(lambda:self.db.set_root_mode(r['id'],keys[mode.currentIndex()],[k for k,w in checks.items() if w.isChecked()]))
    def index_options(self):
        hidden,system,groups=options(self.db);d=QDialog(self);d.setWindowTitle('全ファイル・本文解析設定');f=QFormLayout(d)
        h=QCheckBox('隠しファイル・フォルダを新規登録');h.setChecked(hidden);f.addRow(h)
        s=QCheckBox('システム属性のファイル・フォルダを新規登録');s.setChecked(system);f.addRow(s)
        checks={}
        for name in PARSE_GROUPS:
            w=QCheckBox(name);w.setChecked(name in groups);f.addRow(w);checks[name]=w
        note=QLabel('本文解析を無効にしても名前・パスは検索できます。機密ファイルの本文は除外しますが、秘密情報の完全検出ではありません。');note.setWordWrap(True);f.addRow(note)
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);b.accepted.connect(d.accept);b.rejected.connect(d.reject);f.addRow(b)
        if d.exec()==QDialog.DialogCode.Accepted and QMessageBox.question(self,'登録設定','無効化した本文を現在のDBから削除します。古いバックアップには残ります。隠し・システムの変更は新規登録に適用され、以前の登録情報は自動削除しません。変更しますか？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.mutate(lambda:self.db.set_index_options(h.isChecked(),s.isChecked(),[k for k,w in checks.items() if w.isChecked()]))
    def type_summary(self):
        data=self.db.type_summary();size=self.db.path.stat().st_size/1048576
        QMessageBox.information(self,'ファイル分類集計',f'DB本体：{size:.1f} MiB（WAL・バックアップ別）\n分類 / 件数 / 保存本文容量（索引別）\n'+'\n'.join(f'{k}：{n:,}件 / {b/1048576:.2f} MiB' for k,(n,b) in sorted(data.items())))
    def rescan(self):
        r=self.selected()
        if not r or not r['enabled']:return
        p=QFileDialog.getExistingDirectory(self,'再走査する配下フォルダ',r['root_path'])
        if p:self.start(('rescan',r['id'],p))
    def settings(self,detail):
        d=QDialog(self);d.setWindowTitle('本文・保存設定' if detail else '登録制限設定');f=QFormLayout(d);fields={};checks={}
        for key,label,default,upper in DETAIL_FIELDS if detail else SCAN_FIELDS:
            w=QSpinBox();w.setRange(10 if key=='max_content_mb' else 0,upper);w.setValue(self.db.geti(key,default));f.addRow(label,w);fields[key]=w
        for key,label in ([('compress_body','本文を圧縮する'),('auto_backup','更新前にDBをバックアップ')] if detail else [('scan_auto_local','ローカルを自動で無制限にする')]):
            w=QCheckBox(label);w.setChecked(self.db.get(key,'1')=='1');f.addRow(w);checks[key]=w
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);b.accepted.connect(d.accept);b.rejected.connect(d.reject);f.addRow(b)
        if d.exec()==QDialog.DialogCode.Accepted:self.mutate(lambda:self.db.set({**{k:str(w.value()) for k,w in fields.items()},**{k:str(int(w.isChecked())) for k,w in checks.items()}}))
    def compact(self):
        if QMessageBox.question(self,'DB圧縮','十分な空き容量が必要です。DBを圧縮しますか？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:self.start('compact')
    def diagnostics(self,data,integrity):
        QMessageBox.information(self,'DB診断',f"整合性：{integrity}\n登録：{data['files']:,}件 / フォルダ：{data['folders']:,}件\nエラー：{data['errors']:,}件\n再利用領域：{data['free']/1048576:.1f} MB\nFTS5：{self.db.fts}\n"+'\n'.join(f'{k}：{v/1048576:.1f} MB' for k,v in data['sizes'].items())+'\n直近更新：'+str(dict(data['history']) if data['history'] else 'なし'))
    def parse_summary(self):
        with self.db.connect() as c:rows=c.execute('SELECT parse_state,count(*) FROM files GROUP BY parse_state ORDER BY count(*) DESC').fetchall()
        QMessageBox.information(self,'解析状態集計','\n'.join(f'{r[0]}：{r[1]:,}件' for r in rows) or '該当なし')
    def logs(self):
        paths=[self.db.path.parent/'FileSearch_errors.log',Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'FileSearch'/'FileSearch_errors.log'];found=[p for p in paths if p.exists()]
        if not found:QMessageBox.information(self,'重大エラー','ログなし')
        for p in found:QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def history(self,skips):
        d=QDialog(self);d.resize(940,450);d.setWindowTitle('走査除外履歴' if skips else 'エラー履歴');v=QVBoxLayout(d);t=table(d);v.addWidget(t)
        if skips:
            with self.db.connect() as c:records=c.execute('SELECT * FROM scan_skips ORDER BY last_seen DESC').fetchall()
            keys=['last_seen','root_id','path','reason'];headers=['日時','ルートID','パス','理由']
        else:records=self.db.errors();keys=['occurred_at','root_name','file_path','error_text'];headers=['日時','ルート','パス','エラー']
        populate(t,headers,([r[k] for k in keys] for r in records));t.setColumnWidth(2,400);t.setColumnWidth(3,350);v.addWidget(QLabel(f'表示：{len(records):,}件'+('' if skips else f' / 保存済み：{self.db.error_count():,}件（最新300件表示）')));rbar=QHBoxLayout();v.addLayout(rbar)
        def export():
            dest,_=QFileDialog.getSaveFileName(d,'CSV出力','FileSearch_scan_skips.csv' if skips else 'FileSearch_errors.csv','CSV (*.csv)')
            if not dest:return
            if not dest.lower().endswith('.csv'):dest+='.csv'
            try:
                with self.db.connect() as c,open(dest,'w',encoding='utf-8-sig',newline='') as out:
                    rows=records if skips else c.execute("SELECT e.*,coalesce(r.display_name,'削除済みルート') root_name FROM scan_errors e LEFT JOIN search_roots r ON r.id=e.root_id ORDER BY e.id DESC")
                    w=csv.writer(out);w.writerow(headers);w.writerows([safe_csv(r[k]) for k in keys] for r in rows)
            except Exception as e:QMessageBox.warning(d,'CSV',str(e))
        btn(rbar,'CSV出力',export)
        def detail():
            selected=t.selectionModel().selectedRows()
            if selected:QMessageBox.information(d,'詳細','\n\n'.join(str(records[selected[0].row()][k]) for k in keys))
        btn(rbar,'詳細',detail);t.doubleClicked.connect(lambda _:detail())
        def retry(all_rows=False):
            if self.index.busy:return
            if all_rows:mode='retry_history'
            else:
                selected=t.selectionModel().selectedRows()
                if not selected:return
                r=records[selected[0].row()];p=r['file_path']
                if not p or not r['root_id']:return
                mode=('retry',r['root_id'],p)
            if QMessageBox.question(d,'再処理','再処理を開始しますか？')==QMessageBox.StandardButton.Yes:d.accept();self.start(mode)
        if not skips:btn(rbar,'選択ファイル再処理',lambda:retry());btn(rbar,'過去エラー一括再登録',lambda:retry(True))
        btn(rbar,'閉じる',d.accept);d.exec()
