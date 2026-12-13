"""Read current key-bind rows in official SDVX settings and verify screenshot parity."""
from pathlib import Path
import argparse
import json
import psutil
from pywinauto import Desktop

EXPECTED = [
    ("Aボタン", "D", "JOY ボタン 7"),
    ("Bボタン", "F", "JOY ボタン 5"),
    ("Cボタン", "J", "JOY ボタン 6"),
    ("Dボタン", "K", "JOY ボタン 8"),
    ("FX-Lボタン", "V", "JOY 十字キー ↓"),
    ("FX-Rボタン", "N", "JOY ボタン 2"),
    ("左アナログデバイス-左回転", "A", "JOY 十字キー ←"),
    ("左アナログデバイス-右回転", "S", "JOY 十字キー →"),
    ("右アナログデバイス-左回転", "L", "JOY ボタン 1"),
    ("右アナログデバイス-右回転", ";", "JOY ボタン 3"),
    ("スタートボタン", "Enter (固定割り当て)", "T"),
]


def capture():
    target = next((p for p in psutil.process_iter(['pid','name','exe'])
                   if p.info['name']=='settings.exe' and
                   'SOUND VOLTEX' in (p.info['exe'] or '')),None)
    if not target:
        raise RuntimeError('Official SDVX Settings must be open')
    root = Desktop(backend='uia').window(process=target.pid,
                                         title_re='.*SOUND VOLTEX EXCEED GEAR Settings.*')
    root.child_window(auto_id='TabItemKeyConfigSettings',control_type='TabItem').select()
    grid = root.child_window(auto_id='keyConfigGrid',control_type='DataGrid')
    rows=[]
    for row in grid.descendants(control_type='DataItem'):
        cells=[cell.window_text() for cell in row.descendants(control_type='Custom')
               if cell.element_info.class_name=='DataGridCell']
        if len(cells)>=3:
            rows.append(tuple(cells[:3]))
    return root, rows


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--save', action='store_true')
    args=parser.parse_args()
    root, rows=capture()
    for i,(actual,expected) in enumerate(zip(rows,EXPECTED),1):
        print(f'{i:02d} {"OK" if actual==expected else "MISMATCH"} {actual!r} expected={expected!r}',flush=True)
    print('ROW_COUNT',len(rows), 'MATCHES_SCREENSHOT',rows==EXPECTED,flush=True)
    if args.save:
        if rows != EXPECTED:
            raise SystemExit('REFUSING to save mismatched bindings')
        buttons = [x for x in root.descendants(control_type='Button')
                   if x.window_text() == '保存']
        if len(buttons) != 1:
            raise RuntimeError(f'Expected one Save button, got {len(buttons)}')
        print('Invoking official Save button',flush=True)
        buttons[0].invoke()
        print('SAVE_CLICKED',flush=True)
        root,rows=capture()
        if rows != EXPECTED:
            raise RuntimeError('Bindings changed unexpectedly after clicking Save')
        print('UI AFTER SAVE verified all rows',flush=True)
    (Path(__file__).resolve().parent/'saved_bindings_ui_snapshot.json').write_text(
        json.dumps({'actual':rows,'expected':EXPECTED,'matches':rows==EXPECTED},
                   ensure_ascii=False,indent=2),encoding='utf-8')
