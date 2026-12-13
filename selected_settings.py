"""Read-only option-selection inspector for Konasute WPF settings."""
import json
from pathlib import Path
import psutil
from pywinauto import Desktop

p=next(p for p in psutil.process_iter(['name','exe','pid']) if p.info['name']=='settings.exe' and 'SOUND VOLTEX' in (p.info.get('exe') or ''))
root=Desktop(backend='uia').window(process=p.pid,title_re='.*SOUND VOLTEX EXCEED GEAR Settings.*')
tabs={n:root.child_window(auto_id=ident,control_type='TabItem') for n,ident in [('display','TabItemDrawSettings'),('keys','TabItemKeyConfigSettings'),('audio','TabItemAudioSettings')]}
was_selected=next((n for n,e in tabs.items() if e.is_selected()),'keys')
result={}
try:
    for name in ('display','audio'):
        tabs[name].select()
        items=[]
        for element in root.descendants():
            info=element.element_info
            kind=info.control_type
            if kind not in ('CheckBox','RadioButton','ComboBox','Edit','Slider'):continue
            item={'type':kind,'id':info.automation_id,'name':element.window_text()}
            if kind=='CheckBox':
                try:item['checked']=element.get_toggle_state()
                except Exception as e:item['error']=str(e)
            elif kind=='RadioButton':
                try:item['selected']=element.is_selected()
                except Exception as e:item['error']=str(e)
            elif kind=='ComboBox':
                try:item['selected_text']=element.selected_text()
                except Exception as e:item['select_error']=str(e)
                try:item['item_texts']=element.item_texts()
                except Exception as e:item['items_error']=str(e)
                try:item['value']=element.iface_value.CurrentValue
                except Exception as e:item['value_error']=str(e)
            items.append(item)
        result[name]=items
finally:
    tabs[was_selected].select()
Path('settings_selected_values.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
