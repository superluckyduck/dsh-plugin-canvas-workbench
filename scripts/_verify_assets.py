"""Verify deployed /logs page assets on the production pool (no curl -w templates)."""
import paramiko

NEW = dict(host="159.75.42.33", key=r"E:\apps\no\111.pem", user="ubuntu", root="/home/ubuntu/relay-pool")

CMD = r"""
H='Host: moreimage.lucky996.online'
curl --noproxy '*' -sk --max-time 12 -D /tmp/lp.hdr -o /tmp/lp.html -u 'relayadmin:buxton6719Aa1!' -H "$H" https://moreimage.lucky996.online/relay/
echo "page_status=$(head -1 /tmp/lp.hdr)"
echo "page_bytes=$(wc -c < /tmp/lp.html)"
echo "title=$(grep -o '<title>[^<]*</title>' /tmp/lp.html | head -1)"
for a in $(grep -o '/_next/static/[^" ]*' /tmp/lp.html | sort -u | head -3) $(grep -o '/_next/static/chunks/app/logs/[^"]*\.js' /tmp/lp.html | head -1); do
  curl --noproxy '*' -sk --max-time 12 -D /tmp/a.hdr -o /tmp/a.bin -u 'relayadmin:buxton6719Aa1!' -H "$H" "https://moreimage.lucky996.online$a"
  echo "ASSET $a $(head -1 /tmp/a.hdr | tr -d '\r') bytes=$(wc -c < /tmp/a.bin) type=$(grep -i '^content-type' /tmp/a.hdr | tr -d '\r')"
done
echo "logs_chunk_has_marker=$(grep -c '按日执行概况' $(ls /home/ubuntu/relay-pool/web_dist/_next/static/chunks/app/logs/*.js | head -1) 2>/dev/null || echo 0)"
"""


if __name__ == "__main__":
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(NEW["host"], username=NEW["user"], pkey=paramiko.RSAKey.from_private_key_file(NEW["key"]),
              timeout=15, allow_agent=False, look_for_keys=False)
    _, out, err = c.exec_command(CMD, timeout=90)
    print(out.read().decode("utf-8", "replace").strip()[:2500])
    e = err.read().decode("utf-8", "replace").strip()
    if e:
        print("stderr:", e[:400])
    c.close()
