import paramiko, os, time
k=paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33',username='ubuntu',pkey=k,timeout=15)
s=c.open_sftp()
remote_base='/home/ubuntu/relay-pool/models/sam2'
def mkdir_p(path):
    parts=path.split('/'); cur=''
    for p in parts:
        if not p: continue
        cur+='/'+p
        try: s.stat(cur)
        except: s.mkdir(cur)
mkdir_p(remote_base)
local_base=r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\models\sam2model'
for root,dirs,files in os.walk(local_base):
    for fn in files:
        lp=os.path.join(root,fn)
        rel=os.path.relpath(lp,local_base).replace('\\','/')
        rp=remote_base+'/'+rel
        mkdir_p(rp.rsplit('/',1)[0])
        t=time.time()
        s.put(lp,rp)
        print('UP',rel,os.path.getsize(lp),'sec',round(time.time()-t,1))
s.close(); c.close()
print('UPLOAD_DONE')
