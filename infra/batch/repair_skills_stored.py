"""Bounded local JVM launcher. No AWS/provider client and no scheduled batch entry point."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time

MAIN='com.alexs.jobagent.skills.command.SkillsStoredRepairOperator'


def launch(command, freeze, report, timeout):
    report=Path(report)
    java_report=report.with_name(report.name+'.java.json')
    log=report.with_name(report.name+'.log')
    frozen_copy=report.with_name(report.name+'.freeze.json')
    # Exclusive creation preserves earlier evidence; Java also refuses replacement.
    if report.exists() or java_report.exists() or log.exists() or frozen_copy.exists():
        raise ValueError('Report paths already exist; select a new run identity')
    frozen=Path(freeze).read_bytes()
    if not 0<len(frozen)<=65536:
        raise ValueError('Invalid freeze size')
    result=dict(status='FAILED',freezeSha256=hashlib.sha256(frozen).hexdigest(),
                committedWritesUnknown=True,timeoutSeconds=timeout)
    # Reserve the outer receipt before the child can write any calculations.
    with report.open('x') as out:
        json.dump(dict(result,phase='STARTING'),out)
    started=time.monotonic()
    code=1
    child=None
    try:
        with frozen_copy.open('xb') as out:
            out.write(frozen)
        frozen_copy.chmod(0o400)
        with log.open('x') as output:
            child=subprocess.Popen([*command,'--freeze='+str(frozen_copy.resolve()),
                                    '--report='+str(java_report.resolve())],
                                   stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                code=child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid,signal.SIGKILL)
                child.wait()
                code=124
                result.update(status='TIMEOUT',committedWritesUnknown=True)
        result['childExitCode']=child.returncode
        if java_report.exists():
            child_result=json.loads(java_report.read_text())
            result['operator']=child_result
            if (code==0 and child_result.get('status')=='COMPLETE'
                    and child_result.get('freezeSha256')==result['freezeSha256']
                    and child_result.get('requested')==child_result.get('current')
                    and len(child_result.get('sources',[]))==child_result.get('requested')):
                result.update(status='COMPLETE',committedWritesUnknown=False)
            elif code!=124:
                result['status']='PARTIAL' if code==3 else 'FAILED'
                code=code or 1
        if code==0 and result['status']!='COMPLETE':
            code=1
    except Exception as failure:
        result.update(status='FAILED',errorType=type(failure).__name__)
        code=code or 1
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid,signal.SIGKILL)
            child.wait()
        result['exitCode']=code
        result['elapsedSeconds']=round(time.monotonic()-started,3)
        report.write_text(json.dumps(result,indent=2)+'\n')
    return code


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jar',type=Path,required=True)
    parser.add_argument('--freeze',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--budget-seconds',type=int,default=45,choices=range(1,61))
    parser.add_argument('--timeout-seconds',type=int,default=90,choices=range(10,121))
    args=parser.parse_args()
    if not args.jar.is_file() or args.timeout_seconds<=args.budget_seconds:
        parser.error('Existing reviewed jar and external timeout greater than calculation budget required')
    command=['java','-Dloader.main='+MAIN,'-cp',str(args.jar.resolve()),
             'org.springframework.boot.loader.launch.PropertiesLauncher','--budget-seconds='+str(args.budget_seconds)]
    try:
        return launch(command,args.freeze,args.report,args.timeout_seconds)
    except (ValueError,OSError) as failure:
        parser.error(str(failure))


if __name__=='__main__':
    raise SystemExit(main())
