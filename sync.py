"""Owner project and skill synchronization. Never checks out or executes target project files."""
from pathlib import Path
from functools import cache
from skills import CATALOG, PREFIX, LOCK, snapshot, fingerprint, plan
import json, hashlib, subprocess, tempfile, os, re, sys, base64, shutil

GIT=shutil.which('git')
GH=shutil.which('gh')
OWNER=os.environ['GITHUB_REPOSITORY_OWNER']
UID=int(os.environ['GITHUB_REPOSITORY_OWNER_ID'])
SOURCE=os.environ['SOURCE_REPO']
ROOT=Path(os.environ['BUNDLE_DIR']).resolve()
CONTROL=OWNER+'/'+SOURCE

def run(args,cwd=ROOT,data=None):
    out=subprocess.run(args,cwd=cwd,input=data,capture_output=True,timeout=240,env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GCM_INTERACTIVE':'never','GH_PROMPT_DISABLED':'1'})
    if out.returncode:
        raise RuntimeError('Command failed: '+Path(args[0]).name)
    return out.stdout
def api(path):
    return json.loads(run([GH,'api','--hostname','github.com','--paginate','--slurp',path]))
@cache
def installed():
    files={}
    entries=run([GIT,'ls-tree','-rz','HEAD','--','.agents','AGENTS.md','CLAUDE.md','GEMINI.md',
                 '.github/copilot-instructions.md','.cursor/rules/owner.mdc','.windsurf/rules/owner.md'])
    for item in entries.split(b'\0'):
        if not item: continue
        meta,p=item.split(b'\t',1)
        mode,kind,oid=meta.decode().split()
        if mode not in ('100644','100755'): raise ValueError('unsupported file')
        files[p.decode()]=(mode,run([GIT,'cat-file','blob',oid]))
    if CATALOG not in files or 'AGENTS.md' not in files:
        raise ValueError('unexpected bundle contents')
    return files


@cache
def latest():
    return snapshot(os.environ['UPSTREAM_DIR'], installed()[CATALOG][1])


def bundle():
    rules = {p:v for p,v in installed().items() if not p.startswith('.agents/')}
    return {**rules, **latest()}


def merge(path,old,body):
    if old==body or not old:return body
    if path.startswith('.agents/'):
        if old.replace(b'\r\n',b'\n')==body:return old
        raise ValueError('local skill collision: '+path)
    text=old.decode('utf-8-sig').replace('\r\n','\n')
    add=body.decode().strip()
    if path=='AGENTS.md':
        add=add.split('\n',1)[1].strip()
        if add.splitlines()[0] in text and add not in text:
            raise ValueError('custom owner rules already present')
    elif path.startswith(('.cursor/','.windsurf/')):
        if not text.startswith(add.split('---\n',2)[0]+'---\n'+add.split('---\n',2)[1]+'---\n'):
            raise ValueError('incompatible rule header: '+path)
        add=add.split('---\n',2)[2].strip()
    if add in text:return old
    if path in ('GEMINI.md','CLAUDE.md') and re.search(r'(?m)^@(?:\./)?AGENTS\.md\s*$',text):return old
    return old+b'\n\n'+add.encode()+b'\n'
def bootstrap(url,default,confirm=lambda:None,update=False):
    with tempfile.TemporaryDirectory(prefix='owner-init-') as tmp:
        def git(*args,data=None):
            return run([GIT,'-c','credential.helper=','-c','credential.helper=!gh auth git-credential','-c','core.hooksPath=disabled-hooks','-c','commit.gpgSign=false',*args],tmp,data)
        git('init','--bare','-q','--initial-branch=main')
        git('remote','add','origin',url)
        refs={l.split()[1]:l.split()[0] for l in git('ls-remote','--heads','origin').decode().splitlines()}
        target='refs/heads/main'
        base=target if target in refs else 'refs/heads/'+default
        if refs and base not in refs:raise ValueError('default branch not available')
        parent=refs.get(base)
        existing={}
        if parent:
            git('fetch','-q','--depth=1','--no-tags','--filter=blob:none','origin',base)
            if git('rev-parse','FETCH_HEAD').decode().strip()!=parent:raise ValueError('branch changed')
            git('read-tree',parent)
            for record in git('ls-tree','-rz','--full-tree',parent).split(b'\0'):
                if not record:continue
                info,path=record.split(b'\t',1)
                existing[path.decode(errors='surrogateescape')]=info.decode().split()
        lower={k.casefold():k for k in existing}
        changes=[]
        if update:
            if LOCK in existing:
                if existing[LOCK][0] != '100644':
                    raise ValueError('Invalid lock mode')
                previous=json.loads(git('cat-file','blob',existing[LOCK][2]))['files']
            else:
                previous={p:fingerprint(*v) for p,v in installed().items()
                          if p==CATALOG or p.startswith(PREFIX)}
            current={p:m+':'+oid for p,(m,_,oid) in existing.items() if p.startswith('.agents/')}
            selected=plan(latest(),current,previous)
        else:
            selected=bundle()
        for path,(mode,x) in selected.items():
            if lower.get(path.casefold(),path)!=path or any(k.casefold().startswith(path.casefold()+'/') for k in existing):
                raise ValueError('path collision: '+path)
            for folder in Path(path).parents:
                if folder.as_posix().casefold() in lower:raise ValueError('non-directory parent')
            oid=hashlib.sha1(b'blob %d\0'%len(x)+x).hexdigest()
            if path in existing and not update:
                mode,kind,old=existing[path]
                if mode not in ('100644','100755'):raise ValueError('non-file: '+path)
                if old==oid:continue
                prev=git('cat-file','blob',old)
                x=merge(path,prev,x)
                if x==prev:continue
            if path=='AGENTS.md' and len(x)>32768:raise ValueError('AGENTS.md exceeds 32 KiB')
            obj=git('hash-object','-w','--stdin',data=x).decode().strip()
            changes.append(f'{mode} {obj}\t{path}\n')
        if not changes and target in refs:return 'already configured'
        if changes:
            git('update-index','--index-info',data=''.join(changes).encode())
            tree=git('write-tree').decode().strip()
            oid=git('-c','user.name='+OWNER,'-c',f'user.email={UID}+{OWNER}@users.noreply.github.com','commit-tree',tree,*(['-p',parent] if parent else []),'-m','chore: sync portable agent skills [skip ci]').decode().strip()
        else:oid=parent
        confirm()
        if git('ls-remote','--heads','origin',target).decode().split()[:1]!=([refs[target]] if target in refs else []):raise ValueError('main changed')
        git('push','-q','origin',oid+':'+target)
        if git('ls-remote','--heads','origin',target).decode().split()[0]!=oid:raise ValueError('verify main')
        return oid
def main():
    if os.environ.get('GITHUB_REPOSITORY').split('/')[0]!=OWNER: raise ValueError('wrong control repository')
    if not os.environ.get('GH_TOKEN'):raise ValueError('Missing GitHub App token')
    state=ROOT/'seen.json'
    seen=set(json.loads(state.read_text()))
    failed=0
    pages=api('installation/repositories?per_page=100')
    if not any(r['full_name']==CONTROL for page in pages for r in page['repositories']):
        raise ValueError('App installation does not include control repository')
    refresh = installed().get(LOCK) != latest()[LOCK] or os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
    repos = [r for page in pages for r in page['repositories']]
    # Commit the reference snapshot last so partial runs are retried.
    for r in sorted(repos,key=lambda item:item['full_name']==CONTROL):
        rid=r['id']
        control=r['full_name']==CONTROL
        if r['full_name']==os.environ['GITHUB_REPOSITORY'] or r['owner']['id']!=UID or r['fork'] or r['archived'] or r['disabled']:
            continue
        if control and failed:
            continue
        update=rid in seen or control
        name=r['name']
        if update and (not refresh or (name==OWNER and not r.get('size'))):
            continue
        if not re.fullmatch('[a-zA-Z0-9_.-]+',name):
            raise ValueError('repository name')
        def confirm():
            live=api(f'repos/{OWNER}/{name}')[0]
            if live['id']!=rid or live['owner']['id']!=UID or live['fork'] or live['archived']:
                raise ValueError('repository changed')
        try:
            status=bootstrap(f'https://github.com/{OWNER}/{name}.git',r['default_branch'],confirm,update)
            if not update:
                seen.add(rid)
                save_state(seen)
            print('Project current' if status=='already configured' else 'Project synchronized')
        except Exception as error:
            failed+=1
            reason = 'local edits' if str(error)=='Local skill conflict' else 'check permissions or file compatibility'
            print('Sync failed:',reason,file=sys.stderr)
    print('Errors:',failed)
    return int(bool(failed))

def save_state(seen):
    path='repos/'+CONTROL+'/contents/seen.json'
    current=api(path+'?ref=main')[0]
    prior=set(json.loads(base64.b64decode(current['content'])))
    data=base64.b64encode(json.dumps(sorted(prior | seen)).encode()).decode()
    payload=dict(branch='main',sha=current['sha'],content=data,message='chore: record initialized project IDs [skip ci]')
    run([GH,'api','--method','PUT',path,'--input','-'],data=json.dumps(payload).encode())

if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception:
        sys.exit('Could not complete project setup. Check installation scope and source repository.')
