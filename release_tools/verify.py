"""Check source syntax, offline references and optional locally signed artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tomllib
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile

from deposit_renewal import __version__
from deposit_renewal.updates import MAC_ROOT, PIN, FLAGS, file_hash, verify
from .build import (ROOT, TARGETS, files_for, runtime_names, check_public, CHECKSUMS,
                    checksum_bytes, DOC_ASSETS, PRODUCT_SHOTS, BADGES)


def links(files):
    import posixpath
    count = external = 0
    for name, data in files.items():
        if not name.endswith(".md"):
            continue
        for ref in re.findall(r"\]\(([^)]+)\)",data.decode("utf8")):
            url=urlsplit(ref)
            if url.scheme:
                if url.scheme not in {"http","https"} or not url.hostname:
                    raise ValueError(f"Invalid external URL in {name}")
                external+=1
            elif url.path:
                path=posixpath.normpath(posixpath.join(posixpath.dirname(name),url.path))
                if path not in files and not any(k.startswith(path+"/") for k in files):
                    raise ValueError(f"Missing local link in {name}: {path}")
                count+=1
    return count,external


def verify_portable(folder, files):
    paths = list(folder.rglob("*"))
    if folder.is_symlink() or folder.resolve() != folder.absolute() or any(
            p.is_symlink() or p.is_junction() for p in paths):
        raise ValueError("Unexpected link in portable tree")
    actual = {p.relative_to(folder).as_posix() for p in paths if p.is_file()}
    if actual != set(files) or any((folder/n).read_bytes() != data for n,data in files.items()):
        raise ValueError("Portable tree differs from signed package")


def guides(files):
    shared=None
    for name,lang,switch in (("README.md","en","[Türkçe](README.tr.md)"),
                             ("README.tr.md","tr","[English](README.md)")):
        text=files[name].decode("utf8")
        if not text.startswith(switch) or "> [!WARNING]" not in text[:600] or __version__ not in text:
            raise ValueError("Review language switch, warning and release version")
        pictures=re.findall(r"!\[[^\]]+\]\(([^)]+)\)",text)
        expected=PRODUCT_SHOTS | BADGES | {n for n in DOC_ASSETS if n.endswith("-"+lang+".svg")}
        if len(pictures)!=len(expected) or set(pictures)!=expected:
            raise ValueError("Illustration mismatch")
        urls=re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)",text)
        refs=sorted(p for p in urls if not p.startswith("README"))
        commands=re.findall(r"\x60{3}[a-z]+\n(.*?)\x60{3}",text,re.S)
        if shared and shared!=(refs,commands):
            raise ValueError("Guide references or installation instructions differ")
        shared=(refs,commands)


def check_sums(folder, targets):
    if (folder/CHECKSUMS).read_bytes()!=checksum_bytes(folder,targets):
        raise ValueError("Checksum index mismatch")


def source():
    files={}
    for pattern in ("*.py","*.md","*.toml","LICENSE","NOTICE",".github/workflows/*.yml","deposit_renewal/*.py",
                    "deposit_renewal/static/*","docs/*","docs/assets/*","examples/*","examples/study/*","tests/*.py",
                    "tests/*.js","tests/*.json","release_tools/*"):
        for path in ROOT.glob(pattern):
            if path.is_file():
                files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    inventory=set(runtime_names())
    for name in inventory:
        check_public(name, files[name])
    if any(n.startswith("deposit_renewal/") and n not in inventory for n in files):
        raise ValueError("Review runtime inventory for new modules or assets")
    python=js=0
    for name,data in files.items():
        if name.endswith(".py"):
            compile(data,name,"exec")
            python+=1
        elif name.endswith(".js"):
            subprocess.run(["node","--check",str(ROOT/name)],check=True,creationflags=FLAGS)
            js+=1
        elif name.endswith(".html"):
            for script in re.findall(b"<script>(.*?)</script>",data,re.S):
                subprocess.run(["node","--check","-"],input=script,check=True,creationflags=FLAGS)
                js+=1
            for ref in re.findall(r'(?:src|href)="(/[^"]+)"',data.decode()):
                if "deposit_renewal/static"+ref not in files:
                    raise ValueError(f"Missing static reference in {name}")
        elif name.endswith(".svg"):
            ET.fromstring(data)
        elif name.endswith(".json"):
            json.loads(data)
        elif name.endswith(".toml"):
            tomllib.loads(data.decode("utf8"))
    project=tomllib.loads(files["pyproject.toml"].decode("utf8"))["project"]
    if project["version"] != __version__ or project["license"] != "Apache-2.0":
        raise ValueError("Project metadata mismatch")
    if b"https://github.com/canyrtcn" not in files["NOTICE"] or b"END OF TERMS AND CONDITIONS" not in files["LICENSE"]:
        raise ValueError("Missing copyright notice or license")
    actual={p.relative_to(ROOT).as_posix() for p in (ROOT/"docs").rglob("*") if p.is_file()}
    if actual != {n for n in inventory if n.startswith("docs/")}:
        raise ValueError("Review unexpected or missing documentation")
    for name in DOC_ASSETS:
        blob=files[name]
        check_public(name,blob)
        if name in PRODUCT_SHOTS:
            if not blob.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Invalid screenshot")
            continue
        doc=ET.fromstring(blob)
        for node in doc.iter():
            if node.tag.rsplit("}",1)[-1] not in {"svg","title","desc","text","g","rect","circle","path"}:
                raise ValueError("Unexpected SVG element")
            if any(k.startswith("on") or "href" in k or "url(" in v for k,v in node.attrib.items()):
                raise ValueError("External or active SVG content")
    if __version__.encode() not in files["docs/assets/badge-version.svg"]:
        raise ValueError("Version badge is stale")
    guides(files)
    refs,urls=links(files)
    print(f"python={python} javascript={js} local_links={refs} broken=0 external_url_syntax={urls} SVG/JSON/TOML=ok")


def read_verified_zip(path, doc, expected):
    """Check original member paths before removing the macOS resource prefix."""
    if doc["version"] != __version__ or doc["size"] != path.stat().st_size or doc["sha256"] != file_hash(path):
        raise ValueError("Signed archive version, size or digest mismatch")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        if len({name.casefold() for name in names}) != len(entries):
            raise ValueError("Duplicate archive member")
        if names != doc["files"].keys() or names != expected.keys():
            raise ValueError("Unexpected path or missing archive member")
        if sum(item.file_size for item in entries) != doc["unpacked"]:
            raise ValueError("Unpacked size mismatch")
        files = {}
        for entry in entries:
            name = entry.filename
            # Reading each individual entry to EOF also validates the ZIP CRC.
            content = archive.read(entry)
            check_public(name, content)
            if hashlib.sha256(content).hexdigest() != doc["files"][name]:
                raise ValueError("Archive member digest mismatch")
            if content != expected[name]:
                raise ValueError("Package differs from runtime sources or portable launcher")
            files[name] = content
        return files


def artifacts(folder):
    check_sums(folder, TARGETS)
    print(CHECKSUMS, 2*len(TARGETS), "verified")
    public = bytes.fromhex(PIN.read_text("ascii"))
    for target in TARGETS:
        path = folder/("lab-"+target+".zip")
        doc = verify(path.with_suffix(".json").read_bytes(), public, target)
        prefix = MAC_ROOT if target.startswith("macos") else ""
        exe = None
        if target == "windows-x86_64":
            launcher = folder/"portable"/"DepositRenewalLab.exe"
            if launcher.resolve() != launcher.absolute() or not launcher.is_file():
                raise ValueError("Missing or linked portable launcher")
            exe = launcher.read_bytes()
        expected = files_for(target, public, exe)
        members = read_verified_zip(path, doc, expected)
        files = {name.removeprefix(prefix): data for name, data in members.items()}
        if len(files) != len(members) or files["deposit_renewal/release.pub"].strip() != public.hex().encode():
            raise ValueError("Ambiguous package path or public key mismatch")
        guides(files)
        refs, _ = links(files)
        if exe is not None:
            if not exe.startswith(b"MZ") or len(exe) < 64:
                raise ValueError("Invalid executable header")
            pe = struct.unpack_from("<I", exe, 0x3c)[0]
            if (pe + 94 > len(exe) or exe[pe:pe+4] != b"PE\0\0"
                    or struct.unpack_from("<H", exe, pe+4)[0] != 0x8664
                    or struct.unpack_from("<H", exe, pe+24+68)[0] != 2):
                raise ValueError("Expected a Windows x64 GUI launcher")
            verify_portable(folder/"portable", files)
            print("WinExe GUI subsystem=2, portable matches ZIP")
        print(target, len(files), "files", refs, "links SHA-256+Ed25519 OK")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--artifacts",type=Path)
    args=parser.parse_args()
    source()
    if args.artifacts:
        artifacts(args.artifacts)
