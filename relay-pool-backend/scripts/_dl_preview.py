import paramiko
k=paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33',username='ubuntu',pkey=k,timeout=15)
s=c.open_sftp()
for name in ['apple_preview.png','cat_preview.png']:
    try:
        s.get(f'/home/ubuntu/relay-pool/data/files/split_poc/{name}', rf'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\{name}')
        print('GOT',name)
    except Exception as e:
        print('MISS',name,str(e)[:60])
s.close(); c.close()
