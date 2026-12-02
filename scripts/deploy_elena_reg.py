#!/usr/bin/env python3
"""Bounded FTPS deployment for the Elena Mazanova hosting account."""
import ftplib
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import ssl
import sys
import urllib.request

DOMAIN = "elenamazanova.ru"
HOST = "server48.hosting.reg.ru"
USER = "u3752987"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def names(ftp):
    return {PurePosixPath(n.rstrip("/")).name for n in ftp.nlst()}

def main():
    password = os.environ.get("ELENA_FTP_PASSWORD")
    if not password:
        raise ValueError("Missing ELENA_FTP_PASSWORD")
    if password == USER:
        raise ValueError("Secret contains the hosting login instead of the FTP password")
    if password != password.strip():
        raise ValueError("Secret has leading or trailing whitespace; copy the password alone")
    if os.environ.get("ELENA_DIAGNOSTICS") == "true":
        print("Secret format checked: nonempty, not the hosting login, no surrounding whitespace.")
        print("No FTP connection or authentication attempted.")
        return
    source = Path("elena-source/elena-mazanova-site/index.html").read_bytes()
    if not all(t in source.decode("utf-8") for t in ("Мазанова", "Круг женщин", "Тихая сила")):
        raise ValueError("Invalid source page")
    ftp = ftplib.FTP_TLS(context=ssl.create_default_context(), timeout=30)
    try:
        ftp.connect(HOST, 21)
        ftp.login(USER, password)
        ftp.prot_p()
        home = PurePosixPath(ftp.pwd())
        listing = names(ftp)
        if "www" not in listing:
            raise ValueError("No www directory in FTP home; inspect hosting layout")
        ftp.cwd("www")
        webbase = PurePosixPath(ftp.pwd())
        if DOMAIN not in names(ftp):
            raise ValueError("Domain directory absent; no directories created")
        ftp.cwd(DOMAIN)
        root = PurePosixPath(ftp.pwd())
        if root.parent != webbase or webbase.parent != home:
            raise ValueError("Unexpected FTP directory layout")
        entries = names(ftp)
        print("Verified domain directory: " + str(root))
        print("Existing index entry points: " + ", ".join(sorted(entries & {"index.html", "index.htm", "index.php"})))
        if os.environ.get("ELENA_PUBLISH") != "true":
            print("Read-only FTPS preflight passed. No hosting files changed.")
            return
        if entries & {"index.php", "index.htm"}:
            raise ValueError("Alternative index entry exists; review before publishing")
        oldbytes = None
        if "index.html" in entries:
            buffer = io.BytesIO()
            ftp.retrbinary("RETR index.html", buffer.write)
            oldbytes = buffer.getvalue()
            oldtext = oldbytes.decode("utf-8", errors="replace")
            if not any(t in oldtext for t in ("Мазанова", "REG.RU", "Рег.ру", "reg.ru")):
                raise ValueError("Unexpected existing HTML; review before replacing")
        ftp.cwd(str(home))
        backup_name = ".elena-site-backups"
        if backup_name not in names(ftp):
            ftp.mkd(backup_name)
        ftp.cwd(backup_name)
        backup = PurePosixPath(ftp.pwd())
        if backup.parent != home or webbase == backup or webbase in backup.parents:
            raise ValueError("Backup directory must be outside www")
        backups = {n for n in names(ftp) if n.startswith("index-") and n.endswith(".html")}
        if oldbytes is not None:
            filename = "index-" + sha(oldbytes) + ".html"
            if filename not in backups and len(backups) >= 5:
                raise ValueError("Five backups already exist; review retention before release")
            ftp.storbinary("STOR " + filename, io.BytesIO(oldbytes))
            checked = io.BytesIO()
            ftp.retrbinary("RETR " + filename, checked.write)
            if checked.getvalue() != oldbytes:
                raise ValueError("Backup verification failed")
        ftp.cwd(str(root))
        temporary = ".index-" + sha(source)[:20] + ".tmp"
        ftp.storbinary("STOR " + temporary, io.BytesIO(source))
        checked = io.BytesIO()
        ftp.retrbinary("RETR " + temporary, checked.write)
        if checked.getvalue() != source:
            raise ValueError("Upload byte verification failed")
        ftp.rename(temporary, "index.html")
        print("Installed page SHA256: " + sha(source))
        request = urllib.request.Request("https://" + DOMAIN + "/?release=" + sha(source)[:20],
                                         headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.geturl().split("/")[2] not in (DOMAIN, "www." + DOMAIN):
                raise ValueError("Unexpected public redirect")
            actual = response.read()
        if actual != source:
            raise ValueError("Public HTTPS page differs from source")
        print("Verified exact public HTTPS page.")
    finally:
        ftp.close()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never log credentials, FTP replies, or full tracebacks.
        if isinstance(exc, ValueError):
            message = str(exc)
        elif isinstance(exc, ftplib.Error):
            message = type(exc).__name__ + " FTP status " + str(exc)[:3]
        else:
            message = type(exc).__name__
        print("Release stopped: " + message, file=sys.stderr)
        sys.exit(1)
