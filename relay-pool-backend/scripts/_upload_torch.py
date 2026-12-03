import paramiko, time
k=paramiko.RSAKey.from_private_key_file(r'E:\apps\no\111.pem')
c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('159.75.42.33',username='ubuntu',pkey=k,timeout=15)
s=c.open_sftp()
lp=r'E:\apps\project\dsh-test\dsh-plugin-canvas-workbench\relay-pool-backend\models\torchwheels\torch-2.10.0+cpu-cp313-cp313-manylinux_2_28_x86_64.whl'
rp='/home/ubuntu/torch-2.10.0+cpu-cp313-cp313-manylinux_2_28_x86_64.whl'
t=time.time(); s.put(lp,rp); print('UP torch',round(time.time()-t,1),'sec')
s.close(); c.close()
