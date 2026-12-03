import paramiko
k=paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33',username='ubuntu',pkey=k,timeout=15)
s=c.open_sftp()
lp=r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\scripts\sam_autosplit.py'
rp='/home/ubuntu/relay-pool/sam_autosplit.py'
s.put(lp,rp); print('UP',rp)
s.close(); c.close()
