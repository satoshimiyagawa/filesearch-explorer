"""Offline migration; original remains untouched."""
import sqlite3, sys, os, argparse
from pathlib import Path
from FileSearch_v1_9 import Database, DB_NAME, folder_id, pack_body, IMAGE_EXT, read_image, norm_text, is_cloud_placeholder

def migrate(src,dst,compress=False,refresh_images=False):
    src=Path(src).resolve();dst=Path(dst).resolve();tmp=dst.with_name(dst.name+'.migrating')
    if not src.is_file():raise FileNotFoundError(src)
    if dst.exists() or tmp.exists():raise FileExistsError(dst if dst.exists() else tmp)
    old=sqlite3.connect(src.as_uri()+'?mode=ro',uri=True);old.row_factory=sqlite3.Row
    try:
        old.execute('BEGIN');db=Database(tmp)
        with db.connect() as c:
            for table in ('search_roots','app_settings','scan_errors','scan_history'):
                oldcols={r[1] for r in old.execute(f'PRAGMA table_info({table})')};cols=[r[1] for r in c.execute(f'PRAGMA table_info({table})') if r[1] in oldcols]
                if cols:c.executemany(f'INSERT INTO {table} ({",".join(cols)}) VALUES ({",".join("?" for _ in cols)})',old.execute(f'SELECT {",".join(cols)} FROM {table}'))
            c.execute("INSERT INTO app_settings VALUES('compress_body',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('1' if compress else '0',))
            cols=[r[1] for r in c.execute('PRAGMA table_info(files)')];src_cols=[x for x in cols if x!='folder_id']+['parent_path','full_path'];n=0;refreshed=skipped=0;cur=old.execute('SELECT '+','.join(src_cols)+' FROM files');cache={}
            for r in cur:
                d=dict(r);key=(d['parent_path'],d['full_path'][:-len(d['filename'])]);fid=cache.get(key)
                if fid is None:
                    fid=folder_id(c,d['parent_path'],d['full_path'],d['filename']);cache[key]=fid
                    if len(cache)>10000:cache.clear()
                d['folder_id']=fid
                if refresh_images and d['extension'] in IMAGE_EXT:
                    try:
                        if not Path(d['full_path']).is_file() or is_cloud_placeholder(d['full_path']):raise OSError('Unavailable')
                        text,state=read_image(d['full_path'])
                        if state!='メタデータ解析済み':raise ValueError(state)
                        d['content_search']=norm_text(text);d['parse_state']=state;refreshed+=1
                    except Exception:skipped+=1
                d['content_search']=pack_body(d['content_search'],compress)
                c.execute('INSERT INTO files ('+','.join(cols)+') VALUES ('+','.join('?'*len(cols))+')',[d[x] for x in cols]);n+=1
                if n%1000==0:c.commit();print(f'Migrated: {n:,}',flush=True)
            if n!=old.execute('SELECT count(*) FROM files').fetchone()[0]:raise RuntimeError('Count mismatch')
            if db.fts:c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
            c.commit()
            if c.execute('PRAGMA quick_check').fetchone()[0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchone():raise RuntimeError('Integrity error')
            c.execute('PRAGMA wal_checkpoint(TRUNCATE)');c.execute('PRAGMA journal_mode=DELETE')
        if refresh_images:print(f'Images refreshed: {refreshed:,}; retained (unavailable or failed): {skipped:,}')
        if dst.exists():raise FileExistsError(dst)
        os.rename(tmp,dst);print(f'Complete: {src.stat().st_size/1048576:.1f} MB -> {dst.stat().st_size/1048576:.1f} MB')
    finally:old.close()
if __name__=='__main__':
    root=Path(__file__).resolve().parent;parser=argparse.ArgumentParser();parser.add_argument('source',nargs='?',default=root/'FileSearch_v1_8.db');parser.add_argument('destination',nargs='?',default=root/DB_NAME);parser.add_argument('--compress',action='store_true');parser.add_argument('--refresh-images',action='store_true');a=parser.parse_args();migrate(a.source,a.destination,a.compress,a.refresh_images)
