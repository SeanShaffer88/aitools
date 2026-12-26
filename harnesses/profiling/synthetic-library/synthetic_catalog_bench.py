#!/usr/bin/env python3
"""Generic synthetic SQLite catalog benchmark. No database, path or media input."""
import argparse
import sys
import os
import pathlib
if not sys.platform.startswith("linux"):
    raise SystemExit("Linux required")
import resource
import sqlite3
import statistics
import tempfile
import time

MAX_RECORDS=50_000
DDL="""
CREATE TABLE sources(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);
CREATE TABLE items(id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id),
 folder TEXT NOT NULL, name TEXT NOT NULL, title TEXT NOT NULL, creator TEXT NOT NULL,
 collection TEXT NOT NULL, category TEXT NOT NULL, status TEXT NOT NULL);
CREATE UNIQUE INDEX items_unique ON items(source_id,name);
CREATE INDEX items_folder ON items(source_id,folder);
CREATE TABLE creators(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE item_creators(item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 creator_id INTEGER NOT NULL REFERENCES creators(id),PRIMARY KEY(item_id,creator_id));
CREATE INDEX item_creators_creator ON item_creators(creator_id);
CREATE VIRTUAL TABLE item_search USING FTS4(title,creator,collection,category,name,content='items',tokenize=unicode61);
CREATE TRIGGER search_before_update BEFORE UPDATE ON items BEGIN DELETE FROM item_search WHERE docid=OLD.id; END;
CREATE TRIGGER search_before_delete BEFORE DELETE ON items BEGIN DELETE FROM item_search WHERE docid=OLD.id; END;
CREATE TRIGGER search_after_update AFTER UPDATE ON items BEGIN INSERT INTO item_search(docid,title,creator,collection,category,name)
 VALUES(NEW.id,NEW.title,NEW.creator,NEW.collection,NEW.category,NEW.name); END;
CREATE TRIGGER search_after_insert AFTER INSERT ON items BEGIN INSERT INTO item_search(docid,title,creator,collection,category,name)
 VALUES(NEW.id,NEW.title,NEW.creator,NEW.collection,NEW.category,NEW.name); END;
"""
FTS="""SELECT i.* FROM items i JOIN item_search ON i.id=item_search.docid
 WHERE item_search MATCH ? AND i.status='READY' ORDER BY i.name COLLATE NOCASE,i.id LIMIT ?"""
FOLDER="""SELECT * FROM items WHERE source_id=1 AND folder=? AND status='READY'
 ORDER BY name COLLATE NOCASE,id LIMIT ?"""
LIKE="""SELECT * FROM items WHERE source_id=1 AND status='READY' AND
 (title LIKE ? OR creator LIKE ? OR collection LIKE ? OR category LIKE ? OR name LIKE ?)
 ORDER BY name COLLATE NOCASE,id LIMIT ?"""
def now():return time.perf_counter_ns()
def elapsed(t):return (now()-t)/1e6
def bounded(value,maximum):
    if not value.isascii() or not value.isdecimal() or len(value)>5:
        raise argparse.ArgumentTypeError("ASCII integer required")
    n=int(value)
    if not 1<=n<=maximum:raise argparse.ArgumentTypeError(f"expected 1..{maximum}")
    return n
def values(i):
    return (1,f"folder-{i%100:03}",f"display-{i:06}",f"synthetic item{i:06}",
            f"synthetic creator {i%500:03}",f"synthetic collection {i//20:04}",
            "synthetic category","UNAVAILABLE" if (i+1)%17==0 else "READY")
def relation(c,rowid,creator):
    c.execute("DELETE FROM item_creators WHERE item_id=?",(rowid,))
    c.execute("INSERT OR IGNORE INTO creators(name) VALUES(?)",(creator,))
    creator_id=c.execute("SELECT id FROM creators WHERE name=?",(creator,)).fetchone()[0]
    c.execute("INSERT INTO item_creators VALUES(?,?)",(rowid,creator_id))
def insert(c,i):
    row=values(i)
    rid=c.execute("INSERT INTO items(source_id,folder,name,title,creator,collection,category,status) VALUES(?,?,?,?,?,?,?,?)",row).lastrowid
    if row[-1]=="READY":relation(c,rid,row[4])
