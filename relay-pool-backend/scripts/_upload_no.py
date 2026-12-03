"""Upload a local file to the NEW server (159.75.42.33 / ubuntu).
Usage: python scripts/_upload_no.py <local> <remote> [mode]
"""
import sys, paramiko
KEY = r'E:\apps\no\111.pem'
HOST = '159.75.42.33'
USER = 'ubuntu'
local, remote = sys.argv[1], sys.argv[2]
mode = int(sys.argv[3], 8) if len(sys.argv) > 3 else None
key = paramiko.RSAKey.from_private_key_file(KEY)
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, 22, USER, pkey=key, timeout=15, allow_agent=False, look_for_keys=False)
sftp = c.open_sftp()
sftp.put(local, remote)
if mode is not None:
    sftp.chmod(remote, mode)
print('uploaded', local, '->', remote)
sftp.close(); c.close()
