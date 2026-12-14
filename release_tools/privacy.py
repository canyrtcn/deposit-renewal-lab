"""Local release hygiene. Never log matched values. Run before handoff with a staged tree."""
import os
import re
import subprocess
import zipfile

from deposit_renewal import __version__
from .build import ROOT, TARGETS, CHECKSUMS, check_public, runtime_names
from .verify import artifacts


def git(*args):
    return subprocess.check_output(["git", *args],cwd=ROOT)


def check(name, data):
    lowered = name.casefold()
    parts = lowered.split("/")
    if (set(parts) & {".git",".local","credentials","__pycache__",".venv","node_modules"}
            or any(p.startswith(".env") for p in parts)
            or lowered.endswith((".log",".db",".sqlitedb",".sqlite",".sqlite3",".dpapi",".pfx",
                                 ".key",".pem",".p12",".bak",".pyc",".lock",".zip",".ps1",
                                 ".7z",".rar",".tar",".gz",".xz",".tgz",".bz2",".jar",".whl",".cab"))
            or "sources.local." in lowered or "id_rsa" in lowered):
        raise ValueError("Unexpected local artifact")
    if data.startswith((b"PK\x03\x04",b"7z\xbc\xaf\x27\x1c",b"Rar!\x1a",b"\x1f\x8b\x08")) or data[257:262]==b"ustar":
        raise ValueError("Unreviewed embedded archive")
    check_public(name, data)
    for key in ("USERPROFILE","HOME","USERNAME","COMPUTERNAME"):
        token=os.getenv(key,"")
        if len(token)<5:
            continue
        for encoding in ("utf8","utf-16-le"):
            if re.search(rb"(?<![a-zA-Z0-9])"+re.escape(token.encode(encoding))+rb"(?![a-zA-Z0-9])",
                         data+name.encode("utf8"), re.I):
                raise ValueError("Local environment identifier")
    if name.endswith(".png"):
        offset=8
        while offset+12<=len(data):
            kind=data[offset+4:offset+8]
            if kind not in {b"IHDR",b"IDAT",b"IEND",b"sRGB",b"pHYs",b"gAMA",b"cHRM",b"PLTE",b"tRNS"}:
                raise ValueError("Unreviewed PNG metadata")
            offset+=12+int.from_bytes(data[offset:offset+4],"big")
        if offset!=len(data) or data[-8:-4]!=b"IEND":
            raise ValueError("Unexpected PNG content")
        return
    if name.endswith(".exe"):
        data+=data.replace(b"\0",b"")
    rules={
        "personal path":rb"(?i)\b[a-z]:[\\/]+(?:users|documents and settings|[^\\/\r\n\x22\x27]+)[\\/]",
        "contact address":rb"(?i)\b[\w.+-]+@[\w.-]+\.(?:com|org|net|edu|tr|io|me|dev|co|uk)\b",
        "phone":rb"(?<!\w)(?:\+\d{1,3}[ -]?)?(?:\(\d{3}\)|05\d\d)[ -]\d{3}[ -]\d{2}[ -]\d{2}\b",
        "token":rb"(?i)\b(?:xox[baprs]-[\w-]{16,}|AKIA[A-Z0-9]{16}|eyJ[\w-]{12,}\.[\w-]{10,}\.[\w-]{10,}|bearer\s+[\w.-]{24,})\b",
        "embedded auth":rb"(?i)https?://[^\s/:\x22\x27]+:[^\s/@\x22\x27]+@",
        "literal credential":rb"""(?i)\b(?:password|secret|api_key|access_token|refresh_token)\s*[:=]\s*["'][a-z0-9/+._-]{20,}["']""",
    }
    for reason,expr in rules.items():
        if re.search(expr,data):
            raise ValueError(reason)


