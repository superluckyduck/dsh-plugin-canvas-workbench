"""Stream mihomo binary + config from OLD server to NEW server via SFTP."""
import paramiko, sys, time

def connect_old():
    c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('eizq1497375.bohrium.tech', 22, 'root', 'tMmuziU7rNxrJ1rp', timeout=20, allow_agent=False, look_for_keys=False)
    return c

def connect_new():
    key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
    c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('159.75.42.33', 22, 'ubuntu', pkey=key, timeout=20, allow_agent=False, look_for_keys=False)
    return c

def stream(sftp_src, src, sftp_dst, dst, label):
    t0 = time.time(); total = 0
    with sftp_src.file(src, 'rb') as fsrc, sftp_dst.file(dst, 'wb') as fdst:
        while True:
            chunk = fsrc.read(1 << 20)
            if not chunk: break
            fdst.write(chunk); total += len(chunk)
            if total % (10 << 20) < (1 << 20):
                print(f'{label}: {total/1048576:.0f}MB', flush=True)
    print(f'{label}: DONE {total} bytes in {time.time()-t0:.1f}s', flush=True)

old = connect_old(); new = connect_new()
so = old.open_sftp(); sn = new.open_sftp()

# config: ensure target dir
new.exec_command('mkdir -p /home/ubuntu/mihomo-conf')[1].read()
stream(so, '/etc/mihomo/config.yaml', sn, '/home/ubuntu/mihomo-conf/config.yaml', 'config.yaml')
stream(so, '/usr/bin/mihomo', sn, '/home/ubuntu/mihomo-conf/mihomo', 'mihomo-bin')
sn.chmod('/home/ubuntu/mihomo-conf/mihomo', 0o755)
print('CHMOD done', flush=True)
so.close(); sn.close(); old.close(); new.close()
print('ALL_DONE', flush=True)
