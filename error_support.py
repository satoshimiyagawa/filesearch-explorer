"""Bounded diagnostics; no dependency on the database for fatal logging."""
import errno, logging, logging.handlers, os, shutil, sqlite3, threading, tempfile, time
from pathlib import Path
from datetime import datetime

LOCAL = threading.local()
MAX_ERRORS = 10000
RESERVE = 128 * 1024**2
class ParseError(ValueError): pass
class ResourceError(RuntimeError): pass
class ParseLimit(ParseError): pass
class ScanCancelled(Exception): pass

def context(**kw):
    LOCAL.info = dict(kw)

def describe(exc):
    import re
    return re.sub(r'<[^<>]* object at 0x[0-9a-fA-F]+>', '<stream>', f'{type(exc).__name__}: {exc}')[:4000]

def local_failure(exc):
    if isinstance(exc, OSError):
        return exc.errno not in {errno.ENOSPC, errno.ENOMEM, errno.EROFS, errno.EMFILE, errno.ENFILE} and getattr(exc,'winerror',None) not in {112,39,8,14}
    return isinstance(exc, (ParseError, UnicodeError, ValueError, OverflowError))

def check_space(path, extra=0):
    free=shutil.disk_usage(Path(path).parent).free
    if free < RESERVE+extra:
        raise ResourceError(f'DB保存先の空き容量不足（空き {free/1048576:.0f} MB、必要目安 {(RESERVE+extra)/1048576:.0f} MB）')

def begin_batch(c):
    if c.in_transaction:return
    # Only retry before any writes. Never replay a partially applied transaction.
    c.execute('PRAGMA busy_timeout=2000')
    try:
        for i in range(3):
            try:c.execute('BEGIN IMMEDIATE');return
            except sqlite3.OperationalError as ex:
                if getattr(ex,'sqlite_errorcode',0)&255 not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED) or i==2:raise
                time.sleep(.25*(i+1))
    finally:c.execute('PRAGMA busy_timeout=30000')

def record_error(c,rid,path,exc):
    c.execute('INSERT INTO scan_errors(root_id,file_path,error_text,occurred_at) VALUES(?,?,?,?)',(rid,path,describe(exc),datetime.now().isoformat(timespec='seconds')))

def prune_errors(c):
    c.execute('DELETE FROM scan_errors WHERE id <= (SELECT id FROM scan_errors ORDER BY id DESC LIMIT 1 OFFSET ?)',(MAX_ERRORS,))

def fatal_log(dbpath,exc):
    logger=logging.Logger('filesearch.fatal')
    for directory in (Path(dbpath).parent, Path(os.environ.get('LOCALAPPDATA',tempfile.gettempdir()))/'FileSearch'):
        handler=None
        try:
            directory.mkdir(parents=True,exist_ok=True)
            path=directory/'FileSearch_errors.log'
            handler=logging.handlers.RotatingFileHandler(path,maxBytes=2*1024**2,backupCount=3,encoding='utf-8',errors='backslashreplace')
            # logging normally swallows I/O errors; force them to propagate to fallback.
            def fail(record):raise OSError('ログ書き込み失敗')
            handler.handleError=fail
            handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
            logger.addHandler(handler)
            logger.error('DB=%s context=%r error=%s',dbpath,getattr(LOCAL,'info',{}),describe(exc),exc_info=(type(exc),exc,exc.__traceback__))
            handler.flush();return str(path)
        except Exception:pass
        finally:
            if handler:logger.removeHandler(handler);handler.close()
    return None

def friendly(exc):
    s=str(exc).lower()
    if isinstance(exc,ResourceError) or 'disk is full' in s:return 'DB保存先の空き容量を確認してください。'
    if 'locked' in s or 'busy' in s:return '他のFileSearchを閉じてから再実行してください。'
    if isinstance(exc,MemoryError):return 'メモリ不足です。ほかのアプリを閉じ、解析上限を下げてください。'
    if 'malformed' in s or 'corrupt' in s:return 'DB破損の疑いがあります。更新を再開する前に整合性を確認してください。'
    return '確定済みデータは保持されます。原因を確認してから再実行してください。'
