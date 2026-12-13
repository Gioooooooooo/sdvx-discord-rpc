"""Capture settings via UI Automation and restore the original tab selection."""
import json
from pathlib import Path
import psutil
from pywinauto import Desktop

target = next((p for p in psutil.process_iter(['pid','name','exe']) if p.info.get('name') == 'settings.exe' and 'SOUND VOLTEX' in (p.info.get('exe') or '')),None)
if not target:
    raise SystemExit('SDVX settings.exe is not currently open')
root=Desktop(backend='uia').window(process=target.pid,title_re=r'.*SOUND VOLTEX EXCEED GEAR Settings.*')
tab=root.child_window(auto_id='TabControl',control_type='Tab')
names={'display':'TabItemDrawSettings','keys':'TabItemKeyConfigSettings','audio':'TabItemAudioSettings'}
snap={}
selected=None
for name,identifier in names.items():
    try:
        item=root.child_window(auto_id=identifier,control_type='TabItem')
        if item.is_selected():selected=identifier
        print('tab',name,'initially selected',item.is_selected(),flush=True)
    except Exception as exc:print('check failed',name,str(exc))
for name,identifier in names.items():
    item=root.child_window(auto_id=identifier,control_type='TabItem')
    item.select()
    cells=[]
    for i,element in enumerate(root.descendants()):
        if i>400:break
        info=element.element_info
        if info.control_type in ('Text','CheckBox','RadioButton','ComboBox','Edit','ListItem','DataItem','Button','Slider'):
            text=element.window_text()
            if len(text)>250:text=text[:250]
            cells.append({'type':info.control_type,'id':info.automation_id,'text':text})
    snap[name]=cells
    print('\n--- '+name+' ---',flush=True)
    for c in cells:print(c,flush=True)
if selected:
    root.child_window(auto_id=selected,control_type='TabItem').select()
Path('settings_snapshot.json').write_text(json.dumps(snap,ensure_ascii=False,indent=2),encoding='utf-8')
print('settings snapshot saved; selected tab restored',flush=True)
