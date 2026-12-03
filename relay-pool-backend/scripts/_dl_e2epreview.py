import paramiko, os
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
r='/home/ubuntu/relay-pool/data/files/psd/ae2d35b2-08ca-4bb6-98c5-8b1cfc07302e/preview.png'
l=r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_e2e_preview.png'
sf.get(r,l); print('downloaded',os.path.getsize(l),l)
sf.close(); c.close()
