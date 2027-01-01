# repair of step texts: can a student who never saw the film follow every step?
import re
LANG={'en':('English','A-Za-z','')}
RULE="""The student is in a practice app. The student saw NO film and read NO story before. First comes the question, then a small moving drawing with these steps, one short sentence for each step.
A step is WEAK only if
- it says he, she, they, it, his, her, this, that, or "the bag", "the pin", "the attack", and the question and the steps before do not say who or what that is,
- it names an unknown person as if the student knew the person (a private person from a film is only "a farmer", "a mother", "a worker"),
- it does not help to understand the answer of this question,
- it is a question or a half thought that is never answered, or a link between two steps is missing so that the student cannot see why the answer follows.
A short, plain step is NOT weak. Most steps are good."""
NEWR="""Rules for a new step: one or two very simple sentences, together at most 24 words; title at most 4 words; only facts that stand in FACTS, QUESTION, ANSWER or REASON; nothing added from your own knowledge; the same number of steps; the sentence must still fit what the drawing of this step shows (old sentence and labels tell you what it shows); the last step still says the right answer; no mention of a film, story or picture. Keep the exact subject words (province stays province, Act stays Act) and keep every number and its unit."""
def block(it):
    o=[]
    for n,q in enumerate(it['Q'],1):
        o+=[f"=== Q{n}",f"QUESTION: {q['q']}",f"ANSWER: {q['a']}",f"REASON: {q['y']}",f"FACTS: {q['f']}",f"LABELS in the drawing: {q['lab']}"]
        o+=[f"{i+1}: {e.replace(' ~ ',' | ',1)}" for i,e in enumerate(e for k,e in it['L'] if k.split('|')[0]==q['id'])]
    return '\n'.join(o)
def p_make(it):
    return f"""You repair step texts for exam students in India. Do not search the internet.

{RULE}

Below are {len(it['Q'])} questions. Under each one stand its steps: number, title, sentence. Read each question as a new student. For every question write
Q1 OK
if no step is weak, or one line for every weak step (and for a step that must change with it):
Q1 | step number | new title | new sentence
Put | PICTURE at the end of the line if the drawing itself must be about a thing that has nothing to do with the question.
{NEWR}
Write nothing else. Every question needs its line. After the last line write only the word DONE

"""+block(it)
def p_check(it,c):
    o=[]
    for n,q in enumerate(it['Q'],1):
        o+=[f"=== Q{n}",f"QUESTION: {q['q']}",f"ANSWER: {q['a']}",f"REASON: {q['y']}",f"FACTS: {q['f']}"]
        for i,(k,e) in enumerate((k,e) for k,e in it['L'] if k.split('|')[0]==q['id']):
            t=c[k].split(' ##')[0];o.append(f"{i+1}: {t.replace(' ~ ',' | ',1)}"+(f"   (before: {e.split(' ~ ',1)[1]})" if t!=e else ''))
    return f"""You are a careful teacher. You check step texts for exam students in India. Do not search the internet. Somebody else already repaired some steps (the old sentence stands behind "before").

{RULE}

Find only REAL problems: a step that is still weak, a fact that is wrong or stands in neither FACTS nor QUESTION nor ANSWER nor REASON, a repaired step that lost something important, steps that no longer fit together, broken English. Do not change a good step.
For each problem write exactly
FIX Q1 | step number | the problem in a few words | complete new title | complete new sentence
{NEWR}
If there is no problem at all, write NO FIX, and on the next line write CHECKED: and one English sentence of 20 to 30 words that names the questions you compared most carefully and why they are clear.
The very last line is only the word DONE

"""+'\n'.join(o)
clean=lambda R:re.sub(r'\*\*|`|\u200e|\u200f','',R).replace('\u00a0',' ').replace('\\|','|')
def ids(L):
    o=[]
    for k,_ in L:
        q=k.split('|')[0]
        if q not in o:o.append(q)
    return o
def parse_m(R,L):
    R=clean(R);I=ids(L);E=dict(L);d={}
    for n,q in enumerate(I,1):
        K=[k for k,_ in L if k.split('|')[0]==q];C=re.findall(rf'^\W*Q{n}\s*\|\s*(\d+)\s*\|\s*([^|\n]+)\|\s*([^|\n]+?)\s*(\|\s*PICTURE.*)?$',R,re.M)
        if not C and not re.search(rf'^\W*Q{n}\b\W*OK\b',R,re.M):continue
        for k in K:d[k]=E[k]
        for s,t,x,p in C:
            if 1<=int(s)<=len(K):d[K[int(s)-1]]=f'{t.strip()} ~ {x.strip()}'+(' ##PICTURE' if p else '')
    return d
def parse_c(R,L):
    R=clean(R);I=ids(L);X={}
    for n,s,w,t,x in re.findall(r'FIX\s*Q(\d+)\s*\|\s*(?:step\s*)?(\d+)\s*\|([^|\n]*)\|\s*([^|\n]+)\|\s*([^|\n]+)',R):
        if 1<=int(n)<=len(I):
            k=f'{I[int(n)-1]}|{int(s)-1}'
            if k in dict(L):X[k]=(w.strip(),f'{t.strip()} ~ {x.strip()}')
    return X,bool(re.search(r'NO FIX|FIX\s*Q\d+\s*\|',R))
def fault(e,t,lg):
    if not t:return 'missing'
    if t==e:return ''
    a,_,x=t.split(' ##')[0].partition(' ~ ')
    if not a or not x:return 'form'
    if len(x.split())>30 or len(x)>190:return 'too long'
    if len(a)>40:return 'title too long'
    if re.search(r'\b(film|story|video|drawing|picture shows|FACTS|LABELS)\b',x) and not re.search(r'\b(film|story|video|drawing)\b',e):return 'speaks about the film'
    if len(x.split())<3 and len(e.split())>6:return 'too short'
    return ''
def test(L,d,lg):return [(k,f) for k,e in L if (f:=fault(e,d.get(k),lg))]