def distribution_folder(root):
    """Require exactly one complete, canonical local release before reading its archives."""
    if root.is_symlink() or root.is_junction() or not root.is_dir():
        raise ValueError("Missing or linked distribution")
    if root.name != __version__:
        if {p.name for p in root.iterdir()} != {__version__}:
            raise ValueError("Review extra files or older builds in distribution root")
        root=root/__version__
    if root.is_symlink() or root.is_junction() or not root.is_dir():
        raise ValueError("Invalid release folder")
    expected={CHECKSUMS} | {f"lab-{target}.{ext}" for target in TARGETS for ext in ("json","zip")}
    if {p.name for p in root.iterdir()} != expected | {"portable"}:
        raise ValueError("Unexpected distribution inventory")
    if any(p.is_symlink() or p.is_junction() for p in root.rglob("*")):
        raise ValueError("Unreviewed distribution link")
    if not (root/"portable").is_dir() or not all((root/n).is_file() for n in expected):
        raise ValueError("Invalid distribution file types")
    return root


def audit(directory=None):
    indexed={p.decode() for p in git("ls-files","-z").split(b"\0") if p}
    if not indexed:
        raise ValueError("Empty Git index")
    disk=set()
    for item in ROOT.iterdir():
        if item.name in {".git",".local","dist"}:
            continue
        for path in [item, *item.rglob("*")]:
            if path.is_symlink() or path.is_junction():
                raise ValueError("Unreviewed filesystem link")
            if path.is_file():
                disk.add(path.relative_to(ROOT).as_posix())
    if disk!=indexed:
        raise ValueError(f"Git and disk disagree on {len(disk ^ indexed)} entries")
    allow=set(runtime_names())|{"deposit_renewal/release.pub",".gitignore",".gitattributes",".github/workflows/verify.yml"}
    # One Git process handles all blobs. Never emit the contents in the report.
    objects={}
    with subprocess.Popen(["git","cat-file","--batch"],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for name in sorted(indexed):
            proc.stdin.write((":"+name+"\n").encode())
            proc.stdin.flush()
            size=int(proc.stdout.readline().split()[-1])
            objects[name]=proc.stdout.read(size)
            if proc.stdout.read(1)!=b"\n":
                raise ValueError("Incomplete Git object")
        proc.stdin.close()
    for name in sorted(indexed):
        if name not in allow and not name.startswith(("docs/assets/","tests/","release_tools/")):
            raise ValueError("Unreviewed path")
        raw=(ROOT/name).read_bytes()
        cached=objects[name]
        if raw.replace(b"\r\n",b"\n")!=cached.replace(b"\r\n",b"\n"):
            raise ValueError("Unstaged changes")
        for blob in (raw,cached):
            try:
                check(name,blob)
            except ValueError as issue:
                raise ValueError(f"Review {name} ({issue})") from None
    print(f"index={len(indexed)} working_files={len(disk)} unstaged=0")
    head=subprocess.run(["git","rev-parse","--verify","--quiet","HEAD"],cwd=ROOT,capture_output=True)
    if head.returncode==0:
        if git("diff","--cached","--name-only","HEAD"):
            raise ValueError("HEAD differs from the reviewed index")
        print("HEAD matches index")
    elif head.returncode==1:
        print("Unborn HEAD. Reviewed staged candidate, no commit history certified")
    else:
        raise ValueError("Cannot verify HEAD")
    if directory:
        members=files=archives=0
        folder=distribution_folder(ROOT/directory)
        # Validate each signed file list and the extracted portable tree before inspecting content.
        artifacts(folder)
        for p in folder.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.casefold()==".zip":
                if p.parent!=folder:
                    raise ValueError("Nested distribution archive")
                archives+=1
                with zipfile.ZipFile(p) as archive:
                    if len(set(archive.namelist()))!=len(archive.namelist()):
                        raise ValueError("Duplicate ZIP path")
                    for name in archive.namelist():
                        check(name,archive.read(name))
                        members+=1
            else:
                files+=1
                check(p.relative_to(ROOT/directory).as_posix(),p.read_bytes())
        if not archives or not files:
            raise ValueError("Missing build")
        print(f"archives={archives} archive_members={members} unpacked_and_manifests={files}")
    print("Findings in reviewed scope: local identifiers=0 personal paths=0 embedded credentials=0 contact patterns=0 private artifacts=0")


if __name__=="__main__":
    import sys
    audit(sys.argv[1] if len(sys.argv)>1 else None)
