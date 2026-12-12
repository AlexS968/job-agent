from pathlib import Path
import json,hashlib,subprocess,time
E=Path('/private/tmp/skills-v2-correction');W=E/'work'
context={};exec((E/'verify.py').read_text().split('files={',1)[0],context)
old=json.loads((E/'verification-source.json').read_text());h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
changed=[n for n,s in old['files'].items() if h(W/n)!=s and not n.startswith('docs/')]
assert sorted(changed)==['infra/page/tests/skills-v2-browser.cjs','infra/page/tests/skills_v2_browser_server.py'],changed
inputs={n:h(W/n) for n in old['files']};start=time.monotonic()
with (E/'final-browser-fixture-final.log').open('w') as log:
 r=subprocess.run(['node','infra/page/tests/skills-v2-browser.cjs'],cwd=W,env=context['env'],stdout=log,stderr=subprocess.STDOUT,timeout=120)
assert all(h(W/n)==s for n,s in inputs.items())
(E/'browser-fixture-repeat.json').write_text(json.dumps({'exit':r.returncode,'seconds':round(time.monotonic()-start,3),'changed_since_full_run':changed,'files':{n:inputs[n] for n in changed},'runtime_sources_byte_identical_to':old['identity']},indent=2))
print('Final connected browser fixture repeat:',r.returncode)
raise SystemExit(r.returncode)
