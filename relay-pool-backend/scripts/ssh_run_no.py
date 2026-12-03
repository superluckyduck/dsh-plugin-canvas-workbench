"""SSH runner for the NEW server (E:\apps\no\111.pem -> 159.75.42.33 / ubuntu).
Usage: python relay-pool-backend/scripts/ssh_run_no.py "<cmd>" [timeout]
       python relay-pool-backend/scripts/ssh_run_no.py --file relay-pool-backend/scripts/_cmd.txt [timeout]
"""
import sys, paramiko
KEY = r'E:\apps\no\111.pem'
HOST = '159.75.42.33'
USER = 'ubuntu'
args = sys.argv[1:]
timeout = 60
if args and args[-1].isdigit():
    timeout = int(args[-1]); args = args[:-1]
if args and args[0] == '--file':
    with open(args[1], 'r', encoding='utf-8') as f:
        cmd = f.read()
else:
    cmd = args[0] if args else 'hostname'
key = paramiko.RSAKey.from_private_key_file(KEY)
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(HOST, 22, USER, pkey=key, timeout=15, allow_agent=False, look_for_keys=False)
stdin, stdout, stderr = c.exec_command(cmd, timeout=timeout, get_pty=False)
out = stdout.read().decode('utf-8', 'replace')
err = stderr.read().decode('utf-8', 'replace')
rc = stdout.channel.recv_exit_status()
c.close()
print('--- STDOUT ---')
print(out)
if err.strip():
    print('--- STDERR ---')
    print(err)
print('--- EXIT', rc, '---')
