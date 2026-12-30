from sync import *
import concurrent.futures
def test(branch):
 with tempfile.TemporaryDirectory() as td:
  def g(*a):return run([GIT,*a],td)
  default=branch or 'main'
  g('init','-q','-b',default)
  if branch:
   Path(td,'AGENTS.md').write_text('custom instructions')
   Path(td,'app.txt').write_text('keep')
   g('add','.')
   g('-c','user.name=Test','-c','user.email=test@example.com','commit','-qm','base')
  g('symbolic-ref','HEAD','refs/heads/idle')
  url=Path(td).as_uri()
  h=bootstrap(url,default)
  assert len(h)==40
  assert bootstrap(url,default)=='already configured'
  assert g('rev-parse','main').decode().strip()==h
  assert g('ls-tree','-r','--name-only','main').count(b'/SKILL.md')==sum(p.endswith('/SKILL.md') for p in latest())
  if branch:
   assert g('show','main:AGENTS.md').startswith(b'custom instructions')
   assert g('show','main:app.txt')==b'keep'
  print('verified',branch or 'empty')
with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(test,['main','trunk','']))
