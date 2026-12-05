"""Compact graphite theme; native window frame and system font retained."""
STYLE = '''
QWidget { background:#191c21; color:#e5e9ef; font-size:10pt; }
QDialog, QMainWindow { background:#191c21; }
QLabel[muted="true"] { color:#a0a9b6; font-size:9pt; }
QLabel[section="true"] { color:#b9c5d5; font-weight:600; }
QLineEdit,QComboBox,QSpinBox { background:#242930; border:1px solid #3b424d; border-radius:4px; padding:1px 6px; min-height:20px; selection-background-color:#365f91; }
QLineEdit:focus,QComboBox:focus,QSpinBox:focus { border-color:#78a9e6; }
QLineEdit#searchInput { background:#252e3a; border-color:#43566f; }
QComboBox::drop-down { border:0; width:18px; }
QAbstractItemView { selection-background-color:#304b6a; selection-color:#f3f7fc; outline:0; }
QTreeView,QTableView,QTreeWidget,QTextBrowser { background:#20242a; alternate-background-color:#24282f; border:1px solid #303640; border-radius:3px; padding:0; gridline-color:#303640; }
QTreeWidget#places { background:#1d2127; border:0; }
QTreeView::item,QTableView::item,QTreeWidget::item { min-height:21px; }
QTreeView::item:hover,QTableView::item:hover,QTreeWidget::item:hover { background:#2b3542; }
QTreeView::item:selected,QTableView::item:selected,QTreeWidget::item:selected { background:#304b6a; color:#f3f7fc; }
QPushButton,QToolButton { background:#292f38; border:1px solid #3b424e; border-radius:4px; padding:2px 7px; min-height:18px; }
QPushButton:hover,QToolButton:hover { background:#364354; border-color:#536b87; }
QPushButton:pressed,QToolButton:pressed { background:#263c55; }
QPushButton:focus,QToolButton:focus { border-color:#78a9e6; }
QPushButton:disabled,QToolButton:disabled { color:#707b89; background:#22262d; border-color:#303640; }
QPushButton[primary="true"] { background:#386ca5; border-color:#5084bc; color:#fff; font-weight:600; }
QPushButton[primary="true"]:hover { background:#467eb8; }
QPushButton[compact="true"],QToolButton#fileMenuButton { padding:0; min-height:0; background:#252a32; }
QToolButton#regexButton { padding:0; min-height:0; }
QToolButton#regexButton:checked { background:#386ca5; border-color:#79a9e6; color:white; }
QToolButton#fileMenuButton::menu-indicator { image:none; width:0px; }
QHeaderView::section { background:#282d35; color:#b8c3d1; padding:3px 6px; border:0; border-bottom:1px solid #3b424d; font-weight:500; }
QTabWidget::pane { border:0; }
QTabBar::tab { background:#20242b; color:#aab4c2; padding:3px 10px; min-height:20px; border-bottom:2px solid transparent; }
QTabBar::tab:selected { color:#f0f4fa; background:#292f38; border-bottom:2px solid #79a9e6; }
QTabBar::tab:hover { background:#303845; }
QSplitter::handle { background:#343b45; width:3px; }
QTextBrowser { padding:7px; selection-background-color:#365f91; }
QMenu { background:#252a32; border:1px solid #414a57; padding:3px; }
QMenu::item { padding:4px 22px 4px 12px; border-radius:3px; }
QMenu::item:selected { background:#304b6a; }
QMenu::separator { height:1px; background:#414a57; margin:3px 6px; }
QMenu::item:disabled { color:#747e8c; }
QToolTip { background:#303845; color:#f0f4fa; border:1px solid #566578; padding:3px; }
QStatusBar { min-height:17px; color:#a0a9b6; border-top:1px solid #303640; }
QStatusBar::item { border:0; }
'''
