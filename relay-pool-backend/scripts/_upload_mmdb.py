"""Upload the GeoIP database to the new server's mihomo work directories."""
import paramiko
src = r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\scripts\country_lite.mmdb'
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20, allow_agent=False, look_for_keys=False)
s = c.open_sftp()
for d in ['/home/ubuntu/mihomo-conf', '/home/ubuntu/mihomo-conf/fresh-test', '/home/ubuntu/.config/mihomo']:
    try: s.mkdir(d)
    except OSError: pass
    p = d.rstrip('/') + '/country.mmdb'
    with open(src, 'rb') as f, s.file(p, 'wb') as out:
        while True:
            b = f.read(65536)
            if not b: break
            out.write(b)
    print('UPLOADED', p)
s.close(); c.close()
