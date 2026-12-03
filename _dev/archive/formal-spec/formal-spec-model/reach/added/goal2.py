import re,shutil,subprocess
from pathlib import Path
src=Path("_dev/explore/formal-spec-model/reach/frequency.py").read_text()
src=src.replace("D=Path(__file__).parent","D=Path('~/.claude/jobs/f8c8cd81/tmp/goal')")
n={'edits = MaxEdits /\\\\ content \\\\in Good",[M])':'edits = MaxEdits /\\\\ content \\\\in Good /\\\\ ~(Adoptable \\\\/ adopted /= None)",[M])',
 'content \\\\in Good",[M/"v2"]':'content \\\\in Good /\\\\ adopted = None",[M/"v2"]',
 'snap[2] \\\\in Good"':'snap[2] \\\\in Good /\\\\ adopted = None"',
 '~regOpen[r]\'':'~regOpen[r] /\\\\ ~(regOpen[r] \\\\/ row[r] = "done")\'',
 '"L2b_CasPublishes",\'pcCL = "build"\'':'"L2b_CasPublishes",\'pcCL = "build" /\\\\ ~("row" \\\\in HEAD[L])\'',
 '"A_AnswerCommitted",\'ansWritten\'':'"A_AnswerCommitted",\'ansWritten /\\\\ ~("ans" \\\\in HEAD[H])\'',
 'writes[p] >= k\'':'writes[p] >= k /\\\\ served[p] < k\''}
for a,b in n.items():
    assert src.count(a)==1,a; src=src.replace(a,b)
# the goals of the other properties are the plain negation of, or disjoint from, their conditions
add='''T+=[(F/"model-A/model.tla","AllRowsDone",'\\\\E r \\\\in Rows : TLCGet("level") = 0 /\\\\ row[r] /= "done"',[F/"model-A"]),
 (F/"model-A/model.tla","CaseLaneContinues",'TLCGet("level") = 0 /\\\\ ~(feature /\\\\ ls["r1"] = "running" /\\\\ ~dropped["r1"])',[F/"model-A"]),
 (F/"model-A/model.tla","EventuallyQuiet",'~(~runReq /\\\\ holder = "none" /\\\\ \\\\A r \\\\in Rows : ~driverOn[r])',[F/"model-A"]),
 (F/"model-C/model.tla","L3_RequestEventuallyCommitted",'TLCGet("level") = 0 /\\\\ "req" \\\\notin HEAD[H]',[F/"model-C/cfg"]),
 (F/"model-C/model.tla","A_LandingCompletes",'TLCGet("level") = 0 /\\\\ pcCL \\\\notin {"done","casfail"}',[F/"model-C/cfg"]),
 (F/"model-C/model.tla","A_EscStable",'"esc" \\\\notin HEAD[H]',[F/"model-C/cfg"]),
 (F/"model-C/model.tla","A_RowStable",'"row" \\\\notin HEAD[L]',[F/"model-C/cfg"]),
 (M/"LaneRound.tla","LaneEnds",'TLCGet("level") = 0 /\\\\ stage \\\\notin {"done","escalated"}',[M]),
 (M/"v2/RowEnd.tla","RowEndFinishes",'TLCGet("level") = 0 /\\\\ ~(mat = "gone" /\\\\ kept = "full")',[M/"v2"])]
jobs=[]
'''
src=src.replace("jobs=[]\n",add,1).replace('c.stem.startswith(("Inv",))','c.stem.startswith("Inv" if mod.stem=="Investigation" else "Row")').replace("EXTENDS {mod.stem}\\n","EXTENDS {mod.stem}, TLC\\n")
src=src.replace("r=subprocess.run([\"java\",","(w/\"jt\").mkdir(exist_ok=True); r=subprocess.run([\"java\",\"-Djava.io.tmpdir=\"+str(w/\"jt\"),"); assert "java.io.tmpdir" in src
exec(compile(src,"goal2","exec"))
