"""Upload the locally fetched subscription to the new server as an isolated test config."""
import paramiko, re
src = r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\scripts\sub_local.txt'
with open(src, 'r', encoding='utf-8-sig') as f:
    text = f.read()
# Do not touch the temporary port 7890 instance yet; test fresh subscription on 7891.
text = re.sub(r'(?m)^mixed-port:\s*\d+\s*$', 'mixed-port: 7891', text)
text = re.sub(r"(?m)^bind-address:\s*.*$", "bind-address: '127.0.0.1'", text)
text = re.sub(r"(?m)^external-controller:\s*.*$", "external-controller: '127.0.0.1:9091'", text)
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20, allow_agent=False, look_for_keys=False)
s = c.open_sftp()
path = '/home/ubuntu/mihomo-conf/config-fresh-test.yaml'
with s.file(path, 'w') as out: out.write(text)
s.chmod(path, 0o600)
print('UPLOADED_BYTES', len(text.encode('utf-8')), 'PATH', path)
s.close(); c.close()
