"""Offline contract tests for the owner-only read boundary."""

import importlib.util
import json
import os
from pathlib import Path
import sys
import types
import unittest
import uuid
import time
from unittest.mock import patch

try:
    import boto3
except ModuleNotFoundError:
    sys.modules.setdefault("boto3", types.SimpleNamespace(client=lambda _: None))
spec = importlib.util.spec_from_file_location("page_handler", Path(__file__).parent / "lambda" / "handler.py")
page = importlib.util.module_from_spec(spec)
spec.loader.exec_module(page)


def event(profile="alex-de", limit="20", offset="0", owner=True, **query):
    claims = {"authVersion":"cookie-v1", "sub":"synthetic-owner", "issuer":"https://synthetic-issuer.test",
              "owner":"true", "sessionExpires":int(time.time())+600, "accessExpires":int(time.time())+300} if owner else {}
    return {"rawPath": "/vacancies", "queryStringParameters":
            {"profile": profile, "limit": limit, "offset": offset, **query},
            "requestContext": {"authorizer": {"lambda": claims}}}


def row(url="https://jobs.example.test/posting/1", reasons=None, unknowns=None):
    values = [1, 10, "Senior Java Engineer", "Example Employer", url, "NEEDS_REVIEW", "PREFERRED",
              json.dumps(reasons or ["ROLE_PREFERRED"]),
              json.dumps(unknowns or ["WORK_ELIGIBILITY_UNCONFIRMED", "SALARY_UNKNOWN"]),
              "v1", "a" * 64, None, None, None, None]
    return [{"isNull": True} if v is None else {"longValue": v} if isinstance(v, int)
            else {"stringValue": v} for v in values]


def projected_records(records, sql):
    if "public.website_vacancy_cohort(NULL)" not in sql: return records
    result=[]
    for original in records or [[]]:
        cells=list(original)
        while len(cells)<45: cells.append({"isNull":True})
        if len(original)<=24: cells[24]={"longValue":len(records)}
        if len(original)<=36: cells[36]={"stringValue":"{}"}
        if len(original)<=44: cells[44]={"stringValue":"AVAILABLE"}
        if "AS skills_counts" in sql and len(cells)<51:
            while len(cells)<51: cells.append({"isNull":True})
            cells[48]={"stringValue":json.dumps(dict(excluded=False,state="INACTIVE",reason="NOT_ACTIVATED",blockerCount=0,calculationId=None))}
            cells[49]={"stringValue":json.dumps(dict(normal=len(records),excluded=0))}
            cells[50]={"stringValue":json.dumps(dict(state="UNAVAILABLE"))}
        result.append(cells)
    return result


