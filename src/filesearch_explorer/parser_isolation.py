"""One disposable, bounded parser process per complex file. No DB access in worker.
This is resource containment, NOT an OS security sandbox.
"""
import ctypes, json, multiprocessing as mp, os, queue, threading, time
from .error_support import ParseError, ResourceError, ScanCancelled

MEMORY_BYTES = 1024**3
MAX_REPLY = 64*1024**2
BASE_TIMEOUT = 120


def _windows_job(pid):
    from ctypes import wintypes as w
    class Basic(ctypes.Structure):
        _fields_=[('PerProcessUserTimeLimit',ctypes.c_longlong),('PerJobUserTimeLimit',ctypes.c_longlong),('LimitFlags',w.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),('ActiveProcessLimit',w.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',w.DWORD),('SchedulingClass',w.DWORD)]
    class Io(ctypes.Structure):
        _fields_=[(n,ctypes.c_ulonglong) for n in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
    class Extended(ctypes.Structure):
        _fields_=[('BasicLimitInformation',Basic),('IoInfo',Io),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateJobObjectW.argtypes=[ctypes.c_void_p,w.LPCWSTR];k.CreateJobObjectW.restype=w.HANDLE
    k.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD];k.SetInformationJobObject.restype=w.BOOL
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];k.AssignProcessToJobObject.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    job=k.CreateJobObjectW(None,None)
    if not job:raise ctypes.WinError(ctypes.get_last_error())
    try:
        limits=Extended();limits.BasicLimitInformation.LimitFlags=0x100|0x2000|0x8 # process memory, kill on close, active process count
        limits.BasicLimitInformation.ActiveProcessLimit=1;limits.ProcessMemoryLimit=MEMORY_BYTES
        if not k.SetInformationJobObject(job,9,ctypes.byref(limits),ctypes.sizeof(limits)):raise ctypes.WinError(ctypes.get_last_error())
        process=k.OpenProcess(0x100|0x1,False,pid) # SET_QUOTA | TERMINATE
        if not process:raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not k.AssignProcessToJobObject(job,process):raise ctypes.WinError(ctypes.get_last_error())
        finally:k.CloseHandle(process)
        return lambda:k.CloseHandle(job)
    except BaseException:
        k.CloseHandle(job);raise


def _worker(conn,path,ext,maxb,rate):
    meter=None
    try:
        # Parent installs Windows Job Object before authorizing any file parsing.
        if conn.recv_bytes(8)!=b'go':return
        if os.name!='nt':
            import resource
            soft,hard=resource.getrlimit(resource.RLIMIT_AS)
            cap=min(MEMORY_BYTES,hard) if hard!=resource.RLIM_INFINITY else MEMORY_BYTES
            resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        from .registration import ReadMeter
        from .FileSearch_v1_9 import extract
        meter=ReadMeter(rate)
        text,state=extract(path,ext,maxb,opener=meter.open,_isolated=True)
        # A child response is untrusted data, not pickle.
        if len(text)>MAX_REPLY//2:raise ParseError('解析結果の安全上限超過')
        payload=json.dumps({'text':text,'state':state,'bytes':meter.bytes},ensure_ascii=False).encode('utf-8')
        if len(payload)>MAX_REPLY:raise ParseError('解析結果の安全上限超過')
    except OSError as exc:
        payload=json.dumps({'error':'io','errno':exc.errno,'winerror':getattr(exc,'winerror',None),'message':str(exc)[:1000],'bytes':getattr(meter,'bytes',0)},ensure_ascii=False).encode()
    except Exception as exc:
        payload=json.dumps({'error':'parse','message':type(exc).__name__+': '+str(exc)[:1000],'bytes':getattr(meter,'bytes',0)},ensure_ascii=False).encode()
    try:conn.send_bytes(payload)
    except (OSError,EOFError):pass
    finally:conn.close()


def _receive(conn,result):
    try:result.put((True,conn.recv_bytes(MAX_REPLY)))
    except (OSError,EOFError) as exc:result.put((False,str(exc)))


def run_parser(path,ext,maxb,meter,*,timeout=None,worker=_worker):
    from .drive_policy import file_rate
    stop=meter.stop
    if stop is not None and stop.is_set():raise ScanCancelled
    rate=file_rate(path,*meter.policy) if meter.policy is not None else meter.rate/1_000_000
    # Allow throttled reads; still enforce a finite per-file deadline.
    size=os.stat(path).st_size
    timeout=timeout if timeout is not None else min(3600,BASE_TIMEOUT+(4*size/(rate*1_000_000) if rate else 0))
    ctx=mp.get_context('spawn');parent,child=ctx.Pipe(duplex=True)
    proc=ctx.Process(target=worker,args=(child,os.fspath(path),ext,maxb,rate),daemon=True)
    close_job=None;reader=None;started=False
    try:
        proc.start();started=True;child.close()
        if os.name=='nt':
            try:close_job=_windows_job(proc.pid)
            except OSError as exc:raise ResourceError('解析プロセスのWindowsメモリ制限を設定できません: '+str(exc)) from exc
        parent.send_bytes(b'go')
        result=queue.Queue(1);reader=threading.Thread(target=_receive,args=(parent,result),daemon=True);reader.start()
        deadline=time.monotonic()+timeout
        while True:
            if stop is not None and stop.is_set():raise ScanCancelled
            remaining=deadline-time.monotonic()
            if remaining<=0:raise ParseError('隔離解析タイムアウト')
            try:
                ok,data=result.get(timeout=min(.1,remaining) if stop is not None else remaining)
                break
            except queue.Empty:
                continue
        if stop is not None and stop.is_set():raise ScanCancelled
        if not ok:raise ParseError('隔離解析プロセスが応答せず終了しました')
        try:reply=json.loads(data)
        except (ValueError,UnicodeError) as exc:raise ParseError('隔離解析応答が不正です') from exc
        if not isinstance(reply,dict) or type(reply.get('bytes')) is not int or not 0<=reply['bytes']<=2**63-1:raise ParseError('隔離解析応答が不正です')
        meter.bytes+=reply['bytes'];meter.next=time.monotonic()
        if reply.get('error')=='io':
            err=reply.get('errno');win=reply.get('winerror');msg=reply.get('message')
            if (err is not None and type(err) is not int) or (win is not None and type(win) is not int) or not isinstance(msg,str):raise ParseError('隔離解析応答が不正です')
            exc=OSError(err,msg)
            if win is not None:exc.winerror=win
            raise exc
        if 'error' in reply:raise ParseError(str(reply.get('message','隔離解析失敗'))[:1000])
        if not isinstance(reply.get('text'),str) or not isinstance(reply.get('state'),str) or len(reply['state'])>1000:raise ParseError('隔離解析応答が不正です')
        return reply['text'],reply['state']
    finally:
        child.close()
        if started:
            proc.join(.2)
            if proc.is_alive():proc.kill();proc.join(5)
        if close_job:close_job()
        parent.close()
        if reader:reader.join(1)
        if started and not proc.is_alive():proc.close()
