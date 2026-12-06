"""Synthetic metadata-only benchmark; no real files, DBs or network access."""
import argparse,json,sqlite3,platform,sys,tempfile,time,statistics
from pathlib import Path
from filesearch_explorer.FileSearch_v1_9 import Database,folder_id,norm_path,norm_text

EXTS=('.step','.dll','.exe','.zip','.mp4','.mp3','.py','.xlsx','.pdf','.unknown','')
def measure(count,samples):
    with tempfile.TemporaryDirectory(prefix='fs-all-files-') as td:
        p=Path(td);root=p/'synthetic';root.mkdir();db=Database(p/'index.db');db.add_root(str(root));start=time.perf_counter()
        with db.connect() as c:
            folders=[folder_id(c,str(root/f'project_{i:03d}'),str(root/f'project_{i:03d}'/'fixture'),'fixture') for i in range(100)]
            def rows():
                for i in range(count):
                    ext=EXTS[i%len(EXTS)];n=f'sample_{i:07d}{ext}';parent=root/f'project_{i%100:03d}'
                    yield (n,folders[i%100],norm_path(parent/n),ext,1,1024,norm_text(n),'基本情報のみ：登録設定')
            c.executemany('INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,modified,size,name_search,parse_state) VALUES(1,?,?,?,?,?,?,?,?)',rows())
        elapsed=time.perf_counter()-start
        with db.connect() as c:c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        results={}
        for name,q,f,expected in [('CAD filename','sample',{'type':'CAD・CAM'},(count+10)//11),('DLL extension','',{'extension':'dll'},(count+9)//11),('unknown and extensionless','',{'type':'その他'},sum(i%11 in (9,10) for i in range(count))),('exact name','sample_0000010',{},1)]:
            times=[]
            for _ in range(samples):
                t=time.perf_counter();rows,total=db.search(q,200,filters=f,with_total=True);times.append(time.perf_counter()-t)
                assert total==expected,(name,total,expected)
            results[name]={'hits':expected,'median_ms':round(statistics.median(times)*1000,2),'max_ms':round(max(times)*1000,2)}
        return {'platform':platform.system(),'python':sys.version.split()[0],'sqlite':sqlite3.sqlite_version,'rows':count,'db_bytes':db.path.stat().st_size,'seed_seconds':round(elapsed,3),'search':results,'integrity':db.integrity()}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rows',type=int,default=100000);p.add_argument('--samples',type=int,default=3);a=p.parse_args()
    if not 11<=a.rows<=1000000 or not 1<=a.samples<=10:p.error('rows 11..1000000, samples 1..10')
    print(json.dumps(measure(a.rows,a.samples),indent=2,ensure_ascii=False))
