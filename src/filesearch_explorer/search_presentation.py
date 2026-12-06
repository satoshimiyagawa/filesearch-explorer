"""Search result appearance without filesystem or shell calls."""
from .file_types import group

MATCH_CHOICES=('すべて','ファイル名','パス','本文','画像情報','複合一致')
ICON_STYLES={
    'excel':('#217346','X'), 'word':('#2b579a','W'),
    'powerpoint':('#d24726','P'), 'pdf':('#c43e3e','P'),
    'image':('#7a4fa3','I'), 'text':('#858585','T'), 'other':('#6b737a','F'),
}
GROUP_ICONS={'Excel':'excel','Word':'word','PowerPoint':'powerpoint','PDF':'pdf','画像':'image','テキスト':'text','データ':'data','開発言語':'code','スクリプト':'script','CAD・CAM':'cad','3Dモデル':'model','デザイン':'design','圧縮':'archive','プログラム':'program','動画':'video','音声':'audio','DB':'database','フォント':'font','システム':'system','設定':'config'}
ICON_STYLES.update({'data':('#168a80','D'),'code':('#527eb8','C'),'script':('#b68b46','S'),'cad':('#ba873b','A'),'model':('#a67bbd','3'),'design':('#b76991','D'),'archive':('#a38b55','Z'),'program':('#697db1','E'),'video':('#bc785b','V'),'audio':('#4897b2','A'),'database':('#568b72','D'),'font':('#97836c','F'),'system':('#748399','S'),'config':('#829957','G')})
def icon_key(extension):
    ext=(extension or '').lower().lstrip('.')
    return GROUP_ICONS.get(group('.'+ext),'other')
