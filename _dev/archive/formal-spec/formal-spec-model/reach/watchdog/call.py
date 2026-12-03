import subprocess,sys,os,shutil
X,limit=sys.argv[1:]; d=os.path.abspath("run-"+X); os.makedirs(d+"/t"); [shutil.copy(X+e,d) for e in (".tla",".cfg")]
p=subprocess.Popen([sys.executable,"watchdog.py",d,limit,"java","-Xmx2g","-Djava.io.tmpdir="+d+"/t","-cp","~/harness/agent-harness/_dev/explore/fv-exp/tools/tla2tools.jar","tlc2.TLC","-workers","1","-metadir","m","-config",X+".cfg",X+".tla"],start_new_session=True); p.wait()
