"""在远程网页版服务器上执行：导出素材清单 + 去重后的图片分卷。

用法（远程主机，需先准备本地 sha 清单）：
    # 1) 本机导出已有 blob 的 sha（用于跳过已存在的图）
    python -c "import sqlite3,pathlib;\
      print('\n'.join(r[0] for r in sqlite3.connect(str(pathlib.Path.home()/'.dsh/canvas-workbench/workbench.sqlite3'))))" \
      > cw-local-sha.txt
    scp cw-local-sha.txt root@<host>:/tmp/cw-local-sha.txt

    # 2) 远程执行
    scp scripts/export_remote_library.py root@<host>:/tmp/
    ssh root@<host> "python3 /tmp/export_remote_library.py"

    # 3) 拉回 manifest 与分卷
    scp root@<host>:/tmp/web-manifest.tsv .tmp/
    for i in 01 02 03; do scp root@<host>:/tmp/cw-export/part-$i.tar .tmp/incoming/; done

输出：/tmp/web-manifest.tsv（asset_id/library_ids/.../sha256/size/text）+ /tmp/cw-export/part-NN.tar
分卷内文件名统一为 <sha256><ext>，解包到 .tmp/incoming/files/ 后交给 scripts/import_web_library.py。
"""
import hashlib, json, os, sqlite3, subprocess, sys

DB = "/opt/canvas-studio/.library-data/library.sqlite3"
BASES = [
    "/opt/canvas-studio/.library-data/images",
    "/opt/canvas-studio/pose",
    "/opt/huanzhuang/site",
    "/opt/huanzhuang/site/assets",
    "/opt/zishi/site",
    "/opt/canvas-studio",
]
EXPORT = "/tmp/cw-export"
CHUNK_BYTES = 180 * 1024 * 1024

local_sha = set(open("/tmp/cw-local-sha.txt", encoding="utf-8").read().split())
con = sqlite3.connect(DB); cur = con.cursor()
libs = {r[0]: (r[1], r[2]) for r in cur.execute("select id,name,facet from libraries")}
members = {}
for lid, aid in cur.execute("select library_id, asset_id from library_assets"):
    members.setdefault(aid, []).append(lid)

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def resolve(rel):
    for b in BASES:
        p = os.path.join(b, rel)
        if rel and os.path.exists(p):
            return p
    return ""

rows = cur.execute("select id,title,tags,facet,mime,path,origin,kind,coalesce(text,'') from assets where deleted_at is null order by created_at").fetchall()
out, missing = [], []
for (aid, title, tags, facet, mime, rel, origin, kind, text) in rows:
    mids = members.get(aid, [])
    lib_names = "|".join(libs[m][0] for m in mids if m in libs)
    fp = resolve(rel) if kind == "image" else ""
    sha = size = ""
    if kind == "image":
        if fp:
            sha = sha256(fp); size = str(os.path.getsize(fp))
        else:
            missing.append([aid, rel])
    out.append([aid, "|".join(mids), lib_names, facet or "", kind, title or "",
                (tags or "").replace("\t"," ").replace("\n"," "), origin or "", mime or "",
                rel or "", sha, size, text.replace("\t"," ").replace("\n"," ")])
with open("/tmp/web-manifest.tsv", "w", encoding="utf-8") as f:
    f.write("asset_id\tlibrary_ids\tlibrary_names\tfacet\tkind\ttitle\ttags\torigin\tmime\trel\tsha256\tsize\ttext\n")
    for r in out:
        f.write("\t".join(r) + "\n")

# dedupe against local
need = []
seen = set()
for r in out:
    sha = r[10]
    if not sha or sha in local_sha or sha in seen:
        continue
    seen.add(sha)
    need.append((sha, resolve(r[9]), int(r[11])))
total_bytes = sum(n[2] for n in need)
os.makedirs(EXPORT, exist_ok=True)
for f in os.listdir(EXPORT):
    os.remove(os.path.join(EXPORT, f))
parts, cur_list, cur_bytes = [], [], 0
for sha, path, size in need:
    cur_list.append((path, sha))
    cur_bytes += size
    if cur_bytes >= CHUNK_BYTES:
        parts.append((cur_list, cur_bytes)); cur_list, cur_bytes = [], 0
if cur_list:
    parts.append((cur_list, cur_bytes))
manifest_parts = []
for i, (items, nbytes) in enumerate(parts, 1):
    tar = f"{EXPORT}/part-{i:02d}.tar"
    # write file list with new names (sha-based) so extraction is deterministic
    stage = f"/tmp/cw-stage-{i:02d}"
    os.makedirs(stage, exist_ok=True)
    for p in os.listdir(stage):
        os.remove(os.path.join(stage, p))
    for path, sha in items:
        ext = os.path.splitext(path)[1].lower()
        os.link(path, os.path.join(stage, sha + ext))
    subprocess.run(["tar", "-cf", tar, "-C", stage, "."], check=True)
    for p in os.listdir(stage):
        os.remove(os.path.join(stage, p))
    os.rmdir(stage)
    manifest_parts.append({"part": i, "files": len(items), "bytes": nbytes, "tar": tar, "tar_bytes": os.path.getsize(tar)})
print(json.dumps({"assets": len(out), "missing": len(missing), "missing_sample": missing[:5],
                  "local_dup_skipped": sum(1 for r in out if r[10] in local_sha),
                  "to_download_files": len(need), "to_download_bytes": total_bytes,
                  "parts": manifest_parts}, ensure_ascii=False))
