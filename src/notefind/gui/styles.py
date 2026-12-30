THEME = """
QWidget {
    font-size: 14px;
    color: #e9eef6;
    selection-background-color: #27766b;
}
QMainWindow, QWidget#base, QScrollArea, QWidget#results { background: #10151e; }
QDialog, QMessageBox { background: #19212e; }
QLabel#brand { font-size: 24px; font-weight: 700; }
QLabel#heading { font-size: 19px; font-weight: 600; }
QLabel#muted { color: #a4b2c6; font-size: 13px; }
QLabel#metric { color: #f0f5fa; font-size: 16px; font-weight: 600; }
QLabel#badge {
    background: #183c39; color: #80edd1; border-radius: 6px;
    padding: 5px 9px; font-weight: 600;
}
QFrame#card, QFrame#summary {
    background: #19212e; border: 1px solid #2b3748; border-radius: 12px;
}
QFrame#card:hover { border-color: #466276; }
QPushButton, QLineEdit, QSpinBox {
    background: #1b2635; border: 1px solid #39495d;
    border-radius: 8px; padding: 9px 14px;
}
QPushButton { font-weight: 600; }
QPushButton:hover { background: #26374a; border-color: #607892; }
QPushButton:pressed { background: #101923; }
QPushButton#primary { color: #092921; background: #71e0c2; border-color: #71e0c2; }
QPushButton#primary:hover { background: #97eed9; }
QPushButton#primary:pressed { background: #4bc4a8; }
QPushButton#clear { color: #f3a7ad; background: transparent; border-color: #59404a; }
QPushButton#clear:hover { background: #402934; }
QLineEdit { font-size: 16px; padding: 12px 15px; background: #141d2a; }
QLineEdit:focus, QSpinBox:focus, QPushButton:focus { border-color: #71e0c2; }
QSpinBox { padding: 5px 8px; }
QCheckBox { spacing: 7px; color: #c5d1e1; }
QCheckBox::indicator { width: 15px; height: 15px; }
QCheckBox::indicator:unchecked { background: #141d2a; border: 1px solid #59697e; border-radius: 4px; }
QCheckBox::indicator:checked { background: #71e0c2; border: 3px solid #286858; border-radius: 4px; width: 11px; height: 11px; }
QCheckBox:hover { color: #80edd1; }
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#clear:disabled {
    color: #8191a5; background: #1b2532; border-color: #303c4d;
}
QProgressBar { border: none; background: #283344; border-radius: 3px; }
QProgressBar::chunk { background: #71e0c2; border-radius: 3px; }
QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #415069; border-radius: 5px; min-height: 32px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""
