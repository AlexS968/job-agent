"""Additive permission contracts reused from existing protected preparation tools."""
from pathlib import Path
import sys
import re
from .core import digest, require


def contracts():
    directory=str(Path(__file__).resolve().parents[1]/'page')
    sys.path.insert(0,directory)
    try:
        import prepare_reader as reader
        import prepare_feedback as writer
        import prepare_telegram_worker as worker
        import skills_permissions as skills
    finally:sys.path.remove(directory)
    entries=[]
    def function(role, signature):
        require(re.fullmatch(r'public\.[a-z_]+\((?:(?:public\.)?[a-z0-9_]+(?:\[\])?(?:,(?:public\.)?[a-z0-9_]+(?:\[\])?)*)?\)',signature),'ACL_FUNCTION_INVALID')
        entries.append({'check':f"has_function_privilege('{role}','{signature}','EXECUTE')",
                        'grant':f'GRANT EXECUTE ON FUNCTION {signature} TO {role}'})
    def columns(role, table, names, privilege):
        require(re.fullmatch('[a-z_]+',table) and privilege in ('SELECT','INSERT','UPDATE'),'ACL_COLUMN_INVALID')
        for name in sorted(set(names)):
            require(re.fullmatch('[a-z_]+',name),'ACL_COLUMN_INVALID')
            entries.append({'check':f"has_column_privilege('{role}','public.{table}','{name}','{privilege}')",
                            'grant':f'GRANT {privilege} ({name}) ON public.{table} TO {role}'})
    for f in worker.FUNCTIONS:function(worker.ROLE,f)
    function(reader.ROLE,skills.READER_FUNCTION)
    function(reader.ROLE,skills.RANK_FUNCTION)
    function(writer.ROLE,skills.WRITER_FUNCTION)
    function(writer.ROLE,skills.V2_WRITER_FUNCTION)
    for signature, caller in skills.ADVISORY_EXECUTION_CONTRACT:
        if caller:
            entries.append({'check':f"coalesce(has_function_privilege('{caller}',to_regprocedure('{signature}'),'EXECUTE'),false)",
                            'grant':f'GRANT EXECUTE ON FUNCTION {signature} TO {caller}'})
    for grant in skills.APP_GRANTS + skills.ADVISORY_APP_GRANTS:
        matched=re.fullmatch(r'GRANT (SELECT|INSERT|UPDATE) \(([^)]+)\) ON public\.([a-z_]+) TO job_agent_app;',grant)
        if matched:
            if matched[3].startswith('skill_llm_'):
                for name in sorted(c.strip() for c in matched[2].split(',')):
                    entries.append({'check':f"coalesce(has_column_privilege('job_agent_app',to_regclass('public.{matched[3]}'),'{name}','{matched[1]}'),false)",
                                    'grant':f'GRANT {matched[1]} ({name}) ON public.{matched[3]} TO job_agent_app'})
            else:
                columns('job_agent_app',matched[3],tuple(c.strip() for c in matched[2].split(',')),matched[1])
        elif grant.startswith('GRANT EXECUTE ON FUNCTION '):
            function('job_agent_app',grant.removeprefix('GRANT EXECUTE ON FUNCTION ').removesuffix(' TO job_agent_app;'))
        else:
            matched=re.fullmatch(r'GRANT DELETE ON ([a-z_.,]+) TO job_agent_app;',grant)
            require(matched is not None,'SKILLS_ACL_CONTRACT_INVALID')
            for table in matched[1].split(','):
                require(re.fullmatch(r'public\.[a-z_]+',table),'SKILLS_ACL_TABLE_INVALID')
                entries.append({'check':f"has_table_privilege('job_agent_app','{table}','DELETE')",
                                'grant':f'GRANT DELETE ON {table} TO job_agent_app'})
    reason=('public.review_reason_set(text,jsonb)','public.review_reasons_valid(text,text,jsonb)')
    for role in (reader.ROLE,writer.ROLE,'job_agent_app'):
        for f in reason:function(role,f)
    function(reader.ROLE,'public.source_facts_projection(jsonb,boolean)')
    function(reader.ROLE,'public.website_vacancy_cohort(bigint)')
    for table,names in reader.TABLE_COLUMNS.items():columns(reader.ROLE,table,names,'SELECT')
    columns(reader.ROLE,'review_feedback',writer.READ_COLUMNS,'SELECT')
    for table,names in writer.WRITER_SELECT.items():columns(writer.ROLE,table,names,'SELECT')
    columns(writer.ROLE,'review_feedback',writer.WRITER_INSERT,'INSERT')
    return sorted(entries,key=lambda x:x['grant'])


def query(entries):
    # Both expressions and grants originate in trusted committed contracts, not source data.
    from ..page import skills_permissions as skills
    boundary = skills.execution_boundary_sql()
    return "SELECT json_object_agg(name,allowed)::text FROM (VALUES "+','.join(
        "('"+digest(e['grant'].encode())[:16]+"',"+e['check']+")" for e in entries)+\
        ",('skills_execution_boundary',("+boundary+"))) checks(name,allowed)"