def query(c,label,sql,args,trials):
    expected=c.execute(sql,args).fetchall();times=[]
    for _ in range(trials):
        t=now();rows=c.execute(sql,args).fetchall();times.append(elapsed(t))
        assert rows==expected
    plan=" | ".join(r[3] for r in c.execute("EXPLAIN QUERY PLAN "+sql,args))
    print(f"query {label}: rows={len(expected)} median_ms={statistics.median(times):.3f} min_ms={min(times):.3f} max_ms={max(times):.3f} plan={plan}")
    return expected
def main(n,trials):
    if not __debug__:
        raise RuntimeError("optimized Python disables required checks")
    with tempfile.TemporaryDirectory(prefix="synthetic-catalog-") as td:
        path=pathlib.Path(td)/"catalog.sqlite"
        c=sqlite3.connect(path)
        try:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(DDL)
            print(f"records={n} trials={trials} sqlite={sqlite3.sqlite_version} warm_queries=true")
            t=now();c.execute("BEGIN");c.execute("INSERT INTO sources VALUES(1,1)")
            for i in range(n):insert(c,i)
            c.commit()
            print(f"initial_ms={elapsed(t):.3f}")
            expected_ready=n-n//17
            assert c.execute("SELECT count(*) FROM items WHERE status='READY'").fetchone()[0]==expected_ready
            assert len(query(c,"snapshot","SELECT * FROM items WHERE source_id=1",(),trials))==n
            assert len(query(c,"fts_rare",FTS,('"item000000"',100),trials))==1
            assert len(query(c,"fts_broad",FTS,('"synthetic"',100),trials))==min(100,expected_ready)
            assert not query(c,"fts_miss",FTS,('"missingtoken"',100),trials)
            assert len(query(c,"substring",LIKE,("%item000000%",)*5+(100,),trials))==1
            first=query(c,"folder_page",FOLDER,("folder-000",100),trials)
            t=now();c.execute("CREATE INDEX test_folder_order ON items(source_id,folder,status,name COLLATE NOCASE,id)");c.commit()
            print(f"scratch_index_create_ms={elapsed(t):.3f}")
            assert query(c,"folder_page_with_scratch_index",FOLDER,("folder-000",100),trials)==first
            # No-op publication with explicit revision and stable row materialization.
            t=now();c.execute("BEGIN")
            assert c.execute("UPDATE sources SET revision=revision+1 WHERE id=1 AND revision=1").rowcount==1
            snap=c.execute("SELECT * FROM items WHERE source_id=1").fetchall();assert len(snap)==n;c.commit()
            print(f"noop_revision_snapshot_ms={elapsed(t):.3f}")
            # 1% bounded updates, stable IDs and external-content index update.
            t=now();c.execute("BEGIN")
            up=max(1,n//100)
            for rowid in range(1,up+1):
                assert c.execute("UPDATE items SET title=? WHERE id=?",(f"updated{rowid-1:06}",rowid)).rowcount==1
            assert c.execute("UPDATE sources SET revision=revision+1 WHERE id=1 AND revision=2").rowcount==1
            c.commit();print(f"delta_updates={up} delta_ms={elapsed(t):.3f}")
            assert not query(c,"fts_old",FTS,('"item000000"',100),trials)
            newer=query(c,"fts_updated",FTS,('"updated000000"',100),trials)
            assert len(newer)==1 and newer[0][0]==1
            # Test delete trigger on one isolated synthetic row and restore total.
            c.execute("DELETE FROM items WHERE id=1");c.commit()
            assert not c.execute(FTS,('"updated000000"',100)).fetchall()
            insert(c,n);c.commit()
            assert c.execute("SELECT count(*) FROM items").fetchone()[0]==n
            assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not c.execute("PRAGMA foreign_key_check").fetchall()
            wal=pathlib.Path(str(path)+"-wal")
            print(f"db_bytes={os.path.getsize(path)} wal_bytes={os.path.getsize(wal) if wal.exists() else 0}")
            print(f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} all_invariants_passed=true")
        finally:c.close()
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records",type=lambda v:bounded(v,MAX_RECORDS),default=256)
    parser.add_argument("--trials",type=lambda v:bounded(v,9),default=5)
    args=parser.parse_args()
    try:
        main(args.records,args.trials)
    except (RuntimeError,AssertionError,sqlite3.Error,OSError) as exc:
        print(f"FAIL: {type(exc).__name__}",file=sys.stderr)
        raise SystemExit(1) from None
