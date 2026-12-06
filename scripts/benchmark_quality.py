"""Repeatable local synthetic benchmark; never opens an existing user DB."""
import argparse, json, platform, sqlite3, statistics, sys, tempfile, threading, time, zipfile
from pathlib import Path
from filesearch_explorer.FileSearch_v1_9 import Database, folder_id, norm_path, pack_body
from filesearch_explorer.registration import run_scan

def measure(count, samples, documents):
    with tempfile.TemporaryDirectory(prefix='filesearch-bench-') as td:
        base=Path(td); root=base/'synthetic'; root.mkdir(); db=Database(base/'bench.db');db.add_root(str(root));db.set({'compress_body':'1'})
        start=time.perf_counter()
        with db.connect() as c:
            fid=folder_id(c,str(root),str(root/'sample.txt'),'sample.txt')
            def rows():
                for i in range(count):
                    n=f'file_{i:07d}.txt'; body=('測量機 評価結果 704 ' if i%10==0 else '通常の評価資料 ')+' synthetic benchmark '*20
                    yield (n,fid,norm_path(root/n),'.txt',n,pack_body(body,True))
            c.executemany('INSERT INTO files(root_id,filename,folder_id,normalized_path,extension,name_search,content_search) VALUES(1,?,?,?,?,?,?)',rows())
        seed=time.perf_counter()-start
        results={}
        for name,query,filters,expected in [('trigram','704',{},sum(i%10==0 or '704' in str(root/f'file_{i:07d}.txt') for i in range(count))),('japanese','測量機',{},(count+9)//10),('short','測',{},(count+9)//10),('broad','評価',{},count),('regex',r'file_\d{7}\.txt$',{'regex':True},count)]:
            times=[]
            for _ in range(samples):
                start=time.perf_counter(); found,total=db.search(query,200,filters=filters,with_total=True);times.append(time.perf_counter()-start)
                if total!=expected or len(found)!=min(expected,200):raise RuntimeError(f'{name}: incorrect result {total}, expected {expected}')
            results[name]={'hits':expected,'median_ms':round(statistics.median(times)*1000,3),'max_ms':round(max(times)*1000,3)}
        dbsize=db.path.stat().st_size
        with db.connect() as c:c.execute("INSERT INTO file_fts(file_fts,rank) VALUES('integrity-check',1)")
        # Actual file registration with isolated OOXML parsing, separate DB.
        docs=base/'documents';docs.mkdir(); db2=Database(base/'registration.db');db2.add_root(str(docs))
        for i in range(documents):
            with zipfile.ZipFile(docs/f'{i:04d}.docx','w') as z:z.writestr('word/document.xml','<doc>synthetic registration 704</doc>')
        start=time.perf_counter();run_scan(db2,threading.Event(),threading.Event(),lambda _:None,minutes=0,mbps=0);elapsed=time.perf_counter()-start
        hits=db2.search('704',with_total=True)[1]
        if hits!=documents:raise RuntimeError(f'registration mismatch: {hits}/{documents}')
        return {'platform':platform.platform(),'python':sys.version.split()[0],'sqlite':sqlite3.sqlite_version,'synthetic_rows':count,'samples':samples,'seed_seconds':round(seed,3),'db_bytes':dbsize,'search':results,'isolated_ooxml':{'files':documents,'seconds':round(elapsed,3),'files_per_second':round(documents/elapsed,2)},'integrity':db.integrity()}

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rows',type=int,default=25000);p.add_argument('--samples',type=int,default=5);p.add_argument('--documents',type=int,default=20);a=p.parse_args()
    if not 1<=a.rows<=1000000 or not 1<=a.samples<=20 or not 1<=a.documents<=1000:p.error('out of supported range')
    print(json.dumps(measure(a.rows,a.samples,a.documents),indent=2,ensure_ascii=False))
