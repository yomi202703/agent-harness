"""Run each variant of Settle.tla: the design, and one thing taken away at a time."""
import subprocess,sys,tempfile,re
from pathlib import Path
JAR=sys.argv[1]; here=Path(__file__).resolve().parent
V={"Design":{}, "FailedFirst":{"AcceptFirst":"FALSE"}, "NotRunningFirst":{"RunningFirst":"FALSE"}, "NoNudge":{"Nudge":"FALSE"}, "NoNudgeNoKill":{"Nudge":"FALSE","MaxKills":"0"}}
for n,o in V.items():
    c={"Texts":'{"t1","t2","t3"}',"MaxEdits":"3","MaxFails":"2","MaxKills":"2","AcceptFirst":"TRUE","RunningFirst":"TRUE","Nudge":"TRUE",**o}
    (here/f"{n}.cfg").write_text("CONSTANTS\n"+"".join(f"  {k} = {v}\n" for k,v in c.items())+"SPECIFICATION Spec\nINVARIANTS TypeOK SettledIsAdoptable NoOwnerWordWhileRunning\nPROPERTIES Settles\n")
    with tempfile.TemporaryDirectory() as d:
        for fp in ("0","51"):
            r=subprocess.run(["java",f"-Djava.io.tmpdir={d}","-cp",JAR,"tlc2.TLC","-workers","1","-deadlock","-coverage","1","-fp",fp,"-metadir",d+"/m"+fp,"-config",f"{n}.cfg","Settle.tla"],cwd=here,capture_output=True,text=True)
            (here/f"{n}.log").write_text(r.stdout+r.stderr)
            print(n,fp,r.returncode,re.findall(r"\d+ distinct states found|Invariant \w+ is violated|Temporal properties were violated",r.stdout)[-2:])
