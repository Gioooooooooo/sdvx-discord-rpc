"""Read-only dump of accessibility tree for official Sound Voltex Settings."""
import psutil
from pywinauto import Desktop

for p in psutil.process_iter(['pid','name','exe']):
    try:
        if p.info['name'] == 'settings.exe' and p.info['exe'] and 'SOUND VOLTEX' in p.info['exe']:
            print('PID',p.pid,p.info['exe'])
            for window in Desktop(backend='uia').windows(process=p.pid):
                print('WINDOW', window.window_text(),window.element_info.control_type)
                for i, el in enumerate(window.descendants()):
                    if i > 500:
                        print('TRUNCATED')
                        break
                    info=el.element_info
                    try: t=el.window_text()
                    except Exception: t=''
                    rect=info.rectangle
                    print(f'{i:03d} {info.control_type:15} {info.class_name:25} {info.automation_id:28} {repr(t)[:140]} RECT={rect}')
    except (psutil.AccessDenied,psutil.NoSuchProcess) as e:
        print(type(e).__name__,e)
