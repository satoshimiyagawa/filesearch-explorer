import os,sys,subprocess,tempfile,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]

# PyInstaller's Qt hooks collect optional input-method plugins for QtGui.
VIRTUAL_KEYBOARD = {'qt6virtualkeyboard.dll', 'qtvirtualkeyboardplugin.dll'}


def copy_release(source, destination):
    import pefile

    for path in source.rglob('*'):
        name = path.name.lower()
        if name in VIRTUAL_KEYBOARD:
            continue
        if 'virtualkeyboard' in name:
            raise RuntimeError(f'Unexpected Qt Virtual Keyboard component: {path}')
        if not path.is_file() or path.suffix.lower() not in {'.dll', '.exe', '.pyd'}:
            continue
        with pefile.PE(str(path), fast_load=True) as image:
            image.parse_data_directories(directories=[
                pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
                pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT'],
            ])
            imports = getattr(image, 'DIRECTORY_ENTRY_IMPORT', [])
            delay_imports = getattr(image, 'DIRECTORY_ENTRY_DELAY_IMPORT', [])
            for dependency in imports + delay_imports:
                if dependency.dll.decode('ascii').lower() in VIRTUAL_KEYBOARD:
                    raise RuntimeError(f'{path.name} requires {dependency.dll!r}')

    shutil.copytree(source, destination, ignore=lambda _, names: [
        name for name in names if name.lower() in VIRTUAL_KEYBOARD
    ])


if os.name!='nt':raise SystemExit('Run on Windows.')
release='--release-candidate' in sys.argv
if release and (root/'release_candidate').exists():raise SystemExit('Remove existing release_candidate manually first.')
with tempfile.TemporaryDirectory(prefix='filesearch_explorer_build_') as d:
 t=Path(d)
 subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm',('--onedir' if release else '--onefile'),'--windowed','--noupx','--name','FileSearchExplorer','--distpath',str(t/'dist'),'--workpath',str(t/'work'),'--specpath',str(t),'--exclude-module','legacy_ui','--exclude-module','tkinter','--hidden-import','pypdf','--collect-submodules','cryptography','--paths',str(root/'src'),str(root/'src/filesearch_explorer/launcher.py')],cwd=root,check=True)
 if release:
  copy_release(t/'dist'/'FileSearchExplorer',root/'release_candidate');print(root/'release_candidate');sys.exit(0)
 dest=root/'dist';dest.mkdir(exist_ok=True);tmp=dest/'FileSearchExplorer.new.exe';shutil.copy2(t/'dist'/'FileSearchExplorer.exe',tmp);os.replace(tmp,dest/'FileSearchExplorer.exe');print(dest/'FileSearchExplorer.exe')
