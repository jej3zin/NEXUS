"""Explicit versioned Markdown exchange with a fixed local Obsidian-compatible folder."""
from contextlib import closing, contextmanager
import os
import re
import stat
from nexus.advanced_memory import digest, ident, text

MAX_BYTES=65536


def filename(memory_id,base):
    if not isinstance(base,str) or not re.fullmatch(r"[0-9a-f]{64}",base):
        raise ValueError("Invalid base digest")
    return ident(memory_id)+"-"+base+".md"


def check_directory(fd):
    info=os.fstat(fd)
    if info.st_uid!=os.getuid() or info.st_mode & 0o022:
        raise ValueError("Unsafe vault directory")


@contextmanager
def directory(store,create=False):
    # Open each fixed directory without following symlinks. No arbitrary user paths.
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    root=os.open(store.path.parent,flags)
    vault=managed=None
    try:
        check_directory(root)
        for fd,name in ((root,"Vault"),):
            if create:
                try:
                    os.mkdir(name,0o700,dir_fd=fd)
                except FileExistsError:
                    pass
            vault=os.open(name,flags,dir_fd=fd)
        check_directory(vault)
        if create:
            try:
                os.mkdir("NEXUS-managed",0o700,dir_fd=vault)
            except FileExistsError:
                pass
        managed=os.open("NEXUS-managed",flags,dir_fd=vault)
        check_directory(managed)
        yield managed
    finally:
        for fd in (managed,vault,root):
            if fd is not None:
                os.close(fd)


def read_note(fd,name,memory_id):
    note=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    with os.fdopen(note,"rb") as handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_mode & 0o022:
            raise ValueError("Unsafe note")
        raw=handle.read(MAX_BYTES+1)
        after=os.fstat(handle.fileno())
        if len(raw)>MAX_BYTES or (info.st_size,info.st_mtime_ns,info.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError("Oversized or changing note")
    decoded=raw.decode("utf-8")
    header="# Memory "+ident(memory_id)+"\n\n"
    if not decoded.startswith(header):
        raise ValueError("Unexpected note header")
    content=decoded[len(header):]
    text(content,16000)
    if "\x00" in content:
        raise ValueError("Invalid note content")
    return content


def export_note(g,store,memory_id,expected_digest,confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit export required")
    with g.lock,closing(store.connect()) as db:
        g.require("memory.read")
        g.require("memory.write")
        row=store.row(db,memory_id)
        if row["digest"]!=expected_digest:
            raise ValueError("Memory changed")
        name=filename(row["id"],expected_digest)
        raw=("# Memory "+row["id"]+"\n\n"+row["content"]).encode()
        if len(raw)>MAX_BYTES or "\x00" in row["content"]:
            raise ValueError("Invalid note")
        with directory(store,create=True) as fd:
            # Reserve tracking before creating the file; a crash can leave a reservation,
            # cleared only by explicit acknowledgement that the path is absent.
            with db:
                db.execute("BEGIN IMMEDIATE")
                exists=db.execute("SELECT 1 FROM memory_exports WHERE memory_id=? AND digest=?",(row["id"],expected_digest)).fetchone()
                if not exists and db.execute("SELECT count(*) FROM memory_exports").fetchone()[0]>=2000:
                    raise ValueError("Export capacity")
                db.execute("INSERT OR IGNORE INTO memory_exports VALUES (?,?)",(row["id"],expected_digest))
            try:
                out=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
            except FileExistsError:
                if read_note(fd,name,row["id"])!=row["content"]:
                    raise ValueError("Existing edited note; never overwritten")
                created=False
            else:
                with os.fdopen(out,"wb") as handle:
                    handle.write(raw)
                    handle.flush()
                    os.fsync(handle.fileno())
                created=True
        return {"filename":name,"directory":str(store.path.parent/"Vault"/"NEXUS-managed"),"created":created,"base_digest":expected_digest}


def preview(g,store,memory_id,base):
    name=filename(memory_id,base)
    with g.lock,closing(store.connect()) as db:
        g.require("memory.read")
        row=store.row(db,memory_id)
        if not db.execute("SELECT 1 FROM memory_exports WHERE memory_id=? AND digest=?",(row["id"],base)).fetchone():
            raise ValueError("Untracked note")
        with directory(store) as fd:
            content=read_note(fd,name,row["id"])
        return {"memory_id":row["id"],"filename":name,"base_digest":base,
                "current_digest":row["digest"],"note_digest":digest(content),"revision":row["revision"],
                "content":content,"status":"unchanged" if digest(content)==row["digest"] else
                "import_available" if row["digest"]==base else "conflict"}


def import_note(g,store,memory_id,base,expected_note,revision,note,confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit import required")
    with g.lock:
        result=preview(g,store,memory_id,base)
        if result["status"]!="import_available" or result["note_digest"]!=expected_note or result["revision"]!=revision:
            raise ValueError("Stale note or conflict")
        # Import the exact previewed bytes. External edits afterward are not overwritten.
        return store.change_content(g,memory_id,result["content"],base,revision,note,True)


def exports(g,store,memory_id):
    with g.lock,closing(store.connect()) as db:
        g.require("memory.read")
        row=store.row(db,memory_id)
        return [{"base_digest":r["digest"],"filename":filename(row["id"],r["digest"])}
                for r in db.execute("SELECT digest FROM memory_exports WHERE memory_id=? ORDER BY digest",(row["id"],))]


def acknowledge_removed(g,store,memory_id,base,confirmed):
    if confirmed is not True:
        raise PermissionError("Explicit removal acknowledgement required")
    name=filename(memory_id,base)
    with g.lock,closing(store.connect()) as db,db:
        g.require("memory.read")
        g.require("memory.write")
        # Do not unlink user-edited files; require user to remove the exact note.
        try:
            with directory(store) as fd:
                try:
                    os.stat(name,dir_fd=fd,follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise ValueError("Remove or relocate note manually first")
        except FileNotFoundError:
            pass
        if not db.execute("DELETE FROM memory_exports WHERE memory_id=? AND digest=?",(ident(memory_id),base)).rowcount:
            raise KeyError("Unknown export")
        return {"acknowledged":True,"physical_erasure_verified":False}
