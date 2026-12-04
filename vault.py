import re, csv, json, threading, queue, time, uuid, os
from datetime import datetime
from collections import Counter
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from PIL import Image, ImageOps, ImageFilter
import ocr_engine

def crop(im, box):
    return im.crop(tuple(round(v*im.size[i%2]) for i,v in enumerate(box)))

def cyan(p):
    r,g,b=p
    return g>95 and b>110 and g-r>35 and b-r>45 and b>=g*.95

def success(im):
    # Check each of the twelve fixed game UI buttons independently.
    hits=0
    for y in (.318,.413,.508,.603):
        for x in (.448,.500,.552):
            patch=crop(im,(x-.019,y-.033,x+.019,y+.033)).convert('RGB').resize((32,32))
            if sum(map(cyan,patch.getdata()))/1024>.12: hits+=1
    return hits>=11

def read_code(im):
    raw=crop(im,(.443,.207,.557,.257)).convert('RGB')
    mask=Image.new('L',raw.size); mask.putdata([0 if cyan(p) else 255 for p in raw.getdata()])
    mask=mask.filter(ImageFilter.MinFilter(3)).resize((mask.width*3,mask.height*3))
    text=ocr_engine.image_to_string(ImageOps.expand(mask,20,255),config='--psm 7 -c tessedit_char_whitelist=0123456789')
    text=re.sub(r'\s','',text)
    return text if re.fullmatch(r'[0-9]{4}',text) else None

def region(im):
    raw=crop(im,(.50,.055,.58,.083)).convert('L')
    return ' '.join(ocr_engine.image_to_string(ImageOps.autocontrast(raw).resize((raw.width*4,raw.height*4)),lang='kor',config='--psm 7').split()).strip('| ').strip()

class Vault:
    def __init__(self,app,folder):
        self.app=app; self.folder=folder/'vault'; self.folder.mkdir(exist_ok=True)
        self.path=self.folder/'records.json'; self.rows=[]; self.window=None; self.stop=None; self.events=queue.Queue(); self.frames=queue.Queue(maxsize=1)
        if self.path.exists():
            try: self.rows=json.loads(self.path.read_text(encoding='utf-8'))
            except Exception: self.load_error=True
        self.status=tk.StringVar(value='감지 중지'); self.app.root.after(200,self.poll)
    def save(self):
        if getattr(self,'load_error',False): raise ValueError('기존 금고 기록 파일을 읽을 수 없습니다.')
        tmp=self.path.with_suffix('.tmp'); tmp.write_text(json.dumps(self.rows,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(self.path)
    def start(self):
        if self.stop is not None and not self.stop.is_set(): return
        self.stop=threading.Event(); self.frames=queue.Queue(maxsize=1); self.status.set('감지 중'); threading.Thread(target=self.worker,args=(self.stop,self.frames),daemon=True).start(); self.app.ensure_capture()
    def halt(self):
        if self.stop: self.stop.set()
        self.status.set('감지 중지'); self.app.release_capture()
    def worker(self,stop,frames):
        latched=False; misses=0
        try:
            while not stop.is_set():
                try: im,stamp=frames.get(timeout=.3)
                except queue.Empty: continue
                if isinstance(im,Exception): raise im
                if not success(im):
                    misses+=1
                    if misses>=3: latched=False
                    continue
                misses=0
                if latched: continue
                code=read_code(im)
                if not code: continue
                latched=True
                try: loc=region(im)
                except Exception: loc=''
                if not stop.is_set(): self.events.put((stop,code,loc,stamp,crop(im,(.42,.19,.58,.65))))
        except Exception as e: self.events.put((stop,str(e)))
    def poll(self):
        while True:
            try: event=self.events.get_nowait()
            except queue.Empty: break
            if event[0] is not self.stop: continue
            if len(event)==2: self.halt(); self.status.set('오류: '+event[1]); continue
            if self.stop.is_set(): continue
            _,code,loc,stamp,im=event
            name=uuid.uuid4().hex+'.png'
            try:
                im.save(self.folder/name); self.rows.append(dict(date=datetime.fromtimestamp(stamp).strftime('%Y-%m-%d %H:%M:%S'),code=code,region=loc,image=name)); self.save(); self.refresh()
            except Exception as e: self.status.set('저장 오류: '+str(e))
        self.app.root.after(200,self.poll)
    def show(self):
        if self.window and self.window.winfo_exists(): self.window.lift(); return
        w=self.window=tk.Toplevel(self.app.root); w.title('금고 암호 / CLASSIC OPS'); w.geometry('900x680'); w.configure(bg='#171915')
        bar=ttk.Frame(w,padding=8); bar.pack(fill='x'); ttk.Button(bar,text='감지 시작',command=self.start).pack(side='left'); ttk.Button(bar,text='중지',command=self.halt).pack(side='left'); ttk.Label(bar,textvariable=self.status).pack(side='left',padx=10)
        self.tree=ttk.Treeview(w,columns=('date','code','region'),show='headings',height=9)
        for key,title in [('date','기록 시간'),('code','암호'),('region','지역')]: self.tree.heading(key,text=title)
        self.tree.pack(fill='both',expand=True,padx=10)
        bar=ttk.Frame(w,padding=8); bar.pack(fill='x')
        for title,cmd in [('수정',self.edit),('삭제',self.delete),('이미지 보기',self.view),('CSV 내보내기',self.export)]: ttk.Button(bar,text=title,command=cmd).pack(side='left')
        self.stats=ttk.Label(w,justify='left',font=('Consolas',11)); self.stats.pack(anchor='w',padx=12,pady=8); self.refresh()
    def refresh(self):
        if not self.window or not self.window.winfo_exists(): return
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows): self.tree.insert('', 'end',iid=str(i),values=(r['date'],r['code'],r['region']))
        codes=[r['code'] for r in self.rows]; counts=Counter(codes); digits=Counter(''.join(codes)); lines=[f'총 {len(codes)}건 / 고유 {len(counts)}개 / 중복 {len(codes)-len(counts)}건','숫자    전체   1자리  2자리  3자리  4자리']
        for d in '0123456789': lines.append(f'{d:>4} {digits[d]:>7}'+''.join(f'{sum(c[p]==d for c in codes):>7}' for p in range(4)))
        self.stats.config(text='\n'.join(lines))
    def selected(self):
        s=self.tree.selection(); return int(s[0]) if s else None
    def edit(self):
        i=self.selected()
        if i is None: return
        r=self.rows[i]; code=simpledialog.askstring('수정','4자리 암호',initialvalue=r['code'],parent=self.window)
        if code is None or not re.fullmatch('[0-9]{4}',code): return
        loc=simpledialog.askstring('수정','지역',initialvalue=r['region'],parent=self.window)
        if loc is None: return
        r.update(code=code,region=loc); self.save(); self.refresh()
    def delete(self):
        i=self.selected()
        if i is not None and messagebox.askyesno('삭제','선택 기록을 삭제할까요?',parent=self.window): self.rows.pop(i); self.save(); self.refresh()
    def view(self):
        i=self.selected()
        if i is not None: os.startfile(str(self.folder/self.rows[i]['image']))
    def export(self):
        p=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')],parent=self.window)
        if p:
            with open(p,'w',encoding='utf-8-sig',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=['date','code','region','image']); writer.writeheader(); writer.writerows(self.rows)
