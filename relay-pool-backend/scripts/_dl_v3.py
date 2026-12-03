import paramiko, os
key = paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c = paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33', username='ubuntu', pkey=key, timeout=20)
sf = c.open_sftp()
base='/home/ubuntu/relay-pool/data/files/psd/cc698b1b-87e8-40cf-852f-f47ee696a622/'
sf.get(base+'preview.png', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_v3_preview.png')
sf.get(base+'result.psd', r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\psd_v3.psd')
print('done')
sf.close(); c.close()
