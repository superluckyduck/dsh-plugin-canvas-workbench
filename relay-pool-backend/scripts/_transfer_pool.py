"""Stream relay-pool and its uv-managed Python from old server to new server."""
import paramiko, sys, time

OLD = ('eizq1497375.bohrium.tech', 'root', 'tMmuziU7rNxrJ1rp')
NEW = ('159.75.42.33', 'ubuntu', None)

def connect(host, user, password=None):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    if password:
        c.connect(host, username=user, password=password, timeout=20, allow_agent=False, look_for_keys=False)
    else:
        key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
        c.connect(host, username=user, pkey=key, timeout=20, allow_agent=False, look_for_keys=False)
    return c

def stream_tar(old, new, tar_cmd, remote_path):
    print('CMD', tar_cmd, flush=True)
    stdin, stdout, stderr = old.exec_command(tar_cmd, bufsize=65536)
    sftp = new.open_sftp()
    total = 0
    t0 = time.time()
    with sftp.file(remote_path, 'wb') as out:
        while True:
            b = stdout.read(65536)
            if not b:
                break
            out.write(b)
            total += len(b)
            if total // (10 * 1024 * 1024) != (total - len(b)) // (10 * 1024 * 1024):
                print(f'  {remote_path}: {total/1048576:.1f} MB', flush=True)
    err = stderr.read().decode('utf-8', 'replace').strip()
    rc = stdout.channel.recv_exit_status()
    sftp.close()
    print(f'DONE {remote_path} bytes={total} rc={rc} secs={time.time()-t0:.1f} err={err[:300]}', flush=True)
    if rc != 0:
        raise RuntimeError(f'tar command failed rc={rc}: {err[:300]}')

old = connect(*OLD)
new = connect(*NEW)

stream_tar(old, new, 'tar czf - -C /opt relay-pool', '/home/ubuntu/relay-pool.tar.gz')
stream_tar(old, new, 'tar czf - -C /root/.local/share/uv/python cpython-3.13.18-linux-x86_64-gnu', '/home/ubuntu/uv-python.tar.gz')

stdin, stdout, stderr = new.exec_command('''
set -e
cd /home/ubuntu
rm -rf relay-pool uv-python
mkdir -p relay-pool uv-python
tar xzf relay-pool.tar.gz -C relay-pool --strip-components=1
tar xzf uv-python.tar.gz -C uv-python --strip-components=1
ln -sfn /home/ubuntu/uv-python/bin/python3.13 /home/ubuntu/relay-pool/.venv/bin/python
chown -R ubuntu:ubuntu /home/ubuntu/relay-pool /home/ubuntu/uv-python
/home/ubuntu/relay-pool/.venv/bin/python --version
du -sh /home/ubuntu/relay-pool /home/ubuntu/uv-python
''', bufsize=65536)
out = stdout.read().decode('utf-8', 'replace')
err = stderr.read().decode('utf-8', 'replace')
rc = stdout.channel.recv_exit_status()
print('EXTRACT OUT:', out, flush=True)
print('EXTRACT ERR:', err[:1000], flush=True)
print('EXTRACT RC:', rc, flush=True)
old.close(); new.close()
sys.exit(rc)
