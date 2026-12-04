import updater
import vault
import queue
import math
import csv, json, os, re, sys, threading, time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, font as tkfont

try:
    import mss
    from PIL import Image, ImageOps, ImageEnhance, ImageFilter
    import ocr_engine
except ImportError as e:
    raise SystemExit('필수 패키지를 불러오지 못했습니다. 설치 파일을 확인하세요.\n' + str(e))

APP_DIR = Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'DMZAutoTracker'
APP_DIR.mkdir(parents=True, exist_ok=True)
DATA_FILE = APP_DIR / 'records.json'
CSV_FILE = APP_DIR / 'DMZ_전적기록.csv'

# Tesseract 설치 경로 자동 탐색. 필요하면 환경변수 TESSERACT_EXE로 지정.
bundled = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'ocr'
if (bundled / 'tesseract.exe').exists():
    os.environ['TESSDATA_PREFIX'] = str(bundled / 'tessdata')
possible = [str(bundled / 'tesseract.exe'), os.getenv('TESSERACT_EXE'), r'C:\Program Files\Tesseract-OCR\tesseract.exe', r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe']
for p in possible:
    if p and Path(p).exists():
        ocr_engine.tesseract_cmd = p
        break


def load_records():
    try:
        return json.loads(DATA_FILE.read_text(encoding='utf-8'))
    except Exception:
        return []


def save_records(records):
    DATA_FILE.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')


def read_frame(shot):
    w,h=shot.size
    def crop(box):
        return shot.crop(tuple(int(v*(w if i%2==0 else h)) for i,v in enumerate(box)))
    title=crop((.015,.025,.12,.08)).convert('L').resize((600,180))
    title_text=ocr_engine.image_to_string(title,lang='kor',config='--psm 7')
    compact=re.sub(r'\s+','',title_text)
    success=('철수' in compact or '탈출' in compact) and '성공' in compact
    if not success:
        return None,title_text,'',None
    # Find gold number rows, then require the bag label directly above.
    region=crop((.50,.43,.72,.76)).convert('RGB')
    mask=Image.new('L',region.size)
    mask.putdata([0 if r>150 and g>110 and r>b*1.35 and g>b*1.2 and r>g*1.12 else 255 for r,g,b in region.getdata()])
    rows=[y for y in range(mask.height) if mask.crop((0,y,mask.width,y+1)).histogram()[0]>=max(3,int(w*.003))]
    groups=[]
    for y in rows:
        if not groups or y-groups[-1][-1]>max(2,int(h*.006)): groups.append([])
        groups[-1].append(y)
    candidates=[]; notes=[]; result_mask=mask
    for group in groups:
        if len(group)<h*.009: continue
        top=group[0]+int(.43*h)
        # The label is small and dim; isolate it from the bright number.
        label=shot.crop((int(w*.59),max(0,top-int(h*.032)),int(w*.662),max(1,top-int(h*.010)))).convert('L')
        label=ImageOps.autocontrast(label).resize((label.width*4,label.height*4))
        label_text=ocr_engine.image_to_string(label,lang='kor',config='--psm 7').strip()
        notes.append(label_text)
        compact=re.sub(r'\s+','',label_text)
        if '배낭' not in compact or '가치' not in compact: continue
        digit=region.crop((0,max(0,group[0]-4),mask.width,min(mask.height,group[-1]+5))).convert('RGB')
        raw=digit; digit=Image.new('L',raw.size); digit.putdata([0 if r>150 and g>110 and r>b*1.35 and g>b*1.2 else 255 for r,g,b in raw.getdata()])
        digit=ImageOps.expand(digit.crop(ImageOps.invert(digit).getbbox()),border=10,fill=255)
        digit=digit.resize((digit.width*3,digit.height*3))
        text=ocr_engine.image_to_string(digit,lang='eng',config='--psm 11 -c tessedit_char_whitelist=0123456789,').strip()
        notes.append(text); result_mask=digit
        if re.fullmatch(r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)',text): candidates.append(int(text.replace(',','')))
    return (candidates[0] if len(candidates)==1 else None),title_text,' | '.join(notes),result_mask


def capture_loop(stop, publish):
    try:
        with mss.mss() as cap:
            mon=cap.monitors[1]
            while not stop.is_set():
                start=time.monotonic()
                frame=cap.grab(mon)
                shot=Image.frombytes('RGB',frame.size,frame.rgb)
                publish((shot,time.time()))
                stop.wait(max(0, .1-(time.monotonic()-start)))
    except Exception as exc:
        publish((exc,time.time()))



class App:
    def __init__(self, root):
        self.root = root
        root.title('Call of Duty 4 DMZ Tracker 1.0.2')
        root.geometry('1080x850')
        root.minsize(940, 740)
        self.records = load_records()
        self.started_at = None
        self.monitoring = False
        self.last_detection = 0
        self.cancel = None
        self.status = tk.StringVar(value='대기 중 — 게임에 들어가면 [이번 판 시작]을 눌러주세요.')
        available = {f.casefold(): f for f in tkfont.families(root)}
        def choose(*names):
            return next((available[n.casefold()] for n in names if n.casefold() in available), "TkDefaultFont")
        self.display_font = choose("Arial Narrow", "Bahnschrift SemiCondensed", "Bahnschrift", "Arial")
        self.numeric_font = choose("Consolas", "Bahnschrift", "Arial")
        self.korean_font = choose("Malgun Gothic", "맑은 고딕", "Segoe UI")
        for name in tkfont.names(root):
            if name.startswith('Tk'):
                tkfont.nametofont(name).configure(family=self.korean_font, size=11, weight='bold' if name in ('TkHeadingFont','TkCaptionFont') else 'normal')
        root.option_add('*Font', (self.korean_font, 11))
        root.option_add('*Background', '#262a22')
        root.option_add('*Foreground', '#ecece0')
        self.capture_stop = None
        self.match_frames = queue.Queue(maxsize=1)
        self.vault = vault.Vault(self, APP_DIR)
        self._build()
        self.refresh()
        self.update_busy = False
        root.after(2500, lambda: self.check_update(False))
        root.after_idle(self._style_titlebar)
        root.bind('<Map>', self._on_window_map, add='+')

    def _on_window_map(self, event):
        if event.widget is self.root:
            self.root.after_idle(self._style_titlebar)

    def _style_titlebar(self):
        # Native Windows chrome preserves minimize, maximize, resize and Alt+Tab.
        if sys.platform != 'win32':
            return
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            user32.GetAncestor.restype = wintypes.HWND
            hwnd = user32.GetAncestor(self.root.winfo_id(), 2)
            if not hwnd:
                return
            dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
            dwm.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
            dwm.restype = ctypes.c_long
            def set_attr(attr, value):
                data = ctypes.c_uint32(value)
                return dwm(hwnd, attr, ctypes.byref(data), ctypes.sizeof(data))
            if set_attr(20, 1) != 0:
                set_attr(19, 1)
            # COLORREF: 0x00BBGGRR. Custom colors supported on Windows 11.
            set_attr(34, 0x596f89)
            set_attr(35, 0x151917)
            set_attr(36, 0x8ac3b6)
        except (OSError, AttributeError, tk.TclError):
            pass

    def _build(self):
        bg='#171915'; panel='#262a22'; line='#515643'; green='#b6c38a'; gold='#e7b65e'; muted='#a5a997'; fg='#ecece0'
        self.root.configure(bg=bg)
        style=ttk.Style(self.root); style.theme_use('clam')
        style.configure('Night.Vertical.TScrollbar', background='#777f59', troughcolor=bg,
                        bordercolor=bg, lightcolor='#777f59', darkcolor='#777f59',
                        arrowcolor=green, relief='flat', borderwidth=0, arrowsize=12, width=13)
        style.map('Night.Vertical.TScrollbar', background=[('pressed',green),('active','#a5b17a')])
        style.layout('Night.Vertical.TScrollbar', [
            ('Vertical.Scrollbar.trough', {'sticky':'ns', 'children':[
                ('Vertical.Scrollbar.thumb', {'expand':'1','sticky':'nswe'})]})])
        style.configure('.', font=(self.korean_font,11), background=bg, foreground=fg)
        style.configure('TFrame', background=bg)
        style.configure('TLabel', background=bg, foreground=fg, font=(self.korean_font,11))
        style.configure('TButton', background=panel, foreground=fg, bordercolor=line, padding=(14,10), font=(self.korean_font,11,'bold'))
        style.map('TButton', background=[('active','#454b37'),('disabled','#242720')], foreground=[('disabled','#777b6c')])
        style.configure('Start.TButton', background=green, foreground=bg)
        style.map('Start.TButton', background=[('disabled','#33382b'),('active','#d1dca7')], foreground=[('disabled','#92977f')])
        style.configure('Stop.TButton', foreground='#e49b80')
        from PIL import ImageDraw, ImageTk
        self.button_images = []
        for name, palette in {
            'TButton': ('#30362a','#46513a','#20251d','#252820','#78815e'),
            'Start.TButton': ('#a6b477','#c3d095','#87965d','#33382b','#d5dfa9'),
            'Stop.TButton': ('#3c3028','#594137','#30251f','#252820','#a4755c'),
        }.items():
            normal, hover, pressed, disabled, edge = palette
            images=[]
            for fill in (normal,hover,pressed,disabled):
                im=Image.new('RGB',(64,48), bg)
                draw=ImageDraw.Draw(im)
                draw.rounded_rectangle((1,3,62,47),radius=9,fill='#10120e')
                draw.rounded_rectangle((1,0,62,44),radius=9,fill=fill,outline=edge if fill!=disabled else '#414537',width=2)
                draw.rounded_rectangle((4,3,59,41),radius=6,outline=edge,width=1)
                draw.line((13,5,50,5),fill=edge,width=1)
                photo=ImageTk.PhotoImage(im,master=self.root)
                images.append(photo)
            self.button_images.extend(images)
            element='Digital'+name.replace('.','')+'.surface'
            style.element_create(element,'image',images[0],('disabled',images[3]),('pressed',images[2]),('active',images[1]),border=(12,12,12,12),sticky='nsew')
            style.layout(name,[(element,{'sticky':'nsew','children':[('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})]})])
            style.configure(name,padding=(18,12),borderwidth=0,relief='flat',focuscolor=bg,focusthickness=0)
        style.configure('Treeview', background=panel, fieldbackground=panel, foreground=fg, rowheight=36, borderwidth=0, relief='flat', bordercolor=panel, lightcolor=panel, darkcolor=panel, font=(self.korean_font,11))
        style.layout('Treeview', [('Treeview.padding', {'sticky':'nsew','children':[('Treeview.treearea', {'sticky':'nsew'})]})])
        style.configure('Treeview.Heading', background='#3b4130', foreground=green, relief='flat', bordercolor='#515643', lightcolor='#3b4130', darkcolor='#3b4130', font=(self.korean_font,11,'bold'), padding=8)
        style.map('Treeview', background=[('selected','#555e3e')], foreground=[('selected','#ffffff')])
        outer=ttk.Frame(self.root,padding=18); outer.pack(fill='both',expand=True)
        def label(parent,text,**kw):
            return tk.Label(parent,text=text,bg=kw.pop('bg',bg),fg=kw.pop('fg',fg),font=kw.pop('font',(self.korean_font,11)),**kw)
        header=tk.Frame(outer,bg=bg); header.pack(fill='x')
        label(header,'Call of Duty 4 DMZ Tracker',fg=green,font=(self.display_font,12,'bold')).pack(side='left')
        label(header,'1.0.2   //   CLASSIC OPS',fg=muted,font=(self.display_font,10)).pack(side='right')
        tk.Frame(outer,bg=green,height=3).pack(fill='x',pady=(10,14))
        hero=tk.Canvas(outer,height=156,bg=bg,highlightthickness=0)
        hero.pack(fill='x',pady=(0,10))
        self.hero=hero
        self.phase=0
        hero.bind('<Configure>',lambda e:self.draw_hud())
        self.root.after(100,self.animate_hud)
        statusbox=tk.Frame(outer,bg=panel,highlightbackground=line,highlightthickness=1); statusbox.pack(fill='x')
        label(statusbox,'●  SYSTEM STATUS',bg=panel,fg=green,font=(self.display_font,10,'bold')).pack(anchor='w',padx=12,pady=(8,0))
        tk.Label(statusbox,textvariable=self.status,bg=panel,fg=fg,font=(self.korean_font,11),anchor='w',justify='left',wraplength=740).pack(fill='x',padx=12,pady=(4,10))
        bar=ttk.Frame(outer); bar.pack(fill='x',pady=12)
        self.start_btn=ttk.Button(bar,text='▶  이번 판 시작',style='Start.TButton',command=self.start_match); self.start_btn.pack(side='left')
        self.stop_btn=ttk.Button(bar,text='■  기록 중지',style='Stop.TButton',command=self.stop_match,state='disabled'); self.stop_btn.pack(side='left',padx=8)
        ttk.Button(bar,text='CSV 내보내기',command=self.export_csv).pack(side='right')
        ttk.Button(bar,text='새로고침',command=self.refresh).pack(side='right',padx=8)
        stats=tk.Frame(outer,bg=bg); stats.pack(fill='x',pady=(0,15))
        for i,(attr,heading,initial,color) in enumerate([('games_lbl','01  /  MATCHES','0',green),('time_lbl','02  /  PLAY TIME (MIN)','0',fg),('value_lbl','03  /  BAG VALUE','0',gold)]):
            stats.columnconfigure(i,weight=1,uniform='stats')
            card=tk.Frame(stats,bg=panel,highlightbackground=line,highlightthickness=1); card.grid(row=0,column=i,sticky='nsew',padx=(0,8) if i<2 else 0)
            tk.Frame(card,bg=color,height=3).pack(fill='x')
            tk.Frame(card,bg='#4c503d',height=2).pack(fill='x')
            label(card,heading,bg=panel,fg=muted,font=(self.display_font,10,'bold')).pack(anchor='w',padx=12,pady=(10,3))
            metric=label(card,initial,bg=panel,fg=color,font=(self.numeric_font,26,'bold')); metric.pack(anchor='w',padx=12,pady=(0,14)); setattr(self,attr,metric)
        label(outer,'04  /  작전 기록',fg=green,font=(self.korean_font,13,'bold')).pack(anchor='w',pady=(0,6))
        manage=ttk.Frame(outer); manage.pack(fill='x',pady=(0,8))
        ttk.Button(manage,text='금고 암호',command=self.vault.show).pack(side='right')
        ttk.Button(manage,text='업데이트 확인',command=self.check_update).pack(side='right',padx=8)
        ttk.Button(manage,text='선택 기록 수정',command=self.edit_record).pack(side='left')
        ttk.Button(manage,text='선택 기록 삭제',command=self.delete_record).pack(side='left',padx=8)
        ttk.Button(manage,text='전체 초기화',style='Stop.TButton',command=self.reset_records).pack(side='right')
        table=tk.Frame(outer,bg='#9B895C',highlightthickness=0,bd=0,padx=2,pady=2); table.pack(fill='both',expand=True)
        cols=('date','duration','value','result')
        self.tree=ttk.Treeview(table,columns=cols,show='headings',height=6)
        for c,title,width in [('date','작전 일시',230),('duration','플레이 시간',130),('value','배낭 장비 가치',190),('result','결과',120)]:
            self.tree.heading(c,text=title); self.tree.column(c,width=width,anchor='center')
        scroll=ttk.Scrollbar(table,orient='vertical',style='Night.Vertical.TScrollbar',command=self.tree.yview); self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); self.tree.pack(side='left',fill='both',expand=True)
        self.tree.tag_configure('even',background='#262a22'); self.tree.tag_configure('odd',background='#30352a')
        label(outer,'CAPTURE  10 FPS   /   OCR AUTO   /   LOCAL STORAGE',fg=muted,font=(self.display_font,10)).pack(anchor='w',pady=(12,0))

    def draw_hud(self):
        c=self.hero; w=c.winfo_width(); h=156
        if w<20: return
        c.delete('all')
        for y in range(h):
            t=y/h; c.create_line(0,y,w,y,fill='#%02x%02x%02x'%(int(45-20*t),int(49-22*t),int(35-16*t)))
        for x in range(0,w,32): c.create_line(x,0,x,h,fill='#34392b')
        for y in range(0,h,24): c.create_line(0,y,w,y,fill='#34392b')
        c.create_rectangle(2,2,w-3,h-3,outline='#737a57')
        c.create_rectangle(2,2,9,h-3,fill='#b6c38a',outline='')
        c.create_text(24,24,anchor='w',text='CLASSIC OPS   /   AFTER ACTION REPORT',fill='#b6c38a',font=(self.display_font,13,'bold'))
        c.create_text(22,70,anchor='w',text='DMZ',fill='#ecece0',font=(self.display_font,44,'bold'))
        c.create_text(166,73,anchor='w',text='작전 기록',fill='#ecece0',font=(self.korean_font,21,'bold'))
        c.create_text(25,130,anchor='w',text='EXFIL LOG  /  SESSION ARCHIVE',fill='#a5a997',font=(self.display_font,12,'bold'))
        c.create_line(w-360,18,w-360,h-18,fill='#737a57')
        elapsed=int(max(0,time.time()-self.started_at)) if self.monitoring and self.started_at else 0
        c.create_text(w-24,28,anchor='e',text='SESSION TIMER',fill='#a5a997',font=(self.display_font,12,'bold'))
        c.create_text(w-24,76,anchor='e',text=f'{elapsed//3600:02d}:{elapsed//60%60:02d}:{elapsed%60:02d}',fill='#e7b65e',font=(self.numeric_font,32,'bold'))
        c.create_text(w-24,126,anchor='e',text='RECORDING' if self.monitoring else 'STANDBY',fill='#b6c38a',font=(self.display_font,12,'bold'))
        for i in range(12):
            x=w-350+i*7
            c.create_rectangle(x,119,x+4,132,fill='#b6c38a' if self.monitoring and i<=self.phase//30 else '#50563e',outline='')

    def animate_hud(self):
        if self.root.state()=='normal':
            self.phase=(self.phase+9)%360
            self.draw_hud()
        self.root.after(150,self.animate_hud)

    def ensure_capture(self):
        if self.capture_stop is not None and not self.capture_stop.is_set(): return
        token=self.capture_stop=threading.Event()
        def publish(item):
            if token.is_set(): return
            targets=[]
            if self.monitoring: targets.append(self.match_frames)
            if self.vault.stop is not None and not self.vault.stop.is_set(): targets.append(self.vault.frames)
            for q in targets:
                try: q.get_nowait()
                except queue.Empty: pass
                try: q.put_nowait(item)
                except queue.Full: pass
        threading.Thread(target=capture_loop,args=(token,publish),daemon=True).start()

    def release_capture(self):
        if not self.monitoring and (self.vault.stop is None or self.vault.stop.is_set()):
            if self.capture_stop: self.capture_stop.set()

    def start_match(self):
        if self.monitoring:
            messagebox.showinfo('안내', '이미 한 판을 기록 중입니다. 결과 화면이 뜨면 자동 저장됩니다.')
            return
        self.started_at = time.time()
        self.monitoring = True
        self.status.set('기록 중 — 탈출 성공 결과 화면을 기다리는 중입니다.')
        self.start_btn.config(state='disabled')
        self.stop_btn.config(state='normal')
        self.root.iconify()
        self.cancel = threading.Event()
        self.match_frames = queue.Queue(maxsize=1)
        self.ensure_capture()
        threading.Thread(target=self.watch_screen, args=(self.cancel,self.started_at,self.match_frames), daemon=True).start()

    def stop_match(self):
        if not self.monitoring:
            return
        self.cancel.set()
        self.monitoring = False
        self.release_capture()
        self.started_at = None
        self.start_btn.config(state='normal')
        self.stop_btn.config(state='disabled')
        self.status.set('기록을 중지했습니다. 이번 판은 저장되지 않았습니다.')

    def watch_screen(self, stop, started, frames):
        if stop.wait(.5): return
        debug=APP_DIR/'debug'; debug.mkdir(exist_ok=True)
        next_check=0
        last_debug=0
        try:
            while not stop.is_set():
                if stop.wait(max(0,next_check-time.monotonic())): break
                try: shot, captured=frames.get(timeout=.5)
                except queue.Empty: continue
                if isinstance(shot,Exception): raise shot
                next_check=time.monotonic()+.5
                value,title,text,mask=read_frame(shot)
                if stop.is_set(): break
                if value is not None or time.monotonic()-last_debug>=10:
                    shot.save(debug/'full_capture.png')
                    if mask is not None: mask.save(debug/'value_crop.png')
                    (debug/'ocr_debug.txt').write_text(f'capture: MSS {shot.size}\nTitle: {title}\nValue: {text}\nParsed: {value}',encoding='utf-8')
                    last_debug=time.monotonic()
                if value is not None:
                    record={'date':datetime.fromtimestamp(captured).strftime('%Y-%m-%d %H:%M:%S'),'duration':max(1,round((captured-started)/60)),'value':value,'result':'탈출 성공'}
                    self.root.after(0,lambda r=record: self.commit_match(stop,r))
                    break
        except Exception as e:
            self.root.after(0,lambda err=str(e): self.capture_error(stop,err))
        finally:
            stop.set()

    def capture_error(self, token, err):
        if self.cancel is not token or not self.monitoring: return
        self.stop_match()
        self.root.deiconify()
        self.status.set('화면 인식 오류: '+err[:180])

    def commit_match(self, token, record):
        if self.cancel is not token or not self.monitoring: return
        self.monitoring=False
        self.release_capture()
        self.records.append(record)
        save_records(self.records)
        self.finish_match(record)

    def finish_match(self, record):
        self.root.deiconify()
        self.status.set(f"자동 저장 완료! {record['duration']}분 / 배낭 장비 가치 {record['value']:,}")
        self.start_btn.config(state='normal')
        self.stop_btn.config(state='disabled')
        self.refresh()
        self.root.bell()

    def refresh(self):
        for item in self.tree.get_children(): self.tree.delete(item)
        for i, r in enumerate(reversed(self.records)):
            self.tree.insert('', 'end', iid=str(len(self.records)-1-i), tags=('even' if i%2==0 else 'odd',), values=(r['date'], f"{r['duration']}분", f"{r['value']:,}", r.get('result','탈출 성공')))
        self.games_lbl.config(text=f'{len(self.records):,}')
        self.time_lbl.config(text=f"{sum(r['duration'] for r in self.records):,} MIN")
        self.value_lbl.config(text=f"{sum(r['value'] for r in self.records):,}")

    def selected_index(self):
        if self.monitoring:
            messagebox.showinfo('안내','기록 중지 또는 자동 저장 완료 후 이용하세요.')
            return None
        selected=self.tree.selection()
        if len(selected)!=1:
            messagebox.showinfo('안내','수정 또는 삭제할 기록 한 개를 선택하세요.')
            return None
        return int(selected[0])

    def apply_records(self, updated):
        if self.monitoring:
            return
        try:
            backup=APP_DIR/'backups'
            backup.mkdir(exist_ok=True)
            stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            (backup/f'records_{stamp}.json').write_text(json.dumps(self.records,ensure_ascii=False,indent=2),encoding='utf-8')
            temp=DATA_FILE.with_suffix('.tmp')
            temp.write_text(json.dumps(updated,ensure_ascii=False,indent=2),encoding='utf-8')
            os.replace(temp,DATA_FILE)
        except OSError as e:
            messagebox.showerror('저장 오류',str(e)); return
        self.records=updated
        self.refresh()
        self.status.set('전적 변경 완료 — 이전 기록 자동 백업됨')

    def edit_record(self):
        i=self.selected_index()
        if i is None: return
        r=self.records[i]
        duration=simpledialog.askinteger('플레이 시간 수정','플레이 시간 (분)',initialvalue=r['duration'],minvalue=1,parent=self.root)
        if duration is None: return
        value=simpledialog.askinteger('배낭 가치 수정','배낭 장비 가치',initialvalue=r['value'],minvalue=0,parent=self.root)
        if value is None: return
        updated=list(self.records)
        updated[i]=dict(r,duration=duration,value=value)
        self.apply_records(updated)

    def delete_record(self):
        i=self.selected_index()
        if i is None: return
        if messagebox.askyesno('기록 삭제','선택한 기록을 삭제할까요? 이전 기록은 자동 백업됩니다.',parent=self.root):
            self.apply_records([r for j,r in enumerate(self.records) if j!=i])

    def reset_records(self):
        if self.monitoring:
            messagebox.showinfo('안내','기록 중지 또는 자동 저장 완료 후 이용하세요.'); return
        if not self.records:
            messagebox.showinfo('안내','초기화할 기록이 없습니다.'); return
        if messagebox.askyesno('전체 초기화',f'전체 {len(self.records)}판의 기록을 초기화할까요? 이전 기록은 자동 백업됩니다.',parent=self.root):
            self.apply_records([])

    def check_update(self, manual=True):
        if self.update_busy or self.monitoring or (self.vault.stop and not self.vault.stop.is_set()):
            if manual: messagebox.showinfo('업데이트','기록 또는 금고 감지를 중지한 뒤 확인하세요.')
            return
        self.update_busy=True
        def work():
            try:
                config=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'update_repo.txt'
                result=updater.latest(updater.repository(config))
                self.root.after(0,lambda: done(result,None))
            except Exception as exc:
                self.root.after(0,lambda e=str(exc): done(None,e))
        def done(result,error):
            self.update_busy=False
            if error:
                if manual: messagebox.showerror('업데이트',error)
                return
            if not result:
                if manual: messagebox.showinfo('업데이트','최신 버전입니다.')
                return
            if self.monitoring or (self.vault.stop and not self.vault.stop.is_set()): return
            if not messagebox.askyesno('업데이트',f'{result[0]} 업데이트를 다운로드하고 설치할까요?'): return
            self.update_busy=True
            def fetch():
                try:
                    path=updater.download(result)
                    self.root.after(0,lambda: install(path))
                except Exception as exc:
                    self.root.after(0,lambda e=str(exc): failed(e))
            def failed(error):
                self.update_busy=False
                messagebox.showerror('업데이트',error)
            def install(path):
                self.update_busy=False
                if self.monitoring or (self.vault.stop and not self.vault.stop.is_set()):
                    messagebox.showinfo('업데이트','기록 종료 후 다시 업데이트하세요.')
                    return
                try:
                    import subprocess
                    subprocess.Popen([str(path)])
                    self.root.destroy()
                except Exception as exc: failed(str(exc))
            threading.Thread(target=fetch,daemon=True).start()
        threading.Thread(target=work,daemon=True).start()

    def export_csv(self):
        if not self.records:
            messagebox.showinfo('안내', '내보낼 기록이 없습니다.'); return
        path = filedialog.asksaveasfilename(defaultextension='.csv', initialfile='DMZ_전적기록.csv', filetypes=[('CSV 파일','*.csv')])
        if not path: return
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f); writer.writerow(['날짜','플레이 시간(분)','배낭 장비 가치','결과'])
            for r in self.records: writer.writerow([r['date'],r['duration'],r['value'],r.get('result','탈출 성공')])
        messagebox.showinfo('완료', 'CSV 파일을 저장했습니다.')

def main(smoke=False):
    root = tk.Tk()
    try: ttk.Style().theme_use('vista')
    except Exception: pass
    try:
        root.iconbitmap(str(Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "dmz.ico"))
    except tk.TclError:
        pass
    App(root)
    if smoke:
        root.after(800, root.destroy)
    root.mainloop()
