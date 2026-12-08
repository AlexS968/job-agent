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
    finally:sys.path.remove(directory)
    entries=[]
    def function(role, signature):
        require(re.fullmatch(r'public\.[a-z_]+\([a-z0-9_,\[\] ]*\)',signature),'ACL_FUNCTION_INVALID')
        entries.append({'check':f"has_function_privilege('{role}','{signature}','EXECUTE')",
                        'grant':f'GRANT EXECUTE ON FUNCTION {signature} TO {role}'})
    def columns(role, table, names, privilege):
        require(re.fullmatch('[a-z_]+',table) and privilege in ('SELECT','INSERT'),'ACL_COLUMN_INVALID')
        for name in sorted(set(names)):
            require(re.fullmatch('[a-z_]+',name),'ACL_COLUMN_INVALID')
            entries.append({'check':f"has_column_privilege('{role}','public.{table}','{name}','{privilege}')",
                            'grant':f'GRANT {privilege} ({name}) ON public.{table} TO {role}'})
    for f in worker.FUNCTIONS:function(worker.ROLE,f)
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
    return "SELECT json_object_agg(name,allowed)::text FROM (VALUES "+','.join(
        "('"+digest(e['grant'].encode())[:16]+"',"+e['check']+")" for e in entries)+') checks(name,allowed)'
