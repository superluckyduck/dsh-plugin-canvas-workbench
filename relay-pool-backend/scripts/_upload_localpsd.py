import paramiko
key = paramiko.RSAKey.from_private_key_file(r"E:\apps\no\111.pem")
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect("159.75.42.33", username="ubuntu", pkey=key, timeout=30)
sftp = c.open_sftp()
local = r"E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\scripts\local_psd.py"
remote = "/home/ubuntu/relay-pool/services/local_psd.py"
sftp.put(local, remote)
print("UPLOADED", sftp.stat(remote).st_size, "bytes")
sftp.close()
c.close()
