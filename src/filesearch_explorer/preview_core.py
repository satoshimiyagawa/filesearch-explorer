"""DB-only preview. Never opens or stats a source file."""
import re
from .FileSearch_v1_9 import norm_text, norm_path, unpack_body

MAX_HITS = 500
CONTEXT = 85

def positive_terms(query):
    terms=[]
    for raw in re.findall(r'(?:[^\s"]|"[^"]*")+', query):
        v=norm_text(raw.replace('"',''))
        if v and not v.startswith(('-', 'root:', 'ext:', 'path:', 'name:')) and v not in terms:
            terms.append(v)
    return terms

def excerpts(body, terms, limit=MAX_HITS):
    if not body or not terms:return [],0
    pattern=re.compile('|'.join(re.escape(t) for t in sorted(set(terms),key=lambda t:(-len(t),t))))
    snippets=[]; count=0
    for m in pattern.finditer(body):
        count+=1
        if len(snippets)<limit:
            a=max(0,m.start()-CONTEXT);b=min(len(body),m.end()+CONTEXT)
            snippets.append(('…' if a else '',body[a:m.start()],m.group(),body[m.end():b],'…' if b<len(body) else ''))
    return snippets,count

def load_preview(db,path,query='',regex_mode=False):
    with db.connect() as c:
        c.execute('PRAGMA query_only=ON')
        r=c.execute('SELECT f.filename, f.modified,f.size,f.parse_state,f.content_search FROM files f JOIN search_roots r ON r.id=f.root_id WHERE f.normalized_path=? AND r.enabled=1',(norm_path(path),)).fetchone()
    if r is None:return None
    body=unpack_body(r['content_search']) or ''
    capped=False
    if regex_mode and query:
        from .regex_search import RegexMatcher
        snippets,count,capped=RegexMatcher(query,seconds=3).excerpts(body)
    else:snippets,count=excerpts(body,positive_terms(query))
    return dict(filename=r['filename'],modified=r['modified'],size=r['size'],state=r['parse_state'],snippets=snippets,count=count,capped=capped,opening=body[:1800],truncated=len(body)>1800)
