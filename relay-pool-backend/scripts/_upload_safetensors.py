import paramiko, time
k=paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33',username='ubuntu',pkey=k,timeout=15)
s=c.open_sftp()
lp=r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\models\sam2pt\model.safetensors'
rp='/home/ubuntu/relay-pool/models/sam2_torch/model.safetensors'
try: s.stat('/home/ubuntu/relay-pool/models/sam2_torch')
except: s.mkdir('/home/ubuntu/relay-pool/models/sam2_torch')
t=time.time(); s.put(lp,rp); print('UP model.safetensors',round(time.time()-t,1),'sec')
# 复制 config 从 onnx 版
for f in ['config.json','preprocessor_config.json','processor_config.json']:
    src=f'/home/ubuntu/relay-pool/models/sam2/{f}'
    dst=f'/home/ubuntu/relay-pool/models/sam2_torch/{f}'
    try:
        s.putfo(__import__('io').BytesIO(s.open(src).read()), dst)
        print('CP',f)
    except Exception as e: print('CP FAIL',f,str(e)[:50])
s.close(); c.close()
