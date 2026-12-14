"""Build portable local release files. Never creates a repository or uploads data."""
import argparse
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import tempfile
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from deposit_renewal import __version__
from deposit_renewal.updates import (FLAGS, MAC_ROOT, PIN, REPO, canonical, extract,
                                     file_hash, root_in, target, verify)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TARGETS = ("windows-x86_64","macos-arm64","macos-x86_64","linux-x86_64","linux-arm64")
KEY = ROOT/".local"/"release.dpapi"


def protect(data, *, decrypt=False):
    """Current Windows account only. No private key enters an archive or build log."""
    class Blob(ctypes.Structure):
        _fields_ = [("size",ctypes.c_uint32),("data",ctypes.c_void_p)]
    source = ctypes.create_string_buffer(data)
    inp = Blob(len(data),ctypes.addressof(source))
    out = Blob()
    api = ctypes.windll.crypt32
    fn = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not fn(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.data,out.size)
    finally:
        ctypes.memset(out.data,0,out.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def local_key():
    if os.name!="nt":
        raise RuntimeError("The protected signing key needs its original Windows account.")
    if not KEY.exists():
        if PIN.exists():
            raise RuntimeError("Missing signing key. Never silently change the pin.")
        KEY.parent.mkdir(exist_ok=True)
        with KEY.open("xb") as f:
            f.write(protect(Ed25519PrivateKey.generate().private_bytes_raw()))
    key = Ed25519PrivateKey.from_private_bytes(protect(KEY.read_bytes(),decrypt=True))
    public = key.public_key().public_bytes_raw().hex()
    if not PIN.exists():
        with PIN.open("x",encoding="ascii",newline="\n") as f:
            f.write(public+"\n")
    if PIN.read_text("ascii").strip()!=public:
        raise RuntimeError("Signing identity mismatch.")
    return key


def compile_exe(folder):
    path = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe = folder/"DepositRenewalLab.exe"
    subprocess.run([str(path),"/nologo","/target:winexe","/platform:x64","/optimize+",
                    "/out:"+str(exe),str(HERE/"Launcher.cs")],check=True,creationflags=FLAGS)
    return exe.read_bytes()


PRODUCT_SHOTS={f"docs/assets/{name}.png" for name in ("workspace","stress","assistant","calibration")}
DIAGRAMS={f"docs/assets/{name}-{lang}.svg" for lang in ("en","tr")
          for name in ("decision","architecture","harness")}
BADGES={f"docs/assets/badge-{name}.svg" for name in ("version","python","windows","license")}
DOC_ASSETS=PRODUCT_SHOTS | DIAGRAMS | BADGES
CHECKSUMS="SHA256SUMS"


def runtime_names():
    names = (HERE/"runtime-files.txt").read_text("utf8").splitlines()
    if not DOC_ASSETS | {"CHANGELOG.md", "LICENSE", "NOTICE", "DATA_RIGHTS.md", "start.py", "README.md", "README.tr.md"} <= set(names):
        raise ValueError("Incomplete runtime inventory")
    if len(set(n.casefold() for n in names)) != len(names):
        raise ValueError("Duplicate runtime path")
    approved_docs={"architecture","data","research","method","desktop","desk","workspace-ai","bridges","model-studio"}
    for name in names:
        if name.startswith("docs/") and name not in DOC_ASSETS | {f"docs/{k}.md" for k in approved_docs}:
            raise ValueError("Not a runtime document")
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", name) or any(
                not part or part.startswith(".") for part in name.split("/")):
            raise ValueError("Invalid runtime path")
    return names


# A backstop for accidental disclosure, in addition to the reviewed inventory.
PRIVATE = re.compile(
    rb"(?i)(?:[a-z]:[\\/]+users[\\/]+|/(?:users|home)/[^/ \n]+/|"
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
    rb"\b(?:sk-[\w-]{24,}|gh[pousr]_[\w-]{24,}|github_pat_[\w-]{24,}|AIza[\w-]{35})\b)"
)


def check_public(name, data):
    if name.lower().endswith((".db",".sqlite",".sqlite3",".dpapi",".env",".pem",".key")) or PRIVATE.search(data):
        raise ValueError(f"Review private content in {name}")


def compact_markdown(data):
    """Strip standalone repository illustrations and their empty disclosure blocks."""
    data=re.sub(rb"(?im)^[ \t]*!\[[^\]\n]*\]\((?:\.\.?/)*(?:docs/)?assets/[\w./-]+\.png\)[ \t]*\r?$",b"",data)
    return re.sub(rb"(?s)<details>\s*<summary>[^<]+</summary>\s*</details>",b"",data)


