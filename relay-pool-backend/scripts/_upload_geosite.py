"""Upload the light GeoSite database to the new server's mihomo work directories."""
import paramiko
src = r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\scripts\geosite_lite.dat'
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20, allow_agent=False, look_for_keys=False)
s = c.open_sftp()
for d in ['/home/ubuntu/mihomo-conf', '/home/ubuntu/mihomo-conf/fresh-test']:
    for name in ['GeoSite.dat', 'geosite.dat']:
        p = d.rstrip('/') + '/' + name
        with open(src, 'rb') as f, s.file(p, 'wb') as out:
            while True:
                b = f.read(65536)
                if not b: break
                out.write(b)
        print('UPLOADED', p)
s.close(); c.close()
