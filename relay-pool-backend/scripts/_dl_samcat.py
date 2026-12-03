import paramiko
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
remote = '/home/ubuntu/relay-pool/data/files/split_poc/cat_sam2_sam_preview.png'
local = r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\cat_sam2_preview.png'
sf.get(remote, local)
import os
print('downloaded', os.path.getsize(local), local)
sf.close(); c.close()
