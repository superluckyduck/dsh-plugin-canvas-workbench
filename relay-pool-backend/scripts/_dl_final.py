import paramiko, os
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
base='/home/ubuntu/relay-pool/data/files/psd/6edebc30-f23d-400c-ae30-eae56237bb6f/'
sf.get(base+'preview.png', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_final_preview.png')
sf.get(base+'result.psd', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_final.psd')
sf.get(base+'layers.zip', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_final_layers.zip')
for f in ['psd_final_preview.png','psd_final.psd','psd_final_layers.zip']:
    p=os.path.join(r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench',f)
    print(f, os.path.getsize(p))
sf.close(); c.close()
