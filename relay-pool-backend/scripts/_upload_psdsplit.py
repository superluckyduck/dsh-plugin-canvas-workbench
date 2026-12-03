import paramiko
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
sf.put(r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\scripts\psd_split.py',
       '/home/ubuntu/relay-pool/services/psd_split.py')
print('UPLOADED psd_split.py')
sf.close(); c.close()
