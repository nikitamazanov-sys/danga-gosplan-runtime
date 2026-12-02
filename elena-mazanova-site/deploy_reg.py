#!/usr/bin/env python3
"""Publish only Elena's index.html using explicit FTPS and a private backup path."""
import ftplib
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import ssl
import sys
import urllib.request

HOST = "server48.hosting.reg.ru"
DOMAIN = "elenamazanova.ru"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def run():
    source = Path("elena-mazanova-site/index.html").read_bytes()
    text = source.decode("utf-8")
    if not all(word in text for word in ("Искусство", "Круг женщин", "Тихая сила")):
        raise ValueError("Source content validation failed")
    required = ("ELENA_FTP_USER", "ELENA_FTP_PASSWORD", "ELENA_WEBROOT", "ELENA_BACKUP_DIR")
    if any(not os.environ.get(key) for key in required):
        raise ValueError("Configure all four ELENA_* deployment secrets first")
    if os.environ["ELENA_FTP_USER"] != "u3752987":
        raise ValueError("Wrong hosting account")
    root = PurePosixPath(os.environ["ELENA_WEBROOT"])
    backup = PurePosixPath(os.environ["ELENA_BACKUP_DIR"])
    if not root.is_absolute() or not backup.is_absolute():
        raise ValueError("Confirmed absolute FTP paths are required")
    if ".." in root.parts or ".." in backup.parts:
        raise ValueError("Invalid path")
    if root.name != DOMAIN or backup == root or root in backup.parents:
        raise ValueError("Backup must be outside the confirmed domain webroot")
    # Both directories must already exist; do not guess or create hosting directories.
    ftp = ftplib.FTP_TLS(context=ssl.create_default_context(), timeout=30)
    try:
        ftp.connect(HOST, 21)
        ftp.login(os.environ["ELENA_FTP_USER"], os.environ["ELENA_FTP_PASSWORD"])
        ftp.prot_p()
        ftp.cwd(str(backup))
        ftp.cwd(str(root))
        files = set(ftp.nlst())
        if any(Path(name).name in ("index.php", "index.htm") for name in files):
            raise ValueError("Another index entry exists; review it before publishing")
        old = io.BytesIO()
        if any(PurePosixPath(name).name == "index.html" for name in files):
            ftp.retrbinary("RETR index.html", old.write)
            oldbytes = old.getvalue()
            oldtext = oldbytes.decode("utf-8", errors="replace")
            if not any(term in oldtext for term in ("Мазанова", "REG.RU", "Рег.ру", "reg.ru")):
                raise ValueError("Unexpected existing page; review before replacement")
            ftp.storbinary("STOR " + str(backup / ("index-" + digest(oldbytes) + ".html")), io.BytesIO(oldbytes))
            checked = io.BytesIO()
            ftp.retrbinary("RETR " + str(backup / ("index-" + digest(oldbytes) + ".html")), checked.write)
            if checked.getvalue() != oldbytes:
                raise ValueError("Backup verification failed")
        if os.environ.get("ELENA_PUBLISH") != "true":
            print("FTPS preflight passed. No public files changed.")
            return
        temporary = ".index-" + digest(source)[:20] + ".tmp"
        ftp.storbinary("STOR " + temporary, io.BytesIO(source))
        checked = io.BytesIO()
        ftp.retrbinary("RETR " + temporary, checked.write)
        if checked.getvalue() != source:
            raise ValueError("Uploaded bytes differ; publication stopped")
        ftp.rename(temporary, "index.html")
        print("Index installed; verifying public HTTPS.")
        request = urllib.request.Request("https://" + DOMAIN + "/?release=" + digest(source)[:20],
                                         headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.geturl().split("/")[2] not in (DOMAIN, "www." + DOMAIN):
                raise ValueError("Unexpected public redirect")
            actual = response.read()
        if actual != source:
            raise ValueError("Public content differs; do not mark release complete")
        print("Verified HTTPS and exact page SHA256: " + digest(source))
    finally:
        ftp.close()

if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        # Never output server replies, paths, credentials, or tracebacks.
        print("Release stopped: " + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__), file=sys.stderr)
        sys.exit(1)
