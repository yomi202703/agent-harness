import shutil,subprocess,sys,os
d,limit,*cmd=sys.argv[1:]
p=subprocess.Popen(cmd,cwd=d,stdout=open(d+".out","w"),stderr=subprocess.STDOUT)
try: code=p.wait(float(limit))
except subprocess.TimeoutExpired: p.kill(); p.wait(); code=124
shutil.rmtree(d); open(d+".end","w").write(str(code)); sys.exit(code)
