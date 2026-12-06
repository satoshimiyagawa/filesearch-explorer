"""Read-only database / metadata audit; no file content reads."""
import argparse,csv,os,sqlite3,stat
from filesearch_explorer.security_policy import safe_csv
from pathlib import Path
from collections import Counter
from contextlib import closing
from filesearch_explorer.file_types import eligible, dir_allowed, selected
from filesearch_explorer.scan_policy import dir_reason,validate_dir,placeholder,raw_metadata,within
from filesearch_explorer.FileSearch_v1_9 import EXCLUDED_DIR,norm_path,DB_NAME

def audit(dbpath,root,output):
    counts=Counter(); root=os.path.abspath(root)
    validate_dir(root,root,EXCLUDED_DIR)
    with closing(sqlite3.connect(Path(dbpath).resolve().as_uri()+'?mode=ro',uri=True)) as c,open(output,'x',encoding='utf-8-sig',newline='') as f:
        c.row_factory=sqlite3.Row;registered=list(c.execute('SELECT * FROM search_roots WHERE enabled=1'));policies=[r for r in registered if within(r['root_path'],root)];policy=max(policies,key=lambda r:len(r['root_path']),default=None)
        settings=dict(c.execute('SELECT key,value FROM app_settings'));hidden=settings.get('index_hidden','0')=='1';system=settings.get('index_system','0')=='1'
        w=csv.writer(f);w.writerow(['path','status','detail']);stack=[root]
        def report(p,status,detail=''):
            counts[status]+=1;w.writerow([safe_csv(v) for v in (p,status,detail)])
        while stack:
            p=stack.pop()
            try:
                validate_dir(root,p,EXCLUDED_DIR)
                with os.scandir(p) as it:
                    for e in it:
                        try:
                            st=raw_metadata(e.path,e.stat(follow_symlinks=False))
                            if stat.S_ISLNK(st.st_mode):report(e.path,'除外','リンク');continue
                            if stat.S_ISDIR(st.st_mode):
                                why=dir_reason(e.path,st,EXCLUDED_DIR)
                                if not why and not dir_allowed(e.path,st,hidden,system):why="非表示・システム・保護フォルダ"
                                if why:report(e.path,'除外フォルダ',why)
                                else:stack.append(e.path)
                            elif stat.S_ISREG(st.st_mode):
                                ext=Path(e.name).suffix.lower();low=e.name.lower()
                                if not eligible(e.path,st,dbpath,hidden,system) or (policy is not None and 'index_mode' in policy.keys() and not selected(policy,ext)):counts['対象外ファイル']+=1;continue
                                row=c.execute('SELECT parse_state FROM files WHERE normalized_path=?',(norm_path(e.path),)).fetchone()
                                online=placeholder(st)
                                if online:counts['オンライン専用']+=1
                                if row and any(x in row[0] for x in ('未解析','解析制限','基本情報のみ','解析失敗')):counts['登録済み・本文未解析等']+=1
                                report(e.path,'未登録' if row is None else '登録済み',('オンライン専用 / ' if online else '')+(row[0] if row else ''))
                        except OSError as ex:report(e.path,'確認失敗',str(ex))
            except (OSError,ValueError) as ex:report(p,'確認失敗',str(ex))
    return counts
if __name__=='__main__':
    from datetime import datetime
    p=argparse.ArgumentParser();p.add_argument('folder',nargs='?');p.add_argument('--db',default=Path.cwd()/DB_NAME);p.add_argument('--output',default=None);a=p.parse_args()
    if not a.folder:
        import tkinter as tk
        from tkinter import filedialog
        win=tk.Tk();win.withdraw()
        try:
            a.folder=filedialog.askdirectory(title='登録漏れを確認するフォルダ')
            if a.folder and not Path(a.db).is_file():a.db=filedialog.askopenfilename(title='使用中のFileSearch DBを選択',filetypes=[('SQLite DB','*.db')])
        finally:win.destroy()
        if not a.folder or not a.db:raise SystemExit('キャンセル')
    out=a.output or Path.cwd()/('FileSearch_folder_audit_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.csv')
    print('対象フォルダ:',a.folder,flush=True);print('DB:',a.db,flush=True)
    for key,value in audit(a.db,a.folder,out).items():print(f'{key}: {value:,}')
    print('CSV:',out)
