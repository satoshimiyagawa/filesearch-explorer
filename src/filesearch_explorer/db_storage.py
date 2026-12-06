"""Select database storage without copying, migrating or deleting user data."""
import os,stat
from pathlib import Path
from .drive_policy import classify, NETWORK, CLOUD, UNKNOWN
from .FileSearch_v1_9 import DB_NAME

LEGACY_NAMES=('FileSearch.db','FileSearch_v1_8.db')


def exists_any(path):
    # Include broken symlinks and orphaned WALs; do not silently start a new DB.
    return os.path.lexists(path)


def portable_present(directory):
    return any(exists_any(directory/name) for name in (DB_NAME,*LEGACY_NAMES,DB_NAME+'-wal',DB_NAME+'-shm','FileSearch_v1_9_backup.db'))


def select_db_path(directory,private,mode='auto'):
    directory=Path(directory);private=Path(private)
    if mode not in ('auto','private','portable'):raise ValueError('不明なDB保存モード')
    if mode=='portable' or (mode=='auto' and portable_present(directory)):return directory/DB_NAME
    return private/DB_NAME


def private_directory():
    if os.name=='nt':
        from .explorer_places import known_path
        # FOLDERID_LocalAppData. Do not guess a shared or temporary directory.
        path=Path(known_path('F1B32785-6FBA-4FCF-9D55-7B8E7F157091','AppData/Local'))
    else:path=Path.home()/'.local'/'share'
    if not path.is_absolute():raise ValueError('ユーザー専用DBフォルダのパスが不正です')
    return path/'FileSearchExplorer'


def check_legacy_db(path):
    if exists_any(path):return
    legacy=[name for name in LEGACY_NAMES if exists_any(path.with_name(name))]
    if legacy:
        raise ValueError(
            'この版で直接開けない旧DBがあります。\n'
            + str(path.parent) + '\n' + '、'.join(legacy) + '\n\n'
            '旧DBは対応する旧版で開けます。現行版を別のDBで使う場合は、'
            '配布版を空のローカルフォルダに展開し、FileSearchExplorer.exe --portable-db で起動してください。'
        )


def prepare_storage(path):
    """Return warning for unknown location; refuse known remote/cloud and linked files.
    Inherited ACL and filesystem encryption are not verified here.
    """
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    kind=classify(str(path.parent))
    if kind in (NETWORK,CLOUD):raise ValueError('DBをネットワークまたはクラウド同期先に配置できません。DBを信頼できるローカルフォルダへ移してください。原本の検索対象は変更不要です。')
    if not exists_any(path):
        if any(exists_any(Path(str(path)+suffix)) for suffix in ('-wal','-shm')) or exists_any(path.with_name('FileSearch_v1_9_backup.db')):
            raise ValueError('DB本体がありませんが関連ファイルが存在します。自動で新規作成しません。バックアップとDBを確認してください。')
        check_legacy_db(path)
    related=[path,*[Path(str(path)+s) for s in ('-wal','-shm','-journal','.explorer.lock','.scanlock')],path.with_name('FileSearch_v1_9_backup.db'),path.with_name('FileSearch_v1_9_backup.tmp'),path.with_name('FileSearch_errors.log')]
    for p in related:
        if not exists_any(p):continue
        s=p.lstat()
        if not stat.S_ISREG(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400 or s.st_nlink>1:
            raise ValueError('DB関連ファイルがリンクまたは通常ファイル以外です。安全な保存先を選んでください。')
    return kind==UNKNOWN
