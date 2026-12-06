"""Read-only, local audit and benchmark. No file names, paths or document text printed."""
import sqlite3, sys, time, statistics, argparse
from pathlib import Path
from contextlib import contextmanager
from filesearch_explorer.FileSearch_v1_9 import Database,DB_NAME,norm_text,unpack_body,IMAGE_EXT
class ReadOnlyDB(Database):
 def __init__(self,path):
  self.path=Path(path).resolve()
  with self.connect() as c:self.fts=bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='file_fts'").fetchone())
 @contextmanager
 def connect(self):
  c=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=30);c.row_factory=sqlite3.Row;c.create_function('norm',1,norm_text,deterministic=True);c.create_function('unpack_body',1,unpack_body,deterministic=True)
  try:yield c
  finally:c.close()
def audit(path):
 db=ReadOnlyDB(path)
 with db.connect() as c:
  cols={r[1] for r in c.execute('PRAGMA table_info(files)')};names=[r[0] for r in c.execute('SELECT name FROM sqlite_master')];keys=[r[0] for r in c.execute('SELECT key FROM app_settings')] if 'app_settings' in names else []
  suspicious=lambda x:any(t in x.lower() for t in ('ocr','tesseract','easyocr','paddleocr'))
  print('DB bytes:',db.path.stat().st_size,' / rows:',c.execute('SELECT count(*) FROM files').fetchone()[0]);print('OCR-related schema/settings names:',sum(map(suspicious,names+list(cols)+keys)))
  if 'parse_state' in cols:
   print('Rows with OCR-related parse state:',c.execute("SELECT count(*) FROM files WHERE lower(parse_state) LIKE '%ocr%' OR lower(parse_state) LIKE '%tesseract%'").fetchone()[0])
  if {'extension','content_search','parse_state'}<=cols:
   imgs=sorted(IMAGE_EXT);marks=','.join('?'*len(imgs));print('Image rows with stored text:',c.execute(f"SELECT count(*) FROM files WHERE extension IN ({marks}) AND length(content_search)>0",imgs).fetchone()[0]);print('Image rows with stored text and non-metadata state:',c.execute(f"SELECT count(*) FROM files WHERE extension IN ({marks}) AND length(content_search)>0 AND (parse_state IS NULL OR parse_state NOT LIKE 'メタデータ解析済み%')",imgs).fetchone()[0])
  print('Note: counts are clues, not proof of text provenance.')
 return db,'folder_id' in cols
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('database',nargs='?',default=Path.cwd()/DB_NAME);parser.add_argument('--benchmark',action='store_true');a=parser.parse_args();db,new=audit(a.database)
 if a.benchmark:
  if not new:sys.exit('Benchmark requires v1.9 database. Audit works on v1.8 as well.')
  print('Enter search terms locally; empty line exits. Three repetitions, count + first 200 rows.')
  while True:
   q=input('Search: ').strip()
   if not q:break
   ts=[]
   for _ in range(3):
    start=time.perf_counter();rows,total=db.search(q,200,with_total=True);ts.append(time.perf_counter()-start)
   print(f'Matches: {total:,} | first {ts[0]:.3f}s | median {statistics.median(ts):.3f}s | max {max(ts):.3f}s')