def files_for(os_id, public, exe=None):
    prefix = MAC_ROOT if os_id.startswith("macos-") else ""
    names = runtime_names()
    files = {}
    for name in names:
        path = ROOT/name
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Invalid source path")
        data=path.read_bytes()
        check_public(name, data)
        if name.endswith(".md"):
            # Both guides and the exact reviewed images ship for offline reading.
            if name not in ("README.md","README.tr.md"):
                data=compact_markdown(data)
            # Source-only links become readable references in the smaller runtime ZIP.
            data=re.sub(rb"\[([^\]]+)\]\(((?:\.\./)?(?:tests|\.github|release_tools)/[^)]+)\)",
                        rb"\1 (`\2`)",data)
        files[prefix+name] = data
    files[prefix+"deposit_renewal/release.pub"] = (public.hex()+"\n").encode()
    if os_id.startswith("windows-"):
        if not exe:
            raise ValueError("Compile the native shim on Windows")
        files["DepositRenewalLab.exe"]=exe
    elif prefix:
        base = "Deposit Renewal Lab.app/Contents/"
        files[base+"MacOS/DepositRenewalLab"] = (HERE/"run.sh").read_bytes()
        files[base+"Info.plist"] = plistlib.dumps(dict(CFBundleName="Deposit Renewal Lab",
            CFBundleIdentifier="io.github.canyrtcn.depositrenewallab",CFBundleExecutable="DepositRenewalLab",
            CFBundlePackageType="APPL",CFBundleShortVersionString=__version__,CFBundleVersion=__version__,
            NSHighResolutionCapable=True))
    else:
        for name in ("run.sh","install-menu.sh","menu.desktop"):
            files[name]=(HERE/name).read_bytes()
    return files


def sign_build(folder, os_id, files, key, version=__version__):
    archive = folder/("lab-"+os_id+".zip")
    with zipfile.ZipFile(archive,"x") as z:
        for name,data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system=3
            executable=name.endswith((".sh",".exe","MacOS/DepositRenewalLab"))
            info.external_attr=(stat.S_IFREG | (0o755 if executable else 0o644))<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)
    doc = dict(repo=REPO,target=os_id,version=version,size=archive.stat().st_size,
               unpacked=sum(map(len,files.values())),sha256=file_hash(archive),
               files={k:sha256(v).hexdigest() for k,v in files.items()},
               notes="OpenCode Go session and tool routing, isolated CLI checks and illustrated English and Turkish guides.")
    raw = canonical({"release":doc,"signature":key.sign(canonical(doc)).hex()})
    with archive.with_suffix(".json").open("xb") as f:
        f.write(raw)
    return archive, verify(raw,key.public_key().public_bytes_raw(),os_id)


def smoke(folder, os_id):
    root = root_in(folder,os_id)
    if os_id.startswith("windows"):
        exe=folder/"DepositRenewalLab.exe"
    elif os_id.startswith("macos"):
        exe=root.parent/"MacOS/DepositRenewalLab"
    else:
        exe=root/"run.sh"
    subprocess.run([str(exe),"--self-test"],timeout=45,check=True,creationflags=FLAGS)
    print("clean extracted package --self-test exit=0",os_id)


def checksum_bytes(folder, targets):
    names=sorted(f"lab-{target}.{ext}" for target in targets for ext in ("json","zip"))
    return "".join(f"{file_hash(folder/name)}  {name}\n" for name in names).encode("ascii")


def build(output, key, targets):
    output.mkdir(parents=True,exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Choose an empty output directory to avoid stale files")
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        exe = compile_exe(Path(tmp)) if "windows-x86_64" in targets else None
        for os_id in targets:
            files = files_for(os_id,key.public_key().public_bytes_raw(),exe)
            archive,doc=sign_build(Path(tmp),os_id,files,key)
            unpacked=Path(tmp)/("Temiz kurulum İğdır "+os_id)
            extract(archive,unpacked,doc)
            if os_id == target():
                smoke(unpacked,os_id)
                unpacked.rename(Path(tmp)/"portable")
            print(archive.name,doc["size"],doc["unpacked"],doc["sha256"])
        work=Path(tmp)
        (work/CHECKSUMS).write_bytes(checksum_bytes(work,targets))
        for path in sorted(work.iterdir()):
            if path.name=="portable" or path.suffix in (".zip",".json") or path.name==CHECKSUMS:
                path.rename(output/path.name)
        print(CHECKSUMS,2*len(targets),"digests")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-sign",action="store_true",help="Use Windows DPAPI identity. Default is ephemeral CI.")
    parser.add_argument("--all",action="store_true")
    parser.add_argument("--output",type=Path,default=ROOT/"dist"/__version__)
    opts=parser.parse_args()
    if not opts.local_sign and not opts.output.resolve().name.endswith("-ci"):
        parser.error("Use a separate *-ci output for ephemeral signatures.")
    build(opts.output.resolve(),local_key() if opts.local_sign else Ed25519PrivateKey.generate(),
          TARGETS if opts.all else [target()])
