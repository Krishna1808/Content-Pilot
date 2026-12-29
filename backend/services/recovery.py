"""Daily local snapshots. Restore to an empty staging directory before switching."""
from contextlib import closing, asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
import asyncio
import logging
import os
import sqlite3
import zipfile

_guard=Lock()
log=logging.getLogger("contentpilot.backup")


def snapshot(root=Path("."), force=False):
    root=Path(root).resolve()
    storage=Path(os.getenv("PILOT_BACKUPS") or root/"backups").resolve()
    if any(storage.is_relative_to(root/p) for p in ("outputs","memory")):
        raise ValueError("Place backups outside memory and outputs")
    database=root/"memory/state.sqlite"
    if not database.is_file():
        return None
    storage = storage/"content-pilot-daily"
    storage.mkdir(exist_ok=True,parents=True)
    name="pilot-"+datetime.now(timezone.utc).strftime("%Y-%m-%d")+".zip"
    archive=storage/name
    with _guard:
        if archive.exists() and not force:
            return archive
        with TemporaryDirectory(dir=storage) as tmp:
            copy=Path(tmp)/"state.sqlite"
            with closing(sqlite3.connect(database)) as src, closing(sqlite3.connect(copy)) as out:
                src.backup(out)
            staging=Path(tmp)/name
            with zipfile.ZipFile(staging,"w",allowZip64=True) as package:
                package.write(copy,"memory/state.sqlite",zipfile.ZIP_DEFLATED)
                for folder in ("memory/music","memory/products","outputs"):
                    for path in (root/folder).rglob("*"):
                        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root/folder):
                            package.write(path,path.relative_to(root))
            with zipfile.ZipFile(staging) as package:
                if package.testzip():
                    raise ValueError("Archive verification failed.")
            staging.replace(archive)
        # Keep seven daily recovery points in the dedicated backup directory.
        for old in sorted(storage.glob("pilot-????-??-??.zip"))[:-7]:
            if old.stem[6:].replace("-","").isdigit():
                old.unlink()
        return archive


def recover(archive, target):
    target=Path(target).resolve()
    if target.exists():
        raise ValueError("Specify a new staging folder, never the running workspace.")
    with zipfile.ZipFile(archive) as package:
        for name in package.namelist():
            if not name.startswith(("outputs/","memory/")) or not (target/name).resolve().is_relative_to(target):
                raise ValueError("Unexpected archive path")
        if package.testzip() or "memory/state.sqlite" not in package.namelist():
            raise ValueError("Incomplete backup")
        package.extractall(target)
    with closing(sqlite3.connect(target/"memory/state.sqlite")) as conn:
        if conn.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise ValueError("Database failed integrity check")
        conn.execute("SELECT id FROM workflow_state LIMIT 1")


@asynccontextmanager
async def lifespan(app):
    async def daily():
        from services.jobs import active
        while True:
            try:
                if not active():
                    await asyncio.to_thread(snapshot)
            except Exception:
                log.exception("Daily backup failed")
            await asyncio.sleep(900)
    task=asyncio.create_task(daily())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)


if __name__=="__main__":
    import sys
    if len(sys.argv)==2 and sys.argv[1]=="backup":
        print(snapshot(force=True))
    elif len(sys.argv)==4 and sys.argv[1]=="restore":
        recover(sys.argv[2],sys.argv[3])
    else:
        raise SystemExit("Use backup or restore ARCHIVE NEW_FOLDER")
