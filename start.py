"""Stable entry point shared by the three native launchers. Start with -I -B."""
from pathlib import Path
import os
import sys
import tempfile

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
sys.dont_write_bytecode = True


def main(args):
    from deposit_renewal import __version__
    from deposit_renewal.launcher import Controller, self_test, study_worker
    from deposit_renewal.workspace import DB, data_home, read_small, single_instance

    if args == ["--self-test"]:
        with tempfile.TemporaryDirectory(prefix="DRL test ") as tmp:
            self_test(Path(tmp),__version__)
        return 0
    if len(args)==3 and args[0]=="--probe":
        self_test(Path(args[1]),args[2])
        return 0
    if args == ["--study"]:
        study_worker()
        return 0
    if args and args not in (["--active"],["--native"]):
        return 2
    from deposit_renewal.updates import Updater, FLAGS, version
    import subprocess
    home = data_home()
    marker = home/"active"
    if args != ["--active"] and marker.exists():
        try:
            active = read_small(marker).decode("ascii")
            root = Updater(home,home/DB).resolve(active) if version(active)>version(__version__) else None
        except Exception:
            from tkinter import messagebox
            messagebox.showerror("Deposit Renewal Lab",
                "Etkin sürüm doğrulanamadı. Veri yazımı engellendi. İmzalı paketi ve yedeklerinizi denetleyin.")
            return 1
        if root:
            return subprocess.call([sys.executable,"-I","-B","-X","utf8",str(root/"start.py"),"--active"],
                                   cwd=root,creationflags=FLAGS)
    with single_instance(home) as owned:
        if owned:
            if args==["--native"] and os.getenv("DRL_HEADLESS")!="1":
                from deposit_renewal.desktop import run
            else:
                from deposit_renewal.center import run
            control = Controller(home)
            try:
                run(control)
            finally:
                control.stop()
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] in (["--probe"],["--self-test"],["--study"]):
        sys.exit(main(sys.argv[1:]))
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        if os.getenv("DRL_HEADLESS")=="1":
            raise
        from tkinter import messagebox
        messagebox.showerror("Deposit Renewal Lab",
            "Başlatılamadı. Python 3.12, Tk, web bağımlılıkları ve kullanıcı dizini izinlerini denetleyin.")
        sys.exit(1)
