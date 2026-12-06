"""Shared classification and conservative index policy. No source file reads."""
import os
from pathlib import Path
GROUPS={
 'Excel':'xlsx xlsm xls xlsb','Word':'docx docm doc','PowerPoint':'pptx pptm ppt','PDF':'pdf',
 'テキスト':'txt log md rst rtf','データ':'csv tsv json jsonl xml yaml yml',
 '開発言語':'py pyw c cpp cc cxx h hpp cs java js jsx ts tsx rs go rb php swift kt kts lua html htm css scss sql vb r dart vue svelte zig asm',
 'スクリプト':'bat cmd ps1 psm1 sh bash zsh vbs',
 'CAD・CAM':'prt drw dwg dxf step stp iges igs x_t x_b par psm sldprt sldasm catpart catproduct ipt iam 3dm f3d jt ifc dgn fcstd slddrw nc gcode',
 '3Dモデル':'stl obj fbx 3mf blend gltf glb dae ply',
 '画像':'jpg jpeg png bmp gif tif tiff webp heic heif raw dng cr2 cr3 nef arw avif',
 'デザイン':'psd ai indd svg eps afdesign', '圧縮':'zip 7z rar tar gz bz2 xz zst cab iso',
 'プログラム':'exe msi com appx msix apk jar', '動画':'mp4 mov avi mkv wmv webm m4v mpg mpeg ts m2ts',
 '音声':'mp3 wav flac aac m4a ogg opus wma aiff', 'DB':'db sqlite sqlite3 mdb accdb dbf',
 'フォント':'ttf otf woff woff2', 'システム':'dll sys drv cpl ocx mui cat inf dat',
 '設定':'ini cfg conf toml properties editorconfig',}
# Ambiguous extensions have one deterministic classification; ASM is CAD, TS is source.
GROUPS['開発言語']=GROUPS['開発言語'].replace(' asm','')
GROUPS['CAD・CAM']+=' asm'
GROUPS['動画']=GROUPS['動画'].replace(' ts ',' ')
GROUPS={k:frozenset('.'+x for x in v.split()) for k,v in GROUPS.items()}
EXT_GROUP={e:k for k,v in GROUPS.items() for e in v}
TEXT_EXT=(GROUPS['テキスト']- {'.rtf'})|GROUPS['データ']|GROUPS['開発言語']|GROUPS['スクリプト']|GROUPS['設定']
PARSE_GROUPS=('Excel','Word','PowerPoint','PDF','テキスト','データ','開発言語','スクリプト','画像','設定')
DEFAULT_PARSE=frozenset(PARSE_GROUPS)-{'設定'}
MODE_STATE='基本情報のみ：登録設定'
SECRET_STATE='基本情報のみ：機密ファイル'

def group(ext):return EXT_GROUP.get((ext or '').lower(),'その他')
def secret(path):
    p=Path(path);n=p.name.lower();parts={x.lower() for x in p.parts}
    return (n.startswith('.env') or n in {'id_rsa','id_ed25519','id_dsa','id_ecdsa','credentials','credentials.json','secrets.json','secrets.yaml','secrets.yml','.netrc','.npmrc','.pypirc','authorized_keys','known_hosts','config.json'} or any(x in n for x in ('password','secret','credential','token','private_key','apikey','api_key')) or bool(parts & {'.ssh','.aws','.gnupg','.kube','.git'}) or p.suffix.lower() in {'.pem','.key','.pfx','.p12','.kdbx','.jks'})
def protected(path,dbpath):
    p=Path(path);n=p.name.lower();base=os.path.normcase(os.path.abspath(dbpath));actual=os.path.normcase(os.path.abspath(path))
    return actual==base or actual in {base+'-wal',base+'-shm',base+'-journal',base+'.lock',base+'.scanlock'} or (n.startswith(('filesearch_v1_9.db','filesearch_v1_9_backup','filesearch_backup_','filesearch_errors','filesearch_scan_skips','filesearch_folder_audit'))) or n in {'favorites.json','acceptance_record.json','candidate_inventory.json'}
def visible(path,st,hidden=False,system=False):
    a=getattr(st,'st_file_attributes',0)
    return (hidden or not (a&2 or Path(path).name.startswith('.'))) and (system or not a&4)
def eligible(path,st,dbpath,hidden=False,system=False):
    import stat
    from .scan_policy import cloud_tag
    a=getattr(st,'st_file_attributes',0)
    return stat.S_ISREG(st.st_mode) and not (a&0x400 and not cloud_tag(getattr(st,'st_reparse_tag',0))) and not protected(path,dbpath) and visible(path,st,hidden,system) and not Path(path).name.startswith('~$') and Path(path).suffix.lower() not in {'.tmp','.temp','.laccdb'}
def policy_state(path,ext,mode,groups):
    if secret(path):return SECRET_STATE
    if mode=='metadata' or group(ext) not in groups:return MODE_STATE
    return None

def options(db):
    return (db.get('index_hidden','0')=='1',db.get('index_system','0')=='1',frozenset(db.get('parse_groups',','.join(sorted(DEFAULT_PARSE))).split(',')) & set(PARSE_GROUPS))

def dir_allowed(path,st,hidden,system):
    return visible(path,st,hidden,system) and Path(path).name.lower() not in {'$recycle.bin','system volume information'}

def selected(root,ext):
    return root['index_mode']!='selected' or group(ext) in root['index_groups'].split(',')

def parse_state(path,ext,root,groups):
    return policy_state(path,ext,root['index_mode'],groups)
