"""Tk control panel. Keep blocking operations, including updates, off the event loop."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .launcher import StudyJob
from .runtime import open_view
from .tables import Invalid
from .workspace import MARGIN

MODES = {"Çalışma alanı":"institution", "Araştırma":"study", "Yerel API":"api"}
HELP = {
    "institution":"Kalıcı karar deposu. Seçtiğiniz bağlantı, karar ekranında okumayı onaylayınca kullanılır.",
    "study":"TCMB örneğini veya iki CSV arşivini inceleyin. Çalışma karar motorundan bağımsızdır.",
    "api":"Kalıcı depo ve seçili kaynak. Tarayıcı açılmaz. Adresi aşağıdaki alandan kopyalayabilirsiniz."
}
CONFIG = {"Kurum profilleri":"profiles.json","Eşlemeler":"mappings.json","Bağlantılar":"sources.toml"}


def describe_error(exc):
    if isinstance(exc,Invalid):
        return str(exc)
    if isinstance(exc,ImportError):
        return "Eksik bileşen var. Tanı ekranında bağımlılıkları kontrol edin."
    if isinstance(exc,PermissionError):
        return "Dosya izni yok. Yazılabilir bir kullanıcı dizini seçin."
    if isinstance(exc,FileExistsError):
        return "Dosya zaten var. Yeni bir ad seçin."
    if isinstance(exc,OSError) and getattr(exc,"errno",None) in (48,98,10048):
        return "Port kullanımda. Otomatik seçim için 0 girin."
    if isinstance(exc,ValueError):
        return "Seçilen ayarların biçimini ve sınırlarını kontrol edin."
    return "İşlem tamamlanamadı. Dosya kilidini, bağlantıyı ve Tanı ekranını kontrol edin."


def write_report(path, data):
    with path.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)


EN = {
    "Çalışma alanı":"Workspace","Araştırma":"Research","Yerel API":"Local API",
    "Kurum profili":"Profile","Kaynak":"Source","Eşleme":"Mapping","Port  ·  0 otomatik":"Port  ·  0 automatic",
    "Mevduat CSV":"Deposit CSV","Seri":"Series","Son cuma":"Last Friday","Kesim zamanı":"Cutoff",
    "Başlat":"Start","Aç":"Open","Durdur":"Stop","Sonucu kaydet":"Save results","İçe aktar":"Import",
    "Yedekle":"Back up","Tanı":"Diagnostics","Güncellemeyi denetle":"Check updates","Çıkış":"Quit",
    "İçe aktarılacak ayar türü":"Import type","Kapalı":"Stopped","Hazır":"Ready",
    "Boş dosya seçimi kayıtlı deneyi çalıştırır.":"Leave both files empty to use the bundled study.",
    "Nasıl kullanılır":"How to use","TCMB örneğine dön":"Use CBRT sample","Dosya veya JSON":"File or JSON","Otomatik":"Automatic",
    "Kurum profilleri":"Profiles","Eşlemeler":"Mappings","Bağlantılar":"Connections",
    HELP["institution"]:"Start the workspace to review offers with the integrated decision assistant.",
    HELP["study"]:"Run the weekly study with bundled data or two CSV files.",
    HELP["api"]:"Start only the local API and copy the address below."
}


class Panel:
    def __init__(self, root, controller, pool):
        self.root, self.engine, self.pool = root, controller, pool
        self.en=True
        self.busy = self.job = self.report = None
        self.closing = False
        self.status = tk.StringVar(value="Kapalı")
        self.url = tk.StringVar()
        self.mode = tk.StringVar(value="institution")
        self.hint = tk.StringVar()
        root.title("Deposit Renewal Lab")
        root.columnconfigure(0,weight=1)
        bar = tk.Frame(root,bg="#191d23",padx=22,pady=15)
        bar.grid(sticky="ew")
        tk.Label(bar,text="Deposit Renewal Lab",font=("TkDefaultFont",15,"bold"),
                 bg="#191d23",fg="white").pack(side="left")
        tk.Label(bar,text="v"+__version__,fg="#f7f7f8",bg="#191d23").pack(side="right")
        body = ttk.Frame(root,padding=(22,16))
        body.grid(sticky="nsew")
        body.columnconfigure(0,weight=1)
        modes = ttk.Frame(body)
        modes.grid(sticky="ew")
        self.radios=[]
        for title,mode in MODES.items():
            button=ttk.Radiobutton(modes,text=title,value=mode,variable=self.mode,command=self.refresh)
            button.pack(side="left",padx=(0,15))
            self.radios.append(button)
        ttk.Label(body,textvariable=self.hint,wraplength=530).grid(sticky="w",pady=(10,14))
        self.inputs=ttk.Frame(body)
        self.inputs.grid(row=2,column=0,sticky="ew")
        self.inputs.columnconfigure(1,weight=1)
        self.fields={}
        for i,title in enumerate(("Kurum profili","Kaynak","Eşleme")):
            ttk.Label(self.inputs,text=title).grid(row=i,column=0,sticky="w",pady=5,padx=(0,16))
            box=ttk.Combobox(self.inputs,state="readonly",width=36)
            box.grid(row=i,column=1,sticky="ew")
            self.fields[title]=box
        ttk.Label(self.inputs,text="Port  ·  0 otomatik").grid(row=3,column=0,sticky="w",pady=5,padx=(0,16))
        self.port=ttk.Entry(self.inputs,width=9)
        self.port.insert(0,"0")
        self.port.grid(row=3,column=1,sticky="w")
        self.study=ttk.Frame(body)
        self.study.grid(row=2,column=0,sticky="ew")
        self.study.columnconfigure(1,weight=1)
        self.csv={}
        for i,(name,title) in enumerate((("deposit","Mevduat CSV"),("repo","Repo CSV"))):
            value=tk.StringVar()
            self.csv[name]=value
            def pick(v=value):
                path=filedialog.askopenfilename(filetypes=[("CSV","*.csv")])
                if path:
                    v.set(path)
            ttk.Button(self.study,text=title,command=pick).grid(row=i,column=0,sticky="ew")
            ttk.Entry(self.study,textvariable=value,state="readonly").grid(row=i,column=1,sticky="ew")
        self.code=ttk.Combobox(self.study,values=["TP.TRYTAS.MT02","TP.TRY.MT02"],state="readonly")
        self.code.current(0)
        self.through=ttk.Entry(self.study)
        self.through.insert(0,"2026-12-04")
        self.cutoff=ttk.Entry(self.study)
        self.cutoff.insert(0,"2026-12-12T23:10:31+03:00")
        for i,(title,box) in enumerate((("Seri",self.code),("Son cuma",self.through),("Kesim zamanı",self.cutoff)),2):
            ttk.Label(self.study,text=title).grid(row=i,column=0,sticky="w")
            box.grid(row=i,column=1,sticky="ew")
        ttk.Button(self.study,text="TCMB örneğine dön",command=self.reset_study).grid(row=5,column=0)
        ttk.Label(self.study,text="Boş dosya seçimi kayıtlı deneyi çalıştırır.").grid(row=5,column=1)
        self.actions={}
        for row, pairs in [
                (3,[("Başlat",self.start),("Aç",self.open),("Durdur",self.stop),("Sonucu kaydet",self.save)]),
                (7,[("İçe aktar",self.load),("Yedekle",self.backup),("Tanı",self.diagnostics),
                    ("Güncellemeyi denetle",self.check)])]:
            line=ttk.Frame(body)
            line.grid(row=row,column=0,sticky="w",pady=(14,8))
            for label,cmd in pairs:
                btn=ttk.Button(line,text=label,command=cmd)
                btn.pack(side="left",padx=(0,6))
                self.actions[label]=btn
        ttk.Label(body,textvariable=self.status,wraplength=530,foreground="#09635b").grid(row=4,sticky="w")
        ttk.Entry(body,textvariable=self.url,state="readonly").grid(row=5,sticky="ew",pady=6)
        ttk.Separator(body).grid(row=6,sticky="ew")
        self.kind=ttk.Combobox(body,state="readonly",values=list(CONFIG))
        self.kind.current(0)
        self.kind.grid(row=8,sticky="w")
        ttk.Label(body,text="İçe aktarılacak ayar türü").grid(row=8,sticky="e")
        ttk.Label(body,text=str(controller.home),wraplength=530).grid(row=9,sticky="w",pady=(12,2))
        ttk.Button(body,text="Çıkış",command=self.exit).grid(row=10,sticky="e")
        ttk.Button(body,text="Nasıl kullanılır",command=self.help).grid(row=10,sticky="w")
        self.switch=ttk.Button(body,text="TR",command=self.language)
        self.switch.grid(row=10)
        self.labels={}
        def register(parent):
            for child in parent.winfo_children():
                if isinstance(child,(ttk.Label,ttk.Button,ttk.Radiobutton)):
                    title=str(child.cget("text"))
                    if title in EN:
                        self.labels[child]=title
                register(child)
        register(body)
        root.protocol("WM_DELETE_WINDOW",self.exit)
        self.en=False
        self.language()
        self.reload()
        self.poll_focus()

    def word(self,title):
        return EN.get(title,title) if self.en else title

    def language(self):
        if self.busy:
            return
        self.en=not self.en
        self.switch.configure(text="TR" if self.en else "EN")
        for widget,title in self.labels.items():
            widget.configure(text=self.word(title))
        self.kind.configure(values=[self.word(k) for k in CONFIG])
        self.kind.current(0)
        self.status.set(self.word("Hazır" if self.engine.endpoint else "Kapalı"))
        self.reload()

    def help(self):
        messagebox.showinfo(self.word("Nasıl kullanılır"),
            "Select a profile and Start. Check rates and capacity in the workspace, then ask the assistant to compare offers. Stop before switching profiles." if self.en else
            "Profil seçip Başlat düğmesine basın. Çalışma alanında faiz ve kapasiteyi denetleyin. Asistandan teklifleri karşılaştırmasını isteyin. Profil değişiminden önce hizmeti durdurun.")

    def reset_study(self):
        for var in self.csv.values():
            var.set("")

    def poll_focus(self):
        signal=self.engine.home/"focus"
        if signal.exists():
            signal.unlink(missing_ok=True)
            self.root.deiconify()
            self.root.lift()
        self.root.after(500,self.poll_focus)

    def reload(self):
        try:
            data=self.engine.catalog()
            for widget, items, key in zip(self.fields.values(),
                    [data["profiles"],[self.word("Dosya veya JSON"),*data["aliases"]],[self.word("Otomatik"),*data["mappings"]]],
                    ["profile","source","mapping"]):
                widget.configure(values=items)
                value=data["last"].get(key)
                widget.current(items.index(value) if value in items else 0)
        except Exception as e:
            self.status.set(describe_error(e))
        self.refresh()

    def refresh(self):
        mode=self.mode.get()
        self.hint.set(self.word(HELP[mode]))
        study=mode=="study"
        (self.study if study else self.inputs).grid()
        (self.inputs if study else self.study).grid_remove()
        locked=bool(self.busy or self.engine.endpoint or self.engine.pending_restart)
        for r in self.radios:
            r.configure(state="disabled" if locked else "normal")
        for w in self.fields.values():
            w.configure(state="disabled" if locked else "readonly")
        self.port.configure(state="disabled" if locked else "normal")
        for w in self.study.winfo_children():
            w.state(["disabled" if locked else "!disabled"])
        for button in self.actions.values():
            button.configure(state="disabled" if locked else "normal")
        self.actions["Durdur"].configure(state="normal" if self.job or self.engine.endpoint and not self.busy else "disabled")
        self.actions["Aç"].configure(state="normal" if self.engine.endpoint and not self.busy else "disabled")
        self.actions["Sonucu kaydet"].configure(state="normal" if study and self.report and not locked else "disabled")
        self.actions["Tanı"].configure(state="disabled" if self.busy else "normal")

    def task(self,title,fn,done):
        if self.busy:
            return
        self.status.set(title+"…")
        self.busy=self.pool.submit(fn)
        self.refresh()
        def poll():
            if not self.busy.done():
                self.root.after(75,poll)
                return
            future,self.busy,self.job=self.busy,None,None
            try:
                done(future.result())
            except Exception as e:
                self.status.set(describe_error(e))
            self.refresh()
        self.root.after(75,poll)

    def start(self):
        mode=self.mode.get()
        if mode=="study":
            options={k:v.get() for k,v in self.csv.items()}
            if any(options.values()):
                if not all(options.values()):
                    self.status.set("İki CSV seçin veya TCMB örneğine dönün.")
                    return
                options.update(code=self.code.get(),through=self.through.get(),as_of=self.cutoff.get())
            else:
                options={}
            self.report=None
            self.job=StudyJob()
            self.task("Araştırma çalışıyor",lambda:self.job.run(options),self.finished)
            return
        raw=self.port.get()
        if not raw.isdecimal() or len(raw)>5 or int(raw)>65535:
            self.status.set("Port için 0–65535 arasında bir sayı girin.")
            return
        p,s,m=self.fields.values()
        args=(mode,p.get(),s.get() if s.current()>0 else "",m.get() if m.current()>0 else "",int(raw))
        def ready(endpoint):
            self.status.set(self.word("Hazır"))
            self.url.set(endpoint.url)
            if mode!="api" and not self.closing:
                self.open()
        self.task("Başlıyor",lambda:self.engine.start(*args),ready)

    def open(self):
        if not open_view(self.engine.endpoint,fragment="launch=workspace&lang="+("en" if self.en else "tr")):
            self.status.set("Hazır. Adresi kopyalayıp tarayıcınızda açın.")

    def stop(self):
        if self.job:
            self.job.cancel()
            return
        def stopped(_):
            self.status.set(self.word("Kapalı"))
            self.url.set("")
            self.reload()
        self.task("Durduruluyor",self.engine.stop,stopped)

    def finished(self,result):
        self.report=result
        state=result["forecast"]["status"]
        label="Geriye dönük inceleme · Gerçek zamanlı tahmin kapalı" if state=="blocked_latest_only" else state
        self.status.set(f"{result['card']['deposit_weeks']} hafta · {label}")

    def save(self):
        path=filedialog.asksaveasfilename(defaultextension=".json")
        if path:
            self.task("Kaydediliyor",lambda:write_report(Path(path),self.report),
                      lambda _:self.status.set("Araştırma kaydedildi."))

    def load(self):
        name=list(CONFIG.values())[self.kind.current()]
        path=filedialog.askopenfilename(filetypes=[("Ayar","*"+Path(name).suffix)])
        if not path:
            return
        if name=="sources.toml" and not messagebox.askyesno("Bağlantılar",
                "Yalnız güvendiğiniz yapılandırmaları kullanın. Kayıtlı bağlantı listesi değiştirilsin mi?"):
            return
        def imported(_):
            self.status.set("Ayarlar içe aktarıldı.")
            self.reload()
        self.task("Doğrulanıyor",lambda:self.engine.import_file(name,Path(path)),imported)

    def backup(self):
        self.task("Yedekleniyor",self.engine.save_backup,lambda p:self.status.set("Doğrulanan yedek · "+str(p)))

    def diagnostics(self):
        def show(data):
            self.status.set("Hazır" if self.engine.endpoint else "Kapalı")
            messagebox.showinfo("Tanı",json.dumps(data,ensure_ascii=False,indent=2))
        self.task("Tanı",self.engine.diagnose,show)

    def check(self):
        def confirm(plan):
            self.status.set("Sürüm güncel." if plan is None else "Yeni sürüm bulundu.")
            if not plan or self.closing:
                return
            doc=plan.doc
            if messagebox.askyesno("İmzalı güncelleme",f"v{doc['version']} · {doc['size']:,} bayt\n"
                    f"Gerekli boş alan {(plan.space+MARGIN)/2**20:.1f} MiB\n\n{doc['notes']}\n\n"
                    "Yedek oluşturup yeni sürümü kurmak istiyor musunuz?"):
                self.task("Doğrulanıyor ve kuruluyor",self.engine.install,
                          lambda p:self.status.set("Kuruldu. Çıkıp yeniden başlatın. Yedek · "+str(p)))
        self.task("GitHub sürümleri denetleniyor",self.engine.check,confirm)

    def exit(self):
        self.closing=True
        if self.busy:
            if self.job:
                self.job.cancel()
            self.root.after(200,self.exit)
        elif self.engine.endpoint:
            self.task("Kapatılıyor",self.engine.stop,lambda _:self.root.after_idle(self.root.destroy))
        else:
            self.root.destroy()


def run(controller):
    root=tk.Tk()
    with ThreadPoolExecutor(max_workers=1,thread_name_prefix="drl-control") as pool:
        Panel(root,controller,pool)
        root.mainloop()
