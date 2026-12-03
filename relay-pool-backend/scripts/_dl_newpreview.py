import paramiko, os
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
r='/home/ubuntu/relay-pool/data/files/psd/31abae59-09ad-4e1b-9d41-df173afd8765/preview.png'
l=r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_v2_preview.png'
sf.get(r,l); print('downloaded',os.path.getsize(l),l)
sf.close(); c.close()
