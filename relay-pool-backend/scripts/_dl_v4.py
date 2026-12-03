import paramiko, os
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
base='/home/ubuntu/relay-pool/data/files/psd/a7b5214c-f867-4db3-9515-78d782befa1d/'
sf.get(base+'preview.png', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_v4_preview.png')
sf.get(base+'result.psd', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_v4.psd')
print('downloaded', os.path.getsize(r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_v4_preview.png'))
sf.close(); c.close()
