import paramiko, concurrent.futures
KEY = r'E:\apps\no\111.pem'
try:
    key = paramiko.RSAKey.from_private_key_file(KEY)
except Exception as e:
    print('KEY_LOAD_FAIL', repr(e)); raise SystemExit(1)
print('KEY_OK fingerprint=', paramiko.RSAKey.from_private_key_file(KEY).get_fingerprint().hex()[:24])

HOSTS = ['101.200.140.235', '14.103.67.7', '159.75.42.33', '39.105.36.122']
def test(host):
    last = ''
    for user in ['root', 'ubuntu']:
        try:
            c = paramiko.SSHClient()
            c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(host, 22, user, pkey=key, timeout=8, allow_agent=False, look_for_keys=False, banner_timeout=8)
            out = c.exec_command('hostname; whoami; curl --noproxy "*" -s ifconfig.me 2>/dev/null')[1].read().decode().strip()
            c.close()
            return (host, user, 'OK', out)
        except Exception as e:
            last = f'{type(e).__name__}: {str(e)[:90]}'
    return (host, None, 'FAIL', last)

with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
    for r in ex.map(test, HOSTS):
        print(r)
