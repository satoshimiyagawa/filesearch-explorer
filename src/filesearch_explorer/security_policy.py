"""Read-only browser safeguards. Opening a file delegates to external software."""
import os
from pathlib import PureWindowsPath
# Do not launch executables, installers, scripts, shortcuts or other unknown types.
# Familiar documents can still be unsafe; macro-enabled documents need confirmation.
DOCUMENTS={'.txt','.log','.csv','.md','.pdf','.docx','.xlsx','.pptx','.jpg','.jpeg','.png','.bmp','.gif','.tif','.tiff','.webp','.heic','.step','.stp','.iges','.igs','.prt','.asm','.drw','.dwg','.dxf','.sldprt','.sldasm'}
MACRO_DOCUMENTS={'.docm','.xlsm','.pptm','.doc','.xls','.ppt'}
def open_policy(path):
    p=PureWindowsPath(str(path)); name=p.name
    if not name or ':' in name or name!=name.rstrip(' .'):return 'block'
    ext=p.suffix.lower()
    if ext in DOCUMENTS:return 'document'
    if ext in MACRO_DOCUMENTS:return 'confirm'
    return 'block'

def safe_csv(v):
    v=str(v if v is not None else '')
    return "'"+v if v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n')) else v
