import paramiko, os
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
for remote, local in [
    ('/home/ubuntu/relay-pool/data/files/split_poc/cat_sam3_sam_preview.png', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\cat_sam3_preview.png'),
    ('/home/ubuntu/relay-pool/data/files/split_poc/cat_sam3_sam.psd', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\cat_sam3.psd'),
]:
    sf.get(remote, local); print('downloaded', os.path.getsize(local), local)
sf.close(); c.close()