class FakeDataApi:
    def __init__(self, records=None, fail=False):
        self.records = records if records is not None else []
        self.fail = fail
        self.calls = []

    def execute_statement(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("synthetic secret value must not leak")
        return {"records": projected_records(self.records,kwargs["sql"])}


class PageTest(unittest.TestCase):
    def test_brand_asset_is_exact_approved_png_in_both_archives_and_handler(self):
        import base64
        import re
        import tempfile
        import zipfile
        from unittest.mock import patch
        from infra.release.core import LAMBDAS, package
        root = Path(__file__).resolve().parents[2]
        approved = (root / "docs/design/telegram-job-agent-ai-avatar.png").read_bytes()
        encoded = (root / "infra/page/lambda/brand-icon.png.base64").read_text().strip()
        self.assertEqual(approved, base64.b64decode(encoded, validate=True))
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "page.zip"
            package(root, "page", archive)
            with zipfile.ZipFile(archive) as zipped:
                self.assertEqual(set(LAMBDAS["page"][3]), set(zipped.namelist()))
                terraform = (root / "infra/terraform/vacancy_page.tf").read_text()
                declaration = terraform.split('data "archive_file" "vacancy_page" {', 1)[1].split('\n}', 1)[0]
                self.assertEqual(set(zipped.namelist()), set(re.findall(r'filename = "([^\"]+)"', declaration)))
                zipped.extractall(directory)
            namespace = {"__file__": str(Path(directory) / "handler.py"), "__name__": "isolated_page"}
            exec(compile((Path(directory) / "handler.py").read_text(), "handler.py", "exec"), namespace)
            with patch.object(page.boto3, "client", side_effect=AssertionError("Static assets need no SDK calls")):
                response = namespace["handler"]({"rawPath":"/", "queryStringParameters":{"asset":"brand-icon"}}, None)
                html = namespace["handler"]({"rawPath":"/"}, None)
            self.assertEqual(200, response["statusCode"])
            self.assertEqual("image/png", response["headers"]["Content-Type"])
            self.assertTrue(response["isBase64Encoded"])
            self.assertEqual(approved, base64.b64decode(response["body"], validate=True))
            self.assertIn("img-src 'self';", html["headers"]["Content-Security-Policy"])
            self.assertNotIn("data:", html["headers"]["Content-Security-Policy"])
            self.assertIn('<img src="/?asset=brand-icon" width="40" height="40" alt="">', html["body"])
            routes = terraform.split('"page_assets"', 1)[1].split('\n}', 1)[0]
            self.assertIn('"/"', routes)
            self.assertNotIn('"/brand-icon.png"', routes)
            self.assertEqual("no-store", response["headers"]["Cache-Control"])

    def test_brand_query_preserves_root_and_session_queries_without_an_extra_route(self):
        with patch.object(page.boto3, "client", side_effect=AssertionError("Root requests need no SDK calls")):
            for query in [None, {}, {"code":"synthetic-code", "state":"synthetic-state"},
                          {"asset":"unknown"}, {"asset":"brand-icon", "state":"synthetic-state"}]:
                with self.subTest(query=query):
                    result = page.handler({"rawPath":"/", "queryStringParameters":query}, None)
                    self.assertEqual(200, result["statusCode"])
                    self.assertEqual("text/html; charset=utf-8", result["headers"]["Content-Type"])
                    self.assertNotIn("isBase64Encoded", result)
                    self.assertIn("Job Agent AI", result["body"])
            removed = page.handler({"rawPath":"/brand-icon.png"}, None)
            self.assertEqual(404, removed["statusCode"])


    def setUp(self):
        self.env = patch.dict(os.environ, {"DB_CLUSTER_ARN": "cluster-test",
                                           "DB_READER_SECRET_ARN": "secret-test",
                                           "COGNITO_ISSUER":"https://synthetic-issuer.test"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_website_current_archive_missing_boundary_and_decisions_scope(self):
        cells=projected_records([row()],page.SQL)[0]
        cells[44]={"stringValue":"UNAVAILABLE"}
        db=FakeDataApi([cells])
        self.assertEqual("COHORT_UNAVAILABLE",json.loads(page.read_page(event(),db)["body"])["code"])
        self.assertEqual(503,page.read_page(event(cohort="HISTORICAL"),db)["statusCode"])
        self.assertEqual(200,page.read_page(event(cohort="DECISIONS"),db)["statusCode"])
        self.assertIn("feedback_id IS NOT NULL",db.calls[-1]["sql"])
        self.assertNotIn("\n    AND (expires_at IS NULL OR expires_at > now())",db.calls[-1]["sql"])
        for value in ("ALL","INVALID","CURRENT' OR true"):
            bad=FakeDataApi();self.assertEqual(400,page.read_page(event(cohort=value),bad)["statusCode"]);self.assertEqual([],bad.calls)
        db=FakeDataApi([row()]);body=json.loads(page.read_page(event(),db)["body"])
        params={x["name"]:x["value"] for x in db.calls[0]["parameters"]}
        self.assertEqual("CURRENT",body["cohort"]);self.assertEqual("ALL",body["status"])
        self.assertEqual({"stringValue":"CURRENT"},params["cohort"])
        self.assertNotIn("telegram_selection_admission",db.calls[0]["sql"])

    def test_diagnostic_pages_bound_utf8_without_silent_skips(self):
        def cell(v):
            return {"longValue":v} if isinstance(v,int) else {"stringValue":v}
        record=[cell(v) for v in [1,"工程"*3000,"Employer","123456",None,None,"[]","[]",None,None,None] if v is not None]
        # Explicit layout preserves null diagnostic fields.
        values=[1,"工程"*3000,"Employer","123456",None,None,"[]","[]",None,None,None]
        record=[{"isNull":True} if v is None else cell(v) for v in values]
        response=page.read_linkedin(event(limit="20"),FakeDataApi([record]*21))
        body=json.loads(response["body"]);self.assertEqual(200,response["statusCode"])
        self.assertLessEqual(len(response["body"].encode()),page.MAX_BODY)
        self.assertEqual(len(body["items"]),body["nextOffset"]);self.assertGreater(len(body["items"]),0)
        huge=list(record);huge[1]=cell("工程"*page.MAX_BODY)
        self.assertEqual(413,page.read_linkedin(event(),FakeDataApi([huge]))["statusCode"])
        values=["source","alex-de","v1",1,1,1,0,1,0,0,"{}",json.dumps({"工程"*3000:1}),0,"2026-12-07T10:00:00Z"]
        record=[cell(v) for v in values]
        response=page.read_yield(event(),FakeDataApi([record]*21));body=json.loads(response["body"])
        self.assertEqual(200,response["statusCode"]);self.assertLessEqual(len(response["body"].encode()),page.MAX_BODY)
        self.assertEqual(len(body["rows"]),body["nextOffset"])
        self.assertEqual(413,page.bounded_report({"counts":{"工程"*page.MAX_BODY:1}},"QUALITY_TOO_LARGE")["statusCode"])

    def test_account_activation_preserves_owner_namespace_and_rejects_other_actor(self):
        class AccountDataApi(FakeDataApi):
            actor_result = "synthetic-owner"

            def execute_statement(self, **kwargs):
                self.calls.append(kwargs)
                if kwargs["sql"] == page.ACCOUNT_ACTOR_SQL:
                    return {"records": [[{"stringValue": self.actor_result}]]}
                return {"records": projected_records(self.records,kwargs["sql"])}

        with patch.dict(os.environ, {"ACCOUNT_FOUNDATION_ENABLED": "true"}):
            db = AccountDataApi([row()])
            payload = json.loads(page.read_page(event(), db)["body"])
            self.assertEqual("synthetic-owner", next(p["value"]["stringValue"]
                             for p in db.calls[1]["parameters"] if p["name"] == "owner"))
            self.assertEqual(10, payload["items"][0]["vacancyId"])
            self.assertEqual("https://synthetic-issuer.test", next(p["value"]["stringValue"]
                             for p in db.calls[0]["parameters"] if p["name"] == "issuer"))
            self.assertEqual("BROWSE", next(p["value"]["stringValue"]
                             for p in db.calls[0]["parameters"] if p["name"] == "capability"))
            db.actor_result = "acct_tester"
            self.assertEqual(403, page.read_page(event(), db)["statusCode"])
            self.assertEqual(page.ACCOUNT_ACTOR_SQL, db.calls[-1]["sql"])

    def test_account_activation_requires_verified_cookie_context(self):
        with patch.dict(os.environ, {"ACCOUNT_FOUNDATION_ENABLED": "true"}):
            db = FakeDataApi()
            self.assertEqual(403, page.read_page(event(owner=False), db)["statusCode"])
            self.assertFalse(db.calls)

    def test_account_activation_replays_pending_browser_request_unchanged(self):
        request = self.feedback_event(decision="NEED_MORE_INFO", reason="SALARY_UNKNOWN")
        request_id = json.loads(request["body"])["requestId"]
        record = [{"longValue": 3}, {"longValue": 10}, {"stringValue": "alex-de"},
                  {"stringValue": "a" * 64}, {"stringValue": "NEED_MORE_INFO"},
                  {"stringValue": "SALARY_UNKNOWN"}, {"isNull": True}]

        class AccountFeedbackDb:
            calls = []

            def execute_statement(self, **kwargs):
                self.calls.append(kwargs)
                if kwargs["sql"] == page.ACCOUNT_ACTOR_SQL:
                    return {"records": [[{"stringValue": "synthetic-owner"}]]}
                if kwargs["sql"] == page.INSERT_FEEDBACK_ACCOUNT_SQL:
                    return {"numberOfRecordsUpdated": 1 if len(self.calls) == 2 else 0}
                return {"records": projected_records([record],kwargs["sql"])}

        db = AccountFeedbackDb()
        with patch.dict(os.environ, {"ACCOUNT_FOUNDATION_ENABLED": "true",
                                  "DB_FEEDBACK_SECRET_ARN": "writer-secret-test"}):
            self.assertEqual(201, page.write_feedback(request, db)["statusCode"])
            self.assertEqual(200, page.write_feedback(request, db)["statusCode"])
        inserts = [call for call in db.calls if call["sql"] == page.INSERT_FEEDBACK_ACCOUNT_SQL]
        self.assertEqual(2, len(inserts))
        self.assertEqual([request_id, request_id],
                         [call["parameters"][0]["value"]["stringValue"] for call in inserts])
        self.assertEqual(["synthetic-owner", "synthetic-owner"],
                         [next(p["value"]["stringValue"] for p in call["parameters"]
                               if p["name"] == "owner") for call in inserts])
        self.assertIn("account_actor_for_cognito", page.INSERT_FEEDBACK_ACCOUNT_SQL)
        self.assertNotIn("account_actor_for_cognito", page.INSERT_FEEDBACK_SQL)

    def test_decide_check_is_repeated_inside_write_after_preliminary_lookup(self):
        request = self.feedback_event()

        class RevokedBetweenCalls:
            calls = []

            def execute_statement(self, **kwargs):
                self.calls.append(kwargs)
                if kwargs["sql"] == page.ACCOUNT_ACTOR_SQL:
                    return {"records": [[{"stringValue": "synthetic-owner"}]]}
                if kwargs["sql"] == page.INSERT_FEEDBACK_ACCOUNT_SQL:
                    return {"numberOfRecordsUpdated": 0}  # Grant expired or revoked in SQL.
                return {"records": []}

        db = RevokedBetweenCalls()
        with patch.dict(os.environ, {"ACCOUNT_FOUNDATION_ENABLED": "true",
                                  "DB_FEEDBACK_SECRET_ARN": "writer-secret-test"}):
            self.assertEqual(409, page.write_feedback(request, db)["statusCode"])
        self.assertEqual(page.INSERT_FEEDBACK_ACCOUNT_SQL, db.calls[1]["sql"])
        self.assertEqual("DECIDE", next(p["value"]["stringValue"] for p in db.calls[0]["parameters"]
                                         if p["name"] == "capability"))

    def test_acquired_excerpt_is_plain_data_with_unverified_dates_and_bounded_response(self):
        cells = row()
        extra = ["LINKEDIN", "CURRENT", "UNKNOWN", "CANDIDATE", False, None, "Berlin", "GERMANY", "Berlin", 20,
                 "ACQUIRED", None, "<script>not executable</script>" + "Java backend " * 500,
                 False, "2026-11-25", "2 days ago", "RELATIVE_DERIVED", "HYBRID", "UNVERIFIED", "2026-11-28T12:00:00Z", "SUMMARY_FALLBACK",
                 json.dumps({"pending": 2, "heldRecords": 10, "notices": [{"reason": "BUDGET_EXHAUSTED"}]})]
        cells += [{"isNull": True} if v is None else {"booleanValue": v} if isinstance(v, bool)
                  else {"longValue": v} if isinstance(v, int) else {"stringValue": v} for v in extra]
        db = FakeDataApi([cells for _ in range(20)])
        result = page.read_page(event(), db)
        self.assertEqual(200, result["statusCode"])
        payload = json.loads(result["body"])
        self.assertEqual(20, payload["total"])
        self.assertEqual(2,payload["enrichment"]["pending"])
        self.assertEqual("BUDGET_EXHAUSTED",payload["enrichment"]["notices"][0]["reason"])
        item = payload["items"][0]
        self.assertEqual("RELATIVE_DERIVED", item["datePrecision"])
        self.assertEqual("UNVERIFIED", item["availabilityStatus"])
        self.assertTrue(item["descriptionTruncated"])
        self.assertLessEqual(len(item["descriptionExcerpt"]), 600)
        self.assertLessEqual(len(result["body"].encode()), page.MAX_BODY)

    def test_rich_vacancies_shrink_to_serialized_byte_bound_without_skipping(self):
        def rich_row(number):
            cells = row(url=f"https://jobs.example.test/posting/{number}")
            cells[1] = {"longValue": number}
            cells[2] = {"stringValue": "München 工程 " + "α" * 700}
            extra = ["LINKEDIN", "CURRENT", "UNKNOWN", "CANDIDATE", False, None,
                     "München", "GERMANY", "München", 27, "ACQUIRED", None,
                     "Description " * 1000, False, None, None, "UNKNOWN", "REMOTE",
                     "UNVERIFIED", None, "ACQUIRED",
                     json.dumps({"pending": 2, "notices": [{"reason": "BUDGET_EXHAUSTED"}]}),
                     "country evidence " * 100, "c" * 64, "c" * 64, "review-v1",
                     json.dumps({"publication": {"kind": "UNKNOWN"}})]
            cells += [{"isNull": True} if value is None else {"booleanValue": value}
                      if isinstance(value, bool) else {"longValue": value}
                      if isinstance(value, int) else {"stringValue": value} for value in extra]
            return cells

        records = [rich_row(number) for number in range(1, 28)]

        class PagedDataApi(FakeDataApi):
            def execute_statement(self, **kwargs):
                self.calls.append(kwargs)
                params = {p["name"]: next(iter(p["value"].values())) for p in kwargs["parameters"]}
                return {"records": projected_records(records[params["offset"]:params["offset"] + params["limit"]],kwargs["sql"])}

        db = PagedDataApi()
        seen, offset, page_sizes = [], 0, []
        while True:
            result = page.read_page(event(offset=str(offset)), db)
            self.assertEqual(200, result["statusCode"])
            self.assertLessEqual(len(result["body"].encode("utf-8")), page.MAX_BODY)
            payload = json.loads(result["body"])
            self.assertEqual(27, payload["total"])
            self.assertEqual(2, payload["enrichment"]["pending"])
            self.assertTrue(all(item["reviewContext"]["hash"] == "c" * 64
                                and item["dateFacts"]["publication"]["kind"] == "UNKNOWN"
                                and item["countryEvidence"] for item in payload["items"]))
            seen.extend(item["vacancyId"] for item in payload["items"])
            page_sizes.append(len(payload["items"]))
            if payload["nextOffset"] is None:
                break
            self.assertEqual(offset + len(payload["items"]), payload["nextOffset"])
            self.assertGreater(payload["nextOffset"], offset)
            offset = payload["nextOffset"]
        self.assertLess(page_sizes[0], 20)
        self.assertEqual(list(range(1, 28)), seen)
        self.assertLess(page_sizes[-1], 20)

    def test_single_oversized_card_and_metadata_are_terminal(self):
        huge_card = row()
        huge_card[2] = {"stringValue": "Ω" * page.MAX_BODY}
        oversized = page.read_page(event(limit="1"), FakeDataApi([huge_card]))
        self.assertEqual(200, oversized["statusCode"])
        self.assertTrue(json.loads(oversized["body"])["items"][0]["summaryTruncated"])
        self.assertLessEqual(len(oversized["body"].encode()), page.MAX_BODY)

        metadata = row()
        metadata += [{"isNull": True}] * 22
        metadata[36] = {"stringValue": json.dumps({"notice": "Ω" * page.MAX_BODY})}
        oversized = page.read_page(event(limit="1"), FakeDataApi([metadata]))
        self.assertEqual(413, oversized["statusCode"])
        self.assertEqual("VACANCY_METADATA_TOO_LARGE", json.loads(oversized["body"])["code"])
        self.assertLessEqual(len(oversized["body"].encode()), page.MAX_BODY)

    def test_exact_lookup_preserves_decision_context_and_rejects_oversized_card(self):
        cells = row()
        cells += [{"isNull": True}] * 27
        cells[36] = {"stringValue": "{}"}
        cells[38] = {"stringValue": "c" * 64}
        cells[41] = {"stringValue": json.dumps({"publication": {"kind": "UNKNOWN"}})}
        request = event()
        request["queryStringParameters"]["vacancyId"] = "10"
        db = FakeDataApi([cells])
        result = page.read_page(request, db)
        payload = json.loads(result["body"])
        self.assertEqual(200, result["statusCode"])
        self.assertIsNone(payload["nextOffset"])
        self.assertEqual(10, payload["items"][0]["vacancyId"])
        self.assertEqual("c" * 64, payload["items"][0]["reviewContext"]["hash"])
        self.assertEqual("UNKNOWN", payload["items"][0]["dateFacts"]["publication"]["kind"])
        self.assertEqual(page.skills_browse_sql(page.VACANCY_LOOKUP_SQL), db.calls[0]["sql"])
        self.assertEqual(2, next(p["value"]["longValue"] for p in db.calls[0]["parameters"]
                                 if p["name"] == "limit"))

        cells[2] = {"stringValue": "Ω" * page.MAX_BODY}
        oversized = page.read_page(request, FakeDataApi([cells]))
        self.assertEqual(413, oversized["statusCode"])
        self.assertEqual("VACANCY_CARD_TOO_LARGE", json.loads(oversized["body"])["code"])

    def test_shrunk_page_without_sql_lookahead_advances_by_returned_count(self):
        records = []
        for number in range(1, 4):
            cells = row(url=f"https://jobs.example.test/posting/{number}")
            cells[1] = {"longValue": number}
            cells[2] = {"stringValue": "T" * 25000}
            records.append(cells)
        db = FakeDataApi(records)
        first = json.loads(page.read_page(event(limit="3"), db)["body"])
        self.assertEqual(3, len(records))  # Exactly the requested rows; no SQL look-ahead row.
        self.assertEqual(3, len(first["items"]))
        self.assertIsNone(first["nextOffset"])
        self.assertEqual([1, 2, 3], [item["vacancyId"] for item in first["items"]])
        self.assertTrue(all(item["summaryTruncated"] for item in first["items"]))
        db.records = records[2:]
        last = json.loads(page.read_page(event(limit="3", offset="2"), db)["body"])
        self.assertEqual([3], [item["vacancyId"] for item in last["items"]])
        self.assertIsNone(last["nextOffset"])

    def test_shrunk_page_respects_max_offset(self):
        cells = []
        for number in (1001, 1002, 1003):
            item = row(url=f"https://jobs.example.test/posting/{number}")
            item[1] = {"longValue": number}
            item[2] = {"stringValue": "T" * 32000}
            cells.append(item)
        db = FakeDataApi(cells)
        at_boundary = json.loads(page.read_page(event(limit="2", offset="999"), db)["body"])
        self.assertEqual([1001,1002], [item["vacancyId"] for item in at_boundary["items"]])
        self.assertIsNone(at_boundary["nextOffset"])
        self.assertTrue(at_boundary["pageLimitReached"])
        beyond_boundary = json.loads(page.read_page(event(limit="2", offset="1000"), db)["body"])
        self.assertEqual([1001,1002], [item["vacancyId"] for item in beyond_boundary["items"]])
        self.assertIsNone(beyond_boundary["nextOffset"])
        self.assertTrue(beyond_boundary["pageLimitReached"])

    def test_read_failures_identify_only_confirmed_resume_without_private_details(self):
        class Failure(Exception):
            response = {"Error": {"Code": "DatabaseResumingException", "Message": "private SQL secret"}}
        with self.assertLogs(page.__name__, level="WARNING") as logs:
            result = page.read_failure(Failure("private detail"))
        self.assertEqual(503, result["statusCode"])
        self.assertEqual("DATABASE_RESUMING", json.loads(result["body"])["code"])
        self.assertNotIn("private", " ".join(logs.output) + result["body"])
        result = page.read_failure(RuntimeError("database might be waking"))
        self.assertEqual("READ_UNAVAILABLE", json.loads(result["body"])["code"])
        Failure.response["Error"]["Code"] = "AccessDeniedException"
        self.assertEqual("READ_FAILED", json.loads(page.read_failure(Failure())["body"])["code"])

    def test_session_context_rejects_bearer_forgery_and_expiry(self):
        forged = event()
        forged["requestContext"]["authorizer"] = {"jwt":{"claims":{"sub":"synthetic-owner", "cognito:groups":["job-agent-owner"]}}}
        self.assertFalse(page.authorized(forged))
        expired = event()
        expired["requestContext"]["authorizer"]["lambda"]["sessionExpires"] = 1
        self.assertFalse(page.authorized(expired))
        wrong_issuer = event()
        wrong_issuer["requestContext"]["authorizer"]["lambda"]["issuer"] = "https://wrong.test"
        self.assertFalse(page.authorized(wrong_issuer))
        self.assertTrue(page.authorized(event()))

    def test_market_analysis_denies_non_owner_before_database_access(self):
        request = {**event(owner=False), "rawPath": "/market-analysis"}
        request["requestContext"]["authorizer"]["lambda"] = {
            "sub": "synthetic-user", "cognito:groups": "[another-group]"}
        with patch.object(page.boto3, "client") as factory:
            result = page.handler(request, None)
        self.assertEqual(403, result["statusCode"])
        factory.assert_not_called()

    def test_market_analysis_labels_missing_collection_coverage_even_with_observations(self):
        empty = {"month": "2026-09", "total": 0, "overlap": 0, "sources": {}, "geographies": {},
                 "boards": [], "boardsTruncated": False}
        observed = {**empty, "month": "2026-10", "total": 2,
                    "sources": {"HIMALAYAS": 2}, "geographies": {"UNKNOWN": 2}}
        report = {"observationLimitExceeded": False, "months": [empty, observed]}
        db = FakeDataApi([[{"stringValue": json.dumps(report)}]])
        with patch.object(page.boto3, "client", return_value=db):
            result = page.handler({**event(), "rawPath": "/market-analysis"}, None)
        self.assertEqual(200, result["statusCode"])
        payload = json.loads(result["body"])
        self.assertEqual("UNKNOWN", payload["coverage"])
        before, after = payload["months"]
        self.assertEqual([0, 0, 0], [source["vacancies"] for source in before["sources"]])
        self.assertEqual([0, 2, 0], [source["vacancies"] for source in after["sources"]])
        self.assertTrue(all(source["coverage"] == "UNKNOWN"
                            for month in payload["months"] for source in month["sources"]))
        self.assertEqual([0, 0, 0, 0, 2], [row["vacancies"] for row in after["geographies"]])
        self.assertEqual("secret-test", db.calls[0]["secretArn"])

    def test_market_analysis_handles_capacity_and_database_errors_safely(self):
        oversized = FakeDataApi([[{"stringValue": '{"observationLimitExceeded":true}'}]])
        self.assertEqual(422, page.read_market_analysis(event(), oversized)["statusCode"])
        result = page.read_market_analysis(event(), FakeDataApi(fail=True))
        self.assertEqual(503, result["statusCode"])
        self.assertNotIn("synthetic secret", result["body"])

    def test_source_report_denies_access_before_creating_data_client(self):
        request = event(owner=False)
        request["rawPath"] = "/source-report"
        with patch.object(page.boto3, "client") as factory:
            self.assertEqual(403, page.handler(request, None)["statusCode"])
        factory.assert_not_called()

    def test_source_report_defaults_and_empty_channel_rows(self):
        request = {**event(), "rawPath": "/source-report", "queryStringParameters": None}
        raw = {"total": 0, "overlap": 0, "channels": [], "employers": [],
               "cohortExceeded": False, "employersTruncated": False}
        db = FakeDataApi([[{"stringValue": json.dumps(raw)}]])
        with patch.object(page.boto3, "client", return_value=db):
            result = page.handler(request, None)
        self.assertEqual(200, result["statusCode"])
        data = json.loads(result["body"])
        self.assertEqual(["LINKEDIN", "HIMALAYAS", "CAREER_BOARDS"], [r["channel"] for r in data["channels"]])
        self.assertEqual([0, 0, 0], [r["vacancies"] for r in data["channels"]])
        params = {p["name"]: page.cell_value(p["value"]) for p in db.calls[0]["parameters"]}
        self.assertEqual({"days": 30, "geography": "ALL", "cohort_limit": 5000, "employer_limit": 50}, params)

    def test_source_report_rejects_invalid_filters_and_sanitizes_read_errors(self):
        db = FakeDataApi(fail=True)
        invalid = {**event(), "queryStringParameters": {"days": "365", "geography": "WORLD"}}
        self.assertEqual(400, page.read_source_report(invalid, db)["statusCode"])
        self.assertEqual([], db.calls)
        valid = {**event(), "queryStringParameters": {"days": "7", "geography": "UNKNOWN"}}
        result = page.read_source_report(valid, db)
        self.assertEqual(503, result["statusCode"])
        self.assertNotIn("synthetic secret", result["body"])
        exceeded = FakeDataApi([[{"stringValue": '{"cohortExceeded":true}'}]])
        self.assertEqual(422, page.read_source_report(valid, exceeded)["statusCode"])

    def test_missing_owner_group_never_queries_database(self):
        db = FakeDataApi([row()])
        result = page.read_page(event(owner=False), db)
        self.assertEqual(403, result["statusCode"])
        self.assertEqual([], db.calls)

    def test_linkedin_observation_is_owner_only_and_not_a_confirmed_recommendation(self):
        values = [34, "Java Engineer", "Employer unknown", "123456", "NEEDS_REVIEW", "PREFERRED",
                  '["JAVA_BACKEND_CANDIDATE"]', '["WORK_ELIGIBILITY_UNCONFIRMED","SALARY_UNKNOWN"]',
                  "REMOTE_EUROPE", "Remote Europe", "Synthetic employer"]
        row_values = [{"longValue": value} if isinstance(value, int) else {"stringValue": value}
                      for value in values]
        db = FakeDataApi([row_values])
        request = event(profile="alex-at", limit="1")
        self.assertEqual(403, page.read_linkedin(event(owner=False), db)["statusCode"])
        self.assertEqual([], db.calls)
        result = json.loads(page.read_linkedin(request, db)["body"])
        self.assertEqual("alex-at", result["profile"])
        self.assertEqual("https://www.linkedin.com/jobs/view/123456/", result["items"][0]["url"])
        self.assertIsNone(result["items"][0]["employer"])
        self.assertEqual("Synthetic employer", result["items"][0]["advertisedEmployer"])
        self.assertIn("WORK_ELIGIBILITY_UNCONFIRMED", result["items"][0]["unknowns"])
        self.assertEqual("REMOTE_EUROPE", result["items"][0]["advertisedDirection"])
        self.assertEqual("Remote Europe", result["items"][0]["directionEvidence"])
        self.assertEqual("alex-at", db.calls[0]["parameters"][0]["value"]["stringValue"])
        pending = list(row_values)
        pending[4:8] = [{"isNull": True}] * 4
        db.records = [pending]
        pending_result = json.loads(page.read_linkedin(request, db)["body"])
        self.assertEqual("UNASSESSED", pending_result["items"][0]["decision"])
        self.assertIn("SALARY_UNKNOWN", pending_result["items"][0]["unknowns"])

    def test_profiles_are_parameterized_and_separate(self):
        db = FakeDataApi([row()])
        for profile in ("alex-de", "alex-at"):
            result = page.read_page(event(profile=profile), db)
            self.assertEqual(profile, json.loads(result["body"])["profile"])
        self.assertEqual(["alex-de", "alex-at"],
                         [call["parameters"][0]["value"]["stringValue"] for call in db.calls])
        self.assertNotIn("alex-de", page.SQL)
        self.assertEqual(400, page.read_page(event(profile="unknown"), db)["statusCode"])
        self.assertEqual(2, len(db.calls))

    def test_pagination_empty_result_and_limits(self):
        db = FakeDataApi([row(), row(), row()])
        result = json.loads(page.read_page(event(limit="2", offset="4"), db)["body"])
        self.assertEqual(2, len(result["items"]))
        self.assertEqual(6, result["nextOffset"])
        parameters = {parameter["name"]: parameter["value"] for parameter in db.calls[0]["parameters"]}
        self.assertEqual(3, parameters["limit"]["longValue"])
        self.assertEqual(4, parameters["offset"]["longValue"])
        db.records = []
        self.assertEqual({"profile": "alex-de", "source": "ALL", "status": "ALL", "cohort":"CURRENT", "skills":"NORMAL", "skillsCounts":{"normal":0,"excluded":0}, "offset":0,
                          "total": 0, "items": [], "nextOffset": None, "enrichment": {}},
                         json.loads(page.read_page(event(), db)["body"]))
        for bad in ("0", "21", "-1", "1e2"):
            self.assertEqual(400, page.read_page(event(limit=bad), db)["statusCode"])

    def test_exact_vacancy_lookup_is_owner_profile_scoped_and_validated(self):
        for profile in ("alex-de", "alex-at"):
            request = event(profile=profile)
            request["queryStringParameters"]["vacancyId"] = "10"
            db = FakeDataApi([row()])
            result = json.loads(page.read_page(request, db)["body"])
            self.assertEqual(profile, result["profile"])
            self.assertEqual([10], [item["vacancyId"] for item in result["items"]])
            params = {p["name"]: p["value"] for p in db.calls[0]["parameters"]}
            self.assertEqual({"longValue": 10}, params["vacancy_id"])
            self.assertEqual({"stringValue": "synthetic-owner"}, params["owner"])
            self.assertEqual({"longValue": 0}, params["offset"])
            self.assertEqual(page.skills_browse_sql(page.VACANCY_LOOKUP_SQL), db.calls[0]["sql"])
        for value in ("0", "-1", "1 OR true", "9007199254740992", ""):
            request = event(); request["queryStringParameters"]["vacancyId"] = value
            db = FakeDataApi()
            self.assertEqual(400, page.read_page(request, db)["statusCode"])
            self.assertEqual([], db.calls)
        for overrides in ({"profile":"invalid"}, {"source":"LINKEDIN"}, {"offset":"20"}, {"status":"SHORTLIST"}):
            request = event(); request["queryStringParameters"].update({"vacancyId":"10", **overrides})
            db = FakeDataApi()
            self.assertEqual(400, page.read_page(request, db)["statusCode"])
            self.assertEqual([], db.calls)
        request = event(owner=False); request["queryStringParameters"]["vacancyId"] = "10"
        db = FakeDataApi()
        self.assertEqual(403, page.read_page(request, db)["statusCode"])
        self.assertEqual([], db.calls)
        request = event(); request["queryStringParameters"]["vacancyId"] = "10"
        self.assertEqual([], json.loads(page.read_page(request, FakeDataApi())["body"])["items"])
        self.assertEqual(503, page.read_page(request, FakeDataApi(fail=True))["statusCode"])

    def test_shared_dates_are_plain_source_claims_and_do_not_fabricate_review(self):
        data = row()
        data += [{"isNull":True}] * (41-len(data))
        data[24] = {"longValue":1}
        data[36] = {"stringValue":"{}"}
        facts = {"version":"vacancy-dates-v1","firstStoredAt":"2026-11-29T12:00:00Z",
                 "publication":{"kind":"DATE_ONLY","precision":"PROVIDER_APPROXIMATE","value":"2026-11-28"},
                 "availability":{"status":"UNVERIFIED"}}
        data.append({"stringValue":json.dumps(facts)})
        result = page.read_page(event(), FakeDataApi([data]))
        self.assertEqual(200,result["statusCode"])
        item = json.loads(result["body"])["items"][0]
        self.assertEqual(facts,item["dateFacts"])
        self.assertFalse(item["reviewed"])
        self.assertIsNone(item["reviewContext"])

    def test_browse_filters_are_validated_and_parameterized_before_database_access(self):
        query={"publication":"KNOWN","publishedFrom":"2026-11-01","publishedTo":"2026-11-30",
               "reviewed":"REVIEWED","ownerDecision":"INTERESTED","availability":"OPEN",
               "geography":"GERMANY","arrangement":"REMOTE","sort":"OLDEST"}
        request=event(profile="alex-at");request["queryStringParameters"].update(query)
        db=FakeDataApi([row()]); result=page.read_page(request,db)
        self.assertEqual(200,result["statusCode"])
        call=db.calls[0]; params={item["name"]:page.cell_value(item["value"]) for item in call["parameters"]}
        self.assertEqual("alex-at",params["profile"])
        for key in ("publishedFrom","publishedTo","ownerDecision","availability","geography","arrangement"):
            self.assertEqual(query[key],params[key]); self.assertIn(":"+key,call["sql"])
        self.assertIn("publication_day ASC NULLS LAST",call["sql"])
        self.assertIn("feedback_id IS NOT NULL",call["sql"])
        self.assertIn("publication_day IS NOT NULL",call["sql"])
        self.assertNotIn("2026-11-01",call["sql"])
        for name,choices in page.BROWSE_CHOICES.items():
            for value in choices:
                request=event();request["queryStringParameters"][name]=value
                self.assertEqual(200,page.read_page(request,FakeDataApi())["statusCode"])
        invalid=[{key:"untrusted ' OR true"} for key in page.BROWSE_DEFAULTS]
        invalid += [{"publishedFrom":"2026-02-30"},{"publishedTo":"20261130"},
                    {"publishedFrom":"2026-11-30","publishedTo":"2026-11-01"},
                    {"publication":"UNKNOWN","publishedFrom":"2026-11-01"},
                    {"sort":None},{"reviewed":["ALL"]},{"publishedTo":True}]
        for values in invalid:
            request=event();request["queryStringParameters"].update(values);db=FakeDataApi()
            self.assertEqual(400,page.read_page(request,db)["statusCode"],values)
            self.assertEqual([],db.calls)

    def test_page_and_final_order_share_the_same_qualified_semantics(self):
        cases = [("NEWEST", page.SQL)]
        for direction in ("NEWEST", "OLDEST"):
            filters = page.browse_filters({"sort": direction, "publication": "KNOWN"})
            for cohort in (None, "CURRENT", "HISTORICAL", "DECISIONS"):
                sql, _ = page.filtered_vacancy_sql(filters, cohort)
                cases.append((direction, sql))
        for direction, sql in cases:
            with self.subTest(direction=direction, sql=sql):
                inner = page.publication_order(direction)
                outer = page.publication_order(direction, outer=True)
                self.assertIn("FROM filtered ORDER BY " + inner + " LIMIT :limit OFFSET :offset", sql)
                self.assertEqual(outer, sql.rsplit("\nORDER BY ", 1)[1].strip())
                self.assertEqual(inner, outer.replace("entries.", ""))
                self.assertNotIn("/* publication_order */", sql)
                self.assertNotIn("/* output_order */", sql)

    def test_browse_filters_keep_owner_authorization_and_exact_recovery_separate(self):
        request=event(owner=False);request["queryStringParameters"].update({"reviewed":"REVIEWED","ownerDecision":"INTERESTED"})
        db=FakeDataApi(); self.assertEqual(403,page.read_page(request,db)["statusCode"]);self.assertEqual([],db.calls)
        request=event();request["queryStringParameters"].update({"vacancyId":"10","status":"ALL"})
        db=FakeDataApi([row()]);self.assertEqual(200,page.read_page(request,db)["statusCode"])
        self.assertEqual(page.skills_browse_sql(page.VACANCY_LOOKUP_SQL),db.calls[0]["sql"])
        for name,value in {"geography":"AUSTRIA","reviewed":"UNREVIEWED","sort":"OLDEST"}.items():
            request["queryStringParameters"][name]=value;db=FakeDataApi()
            self.assertEqual(400,page.read_page(request,db)["statusCode"]);self.assertEqual([],db.calls)
            del request["queryStringParameters"][name]
        for decision,expected in (("NONE","feedback_id IS NULL"),("NOT_INTERESTED","owner_decision = :ownerDecision")):
            sql,_=page.filtered_vacancy_sql(page.browse_filters({"ownerDecision":decision}))
            self.assertIn(expected,sql)
        sql,_=page.filtered_vacancy_sql(page.browse_filters({"reviewed":"UNREVIEWED"}))
        self.assertIn("feedback_id IS NULL",sql)

    def test_pagination_cap_has_no_unrequestable_next_page(self):
        result=json.loads(page.read_page(event(limit="2",offset=str(page.MAX_OFFSET)),FakeDataApi([row(),row(),row()]))["body"])
        self.assertIsNone(result["nextOffset"])
        self.assertTrue(result["pageLimitReached"])

    def test_evidence_unknowns_and_unsafe_link(self):
        db = FakeDataApi([row(), row(url="javascript:alert(1)")])
        result = json.loads(page.read_page(event(), db)["body"])
        self.assertEqual(["ROLE_PREFERRED"], result["items"][0]["reasons"])
        self.assertEqual(["WORK_ELIGIBILITY_UNCONFIRMED", "SALARY_UNKNOWN"],
                         result["items"][0]["unknowns"])
        self.assertEqual(2, len(result["items"]))
        self.assertIsNone(result["items"][1]["url"])
        parameters = {p["name"]: p["value"] for p in db.calls[0]["parameters"]}
        self.assertEqual({"stringValue": "ALL"}, parameters["source"])
        self.assertEqual({"stringValue": "ALL"}, parameters["status"])

    def test_explicit_country_restriction_keeps_provenance_instead_of_missing_evidence_label(self):
        item = {"evaluationState": "CURRENT", "countryEligibility": "UNKNOWN", "decision": "NEEDS_REVIEW",
                "unknowns": ["WORK_ELIGIBILITY_UNCONFIRMED", "SALARY_UNKNOWN"],
                "countryEvidence": "source 42, description: Explicit work-location restriction: Remote work is limited to France."}
        explanation = page.explain_vacancy(item)
        self.assertIn("source 42", explanation["countryEvidence"])
        self.assertTrue(any("France" in q for q in explanation["questions"]))
        self.assertFalse(any("Permission to work from the selected country is unconfirmed" in q for q in explanation["questions"]))
        self.assertTrue(any("personal immigration" in q for q in explanation["questions"]))

    def test_salary_explanations_distinguish_comparison_ambiguity_and_missing_facts(self):
        fragments={'SALARY_NOT_COMPARABLE':'no conversion is assumed',
                   'SALARY_EVIDENCE_UNRESOLVED':'incomplete or conflicting',
                   'SALARY_FACTS_UNAVAILABLE':'does not mean the source omitted pay'}
        for code,fragment in fragments.items():
            explanation=page.explain_vacancy({'evaluationState':'CURRENT','unknowns':[code]})
            self.assertTrue(any(fragment in text for text in explanation['questions']),code)

    def test_filters_and_explanations_do_not_relabel_unknowns_or_history_as_current(self):
        request = event()
        request["queryStringParameters"].update(source="LINKEDIN", status="UNASSESSED")
        base = row()
        extra = ["LINKEDIN", "STALE", None, "CANDIDATE", False, None, None, "UNKNOWN", None, 1]
        base.extend({"isNull": True} if v is None else {"booleanValue": v} if isinstance(v, bool)
                    else {"longValue": v} if isinstance(v, int) else {"stringValue": v} for v in extra)
        db = FakeDataApi([base])
        body = json.loads(page.read_page(request, db)["body"])
        self.assertEqual(1, body["total"])
        explanation = body["items"][0]["explanation"]
        self.assertIn("earlier assessment", explanation["assessment"])
        self.assertIn("Java/backend evidence", explanation["relevance"])
        self.assertTrue(any("employer" in q for q in explanation["questions"]))
        self.assertIn("unavailable", explanation["failureEvidence"])
        self.assertNotIn("SALARY_UNKNOWN", json.dumps(explanation))
        request["queryStringParameters"]["source"] = "arbitrary SQL"
        self.assertEqual(400, page.read_page(request, db)["statusCode"])
        self.assertEqual(1, len(db.calls))

    def test_database_failure_is_safe_and_non_successful(self):
        result = page.read_page(event(), FakeDataApi(fail=True))
        self.assertEqual(503, result["statusCode"])
        self.assertNotIn("synthetic secret", result["body"])

    def test_null_database_cell_does_not_become_boolean_true(self):
        item = row()
        item[3] = {"isNull": True}
        self.assertIsNone(page.decode_row(item)["employer"])

    def test_diagnostics_are_owner_only_paginated_and_keep_unknowns_separate(self):
        values = ["greenhouse:demo", "alex-at", "v1", 3, 2, 1, 0, 1, 0, 0,
                  "{}", '{"WORK_ELIGIBILITY_UNCONFIRMED":1}', 1, "2026-11-14 12:00:00+00"]
        record = [{"longValue": value} if isinstance(value, int) else {"stringValue": value}
                  for value in values]
        db = FakeDataApi([record, record, record])
        denied = {**event(owner=False), "rawPath": "/yield"}
        self.assertEqual(403, page.read_yield(denied, db)["statusCode"])
        self.assertEqual([], db.calls)
        permitted = {**event(), "rawPath": "/yield"}
        permitted["queryStringParameters"] = {"limit": "1", "offset": "0"}
        result = json.loads(page.read_yield(permitted, db)["body"])
        self.assertEqual(1, result["rows"][0]["unknowns"]["WORK_ELIGIBILITY_UNCONFIRMED"])
        self.assertEqual({}, result["rows"][0]["exclusions"])
        self.assertEqual(1, result["nextOffset"])
        self.assertEqual("alex-de", db.calls[0]["parameters"][0]["value"]["stringValue"])
        self.assertEqual(2, db.calls[0]["parameters"][1]["value"]["longValue"])
        self.assertIn("active", result["window"])

    def test_quality_is_owner_only_profile_scoped_and_bounds_examples(self):
        values = [3, 2, 1, '{"SHORTLISTED":1,"COUNTRY_UNCONFIRMED":1,"UNEVALUATED":1}',
                  '{"EXPLICIT_COUNTRY_EXCLUSION":1}', '{"SALARY_UNKNOWN":2}', 1,
                  '[{"decision":"NOT_INTERESTED","reason":"SALARY","count":1}]',
                  '[{"stage":"SHORTLISTED","title":"Java Engineer","url":"https://jobs.example.test/1"},'
                  '{"stage":"EXCLUDED","title":"Unsafe","url":"javascript:alert(1)"}]',
                  1, "v2", "2026-11-15 12:00:00+00", None, False, 3, 1, 0, 0, 0,
                  0, 0, 0, 0, '{"greenhouse-board-v1":3}']
        record = [{"isNull": True} if value is None else {"booleanValue": value}
                  if isinstance(value, bool) else {"longValue": value} if isinstance(value, int)
                  else {"stringValue": value}
                  for value in values]
        db = FakeDataApi([record])
        self.assertEqual(403, page.read_quality(event(owner=False), db)["statusCode"])
        self.assertEqual([], db.calls)
        self.assertEqual(400, page.read_quality(event(profile="other"), db)["statusCode"])
        for profile in ("alex-de", "alex-at"):
            result = json.loads(page.read_quality(event(profile=profile), db)["body"])
            self.assertEqual(profile, result["profile"])
            self.assertEqual(3, result["stored"])
            self.assertEqual(1, result["feedbackVacancies"])
            self.assertEqual(1, len(result["examples"]))
            self.assertIn("No earlier registered profile version", result["comparison"]["summary"])
            self.assertEqual({"greenhouse-board-v1": 3}, result["sourceVersions"])
        self.assertEqual(["alex-de", "alex-at"],
                         [call["parameters"][0]["value"]["stringValue"] for call in db.calls])
        self.assertNotIn("alex-de", page.QUALITY_SQL)
        record[12] = {"stringValue": "v1"}
        record[13] = {"booleanValue": True}
        record[16] = {"longValue": 2}
        record[17] = {"longValue": 2}
        small = json.loads(page.read_quality(event(), db)["body"])["comparison"]
        self.assertIn("Too few vacancies", small["summary"])
        self.assertEqual(2, small["matchedVacancies"])
        record[13] = {"booleanValue": False}
        self.assertIn("same criteria hash", json.loads(page.read_quality(event(), db)["body"])
                      ["comparison"]["summary"])
        record[13] = {"booleanValue": True}
        record[14] = {"longValue": 20}
        record[15] = {"longValue": 12}
        record[16] = {"longValue": 11}
        record[17] = {"longValue": 10}
        record[18] = {"longValue": 1}
        self.assertIn("Too few matched vacancies", json.loads(page.read_quality(event(), db)["body"])
                      ["comparison"]["summary"])
        record[18] = {"longValue": 10}
        record[21] = {"longValue": 3}
        record[22] = {"longValue": 4}
        descriptive = json.loads(page.read_quality(event(), db)["body"])["comparison"]
        self.assertTrue(descriptive["descriptive"])
        self.assertIn("interested decisions were 4 before and 3 now", descriptive["summary"])
        record[14] = {"longValue": 1001}
        bounded = json.loads(page.read_quality(event(), db)["body"])["comparison"]
        self.assertFalse(bounded["descriptive"])
        self.assertIn("bounded to a partial sample", bounded["summary"])
        db.records = []
        self.assertEqual(503, page.read_quality(event(), db)["statusCode"])

    def feedback_event(self, **changes):
        values = {"requestId": str(uuid.uuid4()), "profile": "alex-de", "vacancyId": 10,
                  "context": {"version": "review-v1", "hash": "a" * 64},
                  "decision": "INTERESTED", "reason": None}
        values.update(changes)
        return {**event(), "rawPath": "/feedback", "body": json.dumps(values),
                "requestContext": {**event()["requestContext"], "http": {"method": "POST"}}}

    def test_reason_history_is_scoped_bounded_and_preserves_full_sets(self):
        query={"profile":"alex-de","vacancyId":"10","history":"decisions"}
        request={**event(),"queryStringParameters":query}
        record=[{'longValue':45},{'stringValue':'NEED_MORE_INFO'},{'stringValue':'SALARY_UNKNOWN'},
                {'stringValue':'["SALARY_UNKNOWN","OTHER"]'},{'stringValue':'2026-12-05T12:00:00Z'}]
        db=FakeDataApi(records=[record]*21)
        result=page.read_feedback_history(request,db)
        self.assertEqual(200,result['statusCode']);body=json.loads(result['body'])
        self.assertEqual(20,len(body['items']));self.assertEqual(45,body['nextBefore'])
        self.assertEqual(['SALARY_UNKNOWN','OTHER'],body['items'][0]['reasons'])
        self.assertEqual(page.FEEDBACK_HISTORY_SQL,db.calls[0]['sql'])
        self.assertIn(page.feedback_owner_sql('f'),db.calls[0]['sql'])
        self.assertNotIn('agent_accounts',db.calls[0]['sql'])
        with patch.dict(os.environ, {'ACCOUNT_FOUNDATION_ENABLED':'false',
                                     'LEGACY_FEEDBACK_OWNER_SUB':'synthetic-owner'}):
            db=FakeDataApi(records=[record])
            self.assertEqual(200,page.read_feedback_history(request,db)['statusCode'])
            params={p['name']:page.cell_value(p['value']) for p in db.calls[0]['parameters']}
            self.assertEqual('synthetic-owner',params['owner'])
            self.assertEqual('synthetic-owner',params['legacy_owner'])
        self.assertEqual(403,page.read_feedback_history({**request,'requestContext':event(owner=False)['requestContext']},db)['statusCode'])
        for invalid in ({**query,'vacancyId':True},{**query,'before':'0'},{**query,'profile':'another-profile'}):
            self.assertEqual(400,page.read_feedback_history({**request,'queryStringParameters':invalid},db)['statusCode'])

    def test_multiple_reason_input_and_legacy_retry_conflict(self):
        event=self.feedback_event(decision="NEED_MORE_INFO")
        data=json.loads(event['body']);data.pop('reason');data['reasons']=['OTHER','SALARY_UNKNOWN']
        event['body']=json.dumps(data)
        self.assertEqual(['SALARY_UNKNOWN','OTHER'],page.feedback_input(event)['reasons'])
        for reasons in ([],['OTHER','OTHER'],['TECH_STACK'],[None],"OTHER"):
            with self.subTest(reasons=reasons):
                invalid={**event,'body':json.dumps({**data,'reasons':reasons})}
                self.assertEqual(400,page.write_feedback(invalid,FakeDataApi())['statusCode'])
        mixed={**event,'body':json.dumps({**data,'reason':'OTHER'})}
        self.assertEqual(400,page.write_feedback(mixed,FakeDataApi())['statusCode'])
        class SavedMulti:
            def execute_statement(self,**kwargs):
                if 'INSERT INTO' in kwargs['sql']:return {'numberOfRecordsUpdated':0}
                return {'records':[[{'longValue':3},{'longValue':10},{'stringValue':'alex-de'},
                 {'stringValue':'a'*64},{'stringValue':'NEED_MORE_INFO'},{'stringValue':'SALARY_UNKNOWN'},
                 {'isNull':True},{'stringValue':'["SALARY_UNKNOWN","OTHER"]'}]]}
        with patch.dict(os.environ,{'DB_FEEDBACK_SECRET_ARN':'synthetic'}):
            self.assertEqual(200,page.write_feedback(event,SavedMulti())['statusCode'])
            legacy=self.feedback_event(requestId=data['requestId'],decision='NEED_MORE_INFO',reason='SALARY_UNKNOWN')
            self.assertEqual(409,page.write_feedback(legacy,SavedMulti())['statusCode'])
            changed={**event,'body':json.dumps({**data,'reasons':['OTHER']})}
            self.assertEqual(409,page.write_feedback(changed,SavedMulti())['statusCode'])

    def test_feedback_auth_and_decision_reason_contract(self):
        db = FakeDataApi()
        denied = self.feedback_event()
        denied["requestContext"]["authorizer"]["lambda"] = {}
        self.assertEqual(403, page.write_feedback(denied, db)["statusCode"])
        self.assertEqual([], db.calls)
        valid = self.feedback_event(decision="NOT_INTERESTED", reason="SALARY")
        self.assertEqual("NOT_INTERESTED", page.feedback_input(valid)["decision"])
        for wrong in (self.feedback_event(decision="NOT_INTERESTED", reason=None),
                      self.feedback_event(decision="NEED_MORE_INFO", reason="TECH_STACK"),
                      self.feedback_event(decision="INTERESTED", reason="OTHER"),
                      self.feedback_event(profile="other"),
                      self.feedback_event(vacancyId=True),
                      self.feedback_event(context={"version":"review-v1", "hash":"wrong"})):
            self.assertEqual(400, page.write_feedback(wrong, db)["statusCode"])
        self.assertEqual([], db.calls)

    def test_feedback_request_is_parameterized_and_retry_uses_same_identity(self):
        request = self.feedback_event(decision="NEED_MORE_INFO", reason="SALARY_UNKNOWN")
        payload = json.loads(request["body"])
        values = [3, 10, "alex-de", "a" * 64, "NEED_MORE_INFO", "SALARY_UNKNOWN", 1]
        record = [{"longValue": value} if isinstance(value, int) else {"stringValue": value}
                  for value in values]
        class FeedbackDb:
            def __init__(self):
                self.calls = []
            def execute_statement(self, **kwargs):
                self.calls.append(kwargs)
                if len(self.calls) % 2:
                    return {"numberOfRecordsUpdated": 1 if len(self.calls) == 1 else 0}
                return {"records": projected_records([record],kwargs["sql"])}
        db = FeedbackDb()
        with patch.dict(os.environ, {"DB_FEEDBACK_SECRET_ARN": "writer-secret-test"}):
            first = page.write_feedback(request, db)
            second = page.write_feedback(request, db)
        self.assertEqual(201, first["statusCode"])
        self.assertEqual(200, second["statusCode"])
        self.assertEqual(3, json.loads(first["body"])["feedbackId"])
        self.assertEqual(payload["requestId"], db.calls[0]["parameters"][0]["value"]["stringValue"])
        self.assertEqual("writer-secret-test", db.calls[0]["secretArn"])
        self.assertNotIn("alex-de", db.calls[0]["sql"])
        changed = {**request, "body": json.dumps({**payload, "decision": "INTERESTED", "reason": None})}
        with patch.dict(os.environ, {"DB_FEEDBACK_SECRET_ARN": "writer-secret-test"}):
            self.assertEqual(409, page.write_feedback(changed, db)["statusCode"])

    def test_committed_save_with_lost_response_retries_exactly_and_does_not_leak_another_owner(self):
        request = self.feedback_event()
        class LostResponseDb:
            saved = False
            def execute_statement(self, **kwargs):
                if "INSERT INTO" in kwargs["sql"]:
                    if not self.saved:
                        self.saved = True
                        raise RuntimeError("Lost response after commit")
                    return {"numberOfRecordsUpdated": 0}
                return {"records": [[{"longValue": 7},{"longValue": 10},{"stringValue": "alex-de"},
                    {"stringValue": "a"*64},{"stringValue": "INTERESTED"},{"isNull": True},{"isNull": True}]]}
        db = LostResponseDb()
        with patch.dict(os.environ, {"DB_FEEDBACK_SECRET_ARN": "writer-secret-test"}):
            self.assertEqual(503, page.write_feedback(request, db)["statusCode"])
            saved = page.write_feedback(request, db)
            self.assertEqual(200, saved["statusCode"])
            self.assertTrue(json.loads(saved["body"])["reviewed"])
            altered = {**request, "body": json.dumps({**json.loads(request["body"]), "context": {"version":"review-v1","hash":"b"*64}})}
            self.assertEqual(409, page.write_feedback(altered, db)["statusCode"])
        forged = self.feedback_event(ownerSubject="other-owner")
        self.assertEqual(400,page.write_feedback(forged, FakeDataApi())["statusCode"])
        self.assertIn("owner_subject=:owner", page.READ_FEEDBACK_SQL)

    def test_feedback_stale_or_failed_write_never_claims_success(self):
        request = self.feedback_event()
        class StaleDb:
            def execute_statement(self, **kwargs):
                return {"numberOfRecordsUpdated": 0} if "INSERT INTO" in kwargs["sql"] else {"records": []}
        with patch.dict(os.environ, {"DB_FEEDBACK_SECRET_ARN": "writer-secret-test"}):
            self.assertEqual(409, page.write_feedback(request, StaleDb())["statusCode"])
            failed = page.write_feedback(request, FakeDataApi(fail=True))
        self.assertEqual(503, failed["statusCode"])
        self.assertNotIn("synthetic secret", failed["body"])


if __name__ == "__main__":
    unittest.main()
