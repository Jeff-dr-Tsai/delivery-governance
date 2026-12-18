"""Generate v0.3 schemas and declarative test inputs, never governance results.

This program describes fixtures explicitly. It does not implement a state machine.
Expected values are reviewed contract assertions, not claimed observations.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://delivery-governance.example/contracts/"
DRAFT = "https://json-schema.org/draft/2020-12/schema"


def obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def arr(items):
    return {"type": "array", "items": items}


def ref(name, file="review"):
    return {"$ref": f"{file}.schema.json#/$defs/{name}"}


def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}


def write(path, value):
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def schemas():
    whitespace = r"\u0009-\u000d\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"
    ident = {"type": "string", "minLength": 1,
             "allOf": [{"pattern": "[^" + whitespace + "]"},
                       {"pattern": r"^[^\u0000-\u001f\u007f-\u009f]+(?![\s\S])"}]}
    text = {"type": "string", "minLength": 1, "pattern": "[^" + whitespace + "]"}
    nat = {"type": "integer", "minimum": 0}
    commit = {"type": "string", "pattern": r"^(?:[0-9a-f]{40}|[0-9a-f]{64})(?![\s\S])"}
    defs = {"Identifier": ident, "NonblankText": text, "Nat": nat, "CommitId": commit}
    defs["CiStream"] = obj({"issuerId": ident, "pipelineId": ident})
    defs["ReviewKey"] = obj({"reviewerId": ident, "reviewId": ident})
    defs["CiKey"] = obj({"stream": ref("CiStream"), "invocationId": ident})
    defs["ApprovalKey"] = obj({"approverId": ident, "approvalId": ident})
    defs["Scope"] = obj({"deliveryId": ident, "repositoryId": ident,
        "baselineCommit": commit, "targetCommit": commit, "attempt": nat, "policyVersion": ident})
    defs["NewFindingInput"] = obj({"findingId": ident,
        "severity": {"enum": ["P0", "P1", "P2", "P3"]}, "description": text})
    defs["FindingResolution"] = obj({"scope": ref("Scope"), "resolvedBy": ident,
        "resolutionEventId": ident, "resolutionSequence": nat, "evidenceRef": text})
    defs["Finding"] = obj({**defs["NewFindingInput"]["properties"],
        "createdBy": ident, "createdScope": ref("Scope"), "createdEventId": ident,
        "createdSequence": nat, "resolutions": arr(ref("FindingResolution"))})
    defs["ReviewEvidence"] = obj({"key": ref("ReviewKey"), "scope": ref("Scope"),
        "reviewerId": ident, "eventId": ident, "sequence": nat, "evidenceRef": text})
    defs["CiEvidence"] = obj({"key": ref("CiKey"), "scope": ref("Scope"),
        "reportedBy": {**ident, "description": "Engine-derived actorId of the accepted CI event; may differ from key.stream.issuerId."},
        "eventId": ident, "sequence": nat, "runOrdinal": nat,
        "result": {"enum": ["pass", "fail"]}, "evidenceRef": text})
    defs["ApprovalEvidence"] = obj({"key": ref("ApprovalKey"), "scope": ref("Scope"),
        "approvedBy": ident, "eventId": ident, "sequence": nat,
        "reviewRef": ref("ReviewKey"), "ciRef": ref("CiKey")})
    defs["MergeRecord"] = obj({"frozenScope": ref("Scope"), "mergedBy": ident,
        "mergeEventId": ident, "mergeSequence": nat, "reviewEvidenceRef": ref("ReviewKey"),
        "ciEvidenceRef": ref("CiKey"), "approvalEvidenceRef": ref("ApprovalKey")})
    write("contracts/review.schema.json", {"$schema": DRAFT, "$id": BASE + "review.schema.json",
        "title": "Shared input and engine-owned output types", "$defs": defs,
        "$ref": "#/$defs/NewFindingInput"})

    scope = {"scope": ref("Scope")}
    ci = {**scope, "stream": ref("CiStream"), "invocationId": ident,
          "runOrdinal": nat, "evidenceRef": text}
    payloads = {
        "Submit": {"newTarget": commit},
        "Resubmit": {"expectedOldScope": ref("Scope"), "newTarget": commit},
        "StartReview": scope,
        "RecordFinding": {**scope, "finding": ref("NewFindingInput")},
        "ResolveFinding": {**scope, "findingId": ident, "evidenceRef": text},
        "PassReview": {**scope, "reviewId": ident, "evidenceRef": text},
        "RejectReview": {**scope, "reviewId": ident, "reason": text},
        "PassCI": ci, "FailCI": ci,
        "Approve": {**scope, "approvalId": ident, "reviewRef": ref("ReviewKey"), "ciRef": ref("CiKey")},
        "RevokeApproval": {**scope, "approvalRef": ref("ApprovalKey"), "reason": text},
        "Merge": {**scope, "approvalRef": ref("ApprovalKey")},
    }
    event = obj({"eventId": ident, "deliveryId": ident, "actorId": ident,
        "expectedRevision": nat, "payload": {"oneOf": [
            obj({"type": {"const": tag}, **fields}) for tag, fields in payloads.items()]}})
    write("contracts/event.schema.json", {"$schema": DRAFT, "$id": BASE + "event.schema.json",
        "title": "Accepted event input contract", **event})

    phase = {"enum": ["DEVELOPING", "SUBMITTED", "REVIEWING", "CHANGES_REQUIRED", "REVIEW_PASSED", "MERGED"]}
    actor = obj({"id": ident, "kind": {"enum": ["human", "agent", "service"]},
        "roles": {**arr({"enum": ["Developer", "Reviewer", "Approver", "CI", "Controller"]}),
                  "uniqueItems": True}})
    policy = obj({"policyVersion": ident, "objectFormat": {"enum": ["sha1", "sha256"]},
        "actors": arr(actor), "requiredCiStream": ref("CiStream"),
        "requireDistinctReviewerAndApprover": {"type": "boolean"}})
    initial = obj({"deliveryId": ident, "repositoryId": ident,
        "developerId": ident, "modelBaselineCommit": commit})
    state = obj({"deliveryId": ident, "repositoryId": ident, "developerId": ident,
        "policyVersion": ident, "phase": phase, "modelBaselineCommit": commit,
        "targetCommit": nullable(commit), "attempt": nat, "findings": arr(ref("Finding")),
        "activeReviewEvidence": nullable(ref("ReviewEvidence")),
        "activeCiEvidence": nullable(ref("CiEvidence")),
        "activeApprovalEvidence": nullable(ref("ApprovalEvidence")),
        "ciHighWater": nullable(nat), "mergeRecord": nullable(ref("MergeRecord")),
        "auditTrail": arr(obj({"sequence": nat, "event": {"$ref": "event.schema.json"}}))})
    request = obj({"schemaVersion": {"const": "delivery-governance/0.3"},
        "mode": {"const": "model"}, "policy": {"$ref": "#/$defs/Policy"},
        "initial": {"$ref": "#/$defs/InitialInput"}, "events": arr({"$ref": "event.schema.json"})})
    write("contracts/delivery.schema.json", {"$schema": DRAFT, "$id": BASE + "delivery.schema.json",
        "title": "ReplayRequest; snapshots are output-only", **request,
        "$defs": {"Policy": policy, "InitialInput": initial, "State": state,
                  "Scope": ref("Scope"), "Phase": phase}})

    codes = """invalidCliArguments inputReadError invalidJson duplicateJsonKey schemaMismatch
        invalidIdentifier invalidCommit invalidPolicy invalidInitialInput alreadyMerged wrongDelivery
        unknownActor duplicateEventId revisionMismatch invalidPhase scopeMismatch unauthorizedActor
        wrongDeveloper selfReviewForbidden selfApprovalForbidden nonHumanApprover distinctReviewerApproverRequired
        duplicateFindingId findingNotFound duplicateResolution unresolvedBlockers targetEqualsBaseline
        duplicateEvidenceId wrongCiStream staleCiOrdinal emptyReason missingReview missingCi ciNotPassed
        evidenceReferenceMismatch approvalAlreadyExists approvalNotFound notOriginalApprover
        invalidInternalState internalInvariantFailure internalError""".split()
    summary = obj({"deliveryId": ident, "phase": phase, "attempt": nat, "revision": nat,
        "modelBaselineCommit": commit, "targetCommit": nullable(commit),
        "currentScope": nullable(ref("Scope")), "canMerge": {"type": "boolean"},
        "mergeRecord": nullable(ref("MergeRecord"))})
    decision = obj({"schemaVersion": {"const": "delivery-governance/0.3"}, "mode": {"const": "model"},
        "command": {"type": "string"}, "decision": {"enum": ["ACCEPT", "REJECT"]},
        "errorCode": nullable({"enum": codes}), "failedEventIndex": nullable(nat),
        "eventId": nullable(ident), "acceptedEventCount": nat,
        "invariant": obj({"status": {"enum": ["PASS", "FAIL", "NOT_CHECKED"]},
                          "checkedIds": {**arr({"enum": [f"INV-{i:03d}" for i in range(1, 9)]}), "uniqueItems": True}}),
        "summary": nullable(summary), "state": nullable(ref("State", "delivery"))})
    decision["allOf"] = [
        {"if": {"properties": {"decision": {"const": "ACCEPT"}}},
         "then": {"properties": {"errorCode": {"type": "null"}, "failedEventIndex": {"type": "null"},
            "eventId": {"type": "null"}, "summary": summary,
            "invariant": {"properties": {"status": {"const": "PASS"}, "checkedIds": {"minItems": 8}}}}},
         "else": {"properties": {"errorCode": {"enum": codes}, "summary": {"type": "null"},
            "state": {"type": "null"}, "invariant": {"properties": {"status": {"enum": ["FAIL", "NOT_CHECKED"]}}}}}},
        {"if": {"properties": {"command": {"const": "validate"}}},
         "then": {"properties": {"state": {"type": "null"}}}},
        {"if": {"properties": {"decision": {"const": "ACCEPT"}, "command": {"enum": ["demo", "replay"]}}},
         "then": {"properties": {"state": ref("State", "delivery")}}},
        {"if": {"properties": {"errorCode": {"const": "internalInvariantFailure"}}},
         "then": {"properties": {"invariant": {"properties": {"status": {"const": "FAIL"}}}}}},
    ]
    write("contracts/decision.schema.json", {"$schema": DRAFT, "$id": BASE + "decision.schema.json",
        "title": "CLI decision output contract", **decision})


A, B, CMT = "a" * 40, "b" * 40, "c" * 40
STREAM = {"issuerId": "C", "pipelineId": "required-build"}
POLICY = {"policyVersion": "example-v0.3", "objectFormat": "sha1", "actors": [
    {"id": "D", "kind": "agent", "roles": ["Developer"]},
    {"id": "L", "kind": "agent", "roles": ["Reviewer"]},
    {"id": "H", "kind": "human", "roles": ["Reviewer", "Approver"]},
    {"id": "C", "kind": "service", "roles": ["CI"]},
    {"id": "K", "kind": "service", "roles": ["Controller"]}],
    "requiredCiStream": STREAM, "requireDistinctReviewerAndApprover": False}
INITIAL = {"deliveryId": "delivery-001", "repositoryId": "example-repository",
           "developerId": "D", "modelBaselineCommit": A}


def scope(attempt=1, target=B):
    return {"deliveryId": INITIAL["deliveryId"], "repositoryId": INITIAL["repositoryId"],
            "baselineCommit": A, "targetCommit": target, "attempt": attempt, "policyVersion": POLICY["policyVersion"]}


def review_key(reviewer="L", review="r1"):
    return {"reviewerId": reviewer, "reviewId": review}


def ci_key(invocation="q0"):
    return {"stream": copy.deepcopy(STREAM), "invocationId": invocation}


def approval_key(approval="a1", approver="H"):
    return {"approverId": approver, "approvalId": approval}


def payload(tag, **fields):
    return {"type": tag, **fields}


def ev(index, actor, tag, **fields):
    return {"eventId": f"e{index + 1}", "deliveryId": INITIAL["deliveryId"],
            "actorId": actor, "expectedRevision": index, "payload": payload(tag, **fields)}


def ci(index, invocation, ordinal, *, attempt=1, tag="PassCI", actor="C"):
    return ev(index, actor, tag, scope=scope(attempt), stream=copy.deepcopy(STREAM),
              invocationId=invocation, runOrdinal=ordinal, evidenceRef=f"ci:{invocation}")


def approve(index, *, attempt=1, approval="a1", reviewer="L", review="r1", invocation="q0"):
    return ev(index, "H", "Approve", scope=scope(attempt), approvalId=approval,
              reviewRef=review_key(reviewer, review), ciRef=ci_key(invocation))


def request(events, policy=None):
    return {"schemaVersion": "delivery-governance/0.3", "mode": "model",
            "policy": copy.deepcopy(policy or POLICY), "initial": copy.deepcopy(INITIAL),
            "events": copy.deepcopy(events)}


DIRECT = [ev(0, "D", "Submit", newTarget=B), ci(1, "q0", 0),
    ev(2, "L", "StartReview", scope=scope()),
    ev(3, "L", "PassReview", scope=scope(), reviewId="r1", evidenceRef="review:r1"),
    approve(4), ev(5, "K", "Merge", scope=scope(), approvalRef=approval_key())]
REVALIDATION = DIRECT[:3] + [
    ev(3, "L", "RecordFinding", scope=scope(), finding={"findingId": "f1", "severity": "P0", "description": "修正授權檢查並提供驗證證據"}),
    ev(4, "H", "ResolveFinding", scope=scope(), findingId="f1", evidenceRef="resolution:attempt-1"),
    ev(5, "L", "RejectReview", scope=scope(), reviewId="rejection1", reason="架構仍需重新審查"),
    ev(6, "D", "Resubmit", expectedOldScope=scope(), newTarget=B),
    ev(7, "H", "StartReview", scope=scope(2)),
    ev(8, "H", "ResolveFinding", scope=scope(2), findingId="f1", evidenceRef="resolution:attempt-2"),
    ev(9, "H", "PassReview", scope=scope(2), reviewId="r2", evidenceRef="review:r2"),
    ci(10, "q1", 1, attempt=2), approve(11, attempt=2, reviewer="H", review="r2", invocation="q1"),
    ci(12, "q2", 2, attempt=2), approve(13, attempt=2, approval="a2", reviewer="H", review="r2", invocation="q2"),
    ev(14, "K", "Merge", scope=scope(2), approvalRef=approval_key("a2"))]


def fixtures():
    cases = []
    write("examples/direct.json", request(DIRECT))
    write("examples/revalidation.json", request(REVALIDATION))

    def add(name, data, *, ids, exit=0, error=None, schema_valid=True, checks=None, index=None):
        path = f"fixtures/requests/{name}.json"
        write(path, data)
        expected = {"exit": exit, "decision": "ACCEPT" if exit == 0 else "REJECT", "errorCode": error}
        if exit == 1:
            expected.update(failedEventIndex=index if index is not None else len(data["events"]) - 1)
            expected["acceptedEventCount"] = expected["failedEventIndex"]
        elif exit == 2:
            expected.update(failedEventIndex=None, acceptedEventCount=0)
        cases.append({"name": name, "covers": ids.split(), "input": path,
                      "schemaValid": schema_valid, "expected": expected, "checks": checks or {}})

    def negative(name, events, error, ids, **kw):
        add(name, request(events), ids=ids, exit=1, error=error, **kw)

    def branch(prefix, event):
        return copy.deepcopy(prefix) + [event]

    add("empty", request([]), ids="TC-P001", checks={"summary.phase": "DEVELOPING", "summary.attempt": 0, "summary.revision": 0})
    add("direct", request(DIRECT), ids="TC-P002 TC-P004 TC-P013 TC-P014 A H", checks={
        "summary.phase": "MERGED", "summary.revision": 6, "summary.attempt": 1, "summary.canMerge": False,
        "summary.modelBaselineCommit": B, "summary.currentScope": scope(),
        "state.activeReviewEvidence.sequence": 4, "state.activeCiEvidence.sequence": 2,
        "state.activeApprovalEvidence.sequence": 5, "state.mergeRecord.mergeSequence": 6})
    add("revalidation", request(REVALIDATION), ids="TC-P005 TC-P007 TC-P008 TC-P009 TC-P013 TC-P014 B C F G H", checks={
        "summary.phase": "MERGED", "summary.revision": 15, "summary.attempt": 2, "summary.currentScope": scope(2),
        "state.ciHighWater": 2, "state.activeReviewEvidence.key": review_key("H", "r2"),
        "state.activeCiEvidence.key": ci_key("q2"), "state.activeApprovalEvidence.key": approval_key("a2"),
        "state.findings.0.resolutions.0.scope": scope(), "state.findings.0.resolutions.1.scope": scope(2)})
    for count, phase in [(1, "SUBMITTED"), (2, "SUBMITTED"), (3, "REVIEWING"), (4, "REVIEW_PASSED"), (5, "REVIEW_PASSED")]:
        add(f"direct-prefix-{count}", request(DIRECT[:count]), ids="TC-P002", checks={"summary.phase": phase, "summary.revision": count})
    for count, phase in [(6, "CHANGES_REQUIRED"), (7, "SUBMITTED"), (8, "REVIEWING"), (10, "REVIEW_PASSED"), (13, "REVIEW_PASSED")]:
        checks = {"summary.phase": phase, "summary.revision": count}
        if count in [6, 7]: checks.update({"state.activeReviewEvidence": None, "state.activeCiEvidence": None, "state.activeApprovalEvidence": None, "state.ciHighWater": 0})
        if count == 13: checks["state.activeApprovalEvidence"] = None
        add(f"revalidation-prefix-{count}", request(REVALIDATION[:count]), ids="TC-P007 TC-P008 G", checks=checks)
    add("ci-during-review", request(DIRECT[:3] + [ci(3, "q1", 1)]), ids="TC-P003", checks={"summary.phase": "REVIEWING", "state.ciHighWater": 1})
    add("ci-after-review", request(DIRECT[:4] + [ci(4, "q1", 1)]), ids="TC-P003", checks={"summary.phase": "REVIEW_PASSED", "state.ciHighWater": 1})
    alternate_ci_policy = copy.deepcopy(POLICY)
    alternate_ci_policy["actors"].append({"id": "C2", "kind": "service", "roles": ["CI"]})
    alternate_ci_direct = copy.deepcopy(DIRECT)
    alternate_ci_direct[1]["actorId"] = "C2"
    add("same-stream-different-authorized-ci-actor", request(alternate_ci_direct, alternate_ci_policy),
        ids="TC-P003 TC-P014 F H DG-R01", checks={
            "summary.phase": "MERGED", "summary.currentScope": scope(),
            "state.activeCiEvidence.reportedBy": "C2", "state.activeCiEvidence.key": ci_key(),
            "state.auditTrail.1.event.actorId": "C2", "state.mergeRecord.ciEvidenceRef": ci_key()})
    add("same-stream-different-authorized-ci-actor-fail",
        request(DIRECT[:5] + [ci(5, "q1", 1, tag="FailCI", actor="C2")], alternate_ci_policy),
        ids="TC-P003 TC-N033 F G DG-R01", checks={
            "summary.phase": "REVIEW_PASSED", "state.activeApprovalEvidence": None,
            "state.activeCiEvidence.reportedBy": "C2", "state.activeCiEvidence.result": "fail",
            "state.activeCiEvidence.key.stream": STREAM, "state.auditTrail.5.event.actorId": "C2",
            "state.ciHighWater": 1})
    review_first = [DIRECT[0], ev(1, "L", "StartReview", scope=scope()),
        ev(2, "L", "PassReview", scope=scope(), reviewId="r1", evidenceRef="review:r1")]
    add("review-before-ci", request(review_first + [ci(3, "q0", 0), approve(4), DIRECT[5]]), ids="TC-P004")
    recovered = DIRECT[:4] + [ci(4, "q1", 1, tag="FailCI"), ci(5, "q2", 2), approve(6, invocation="q2"),
        ev(7, "K", "Merge", scope=scope(), approvalRef=approval_key())]
    add("ci-failure-recovery", request(recovered), ids="TC-P006 G", checks={"state.activeCiEvidence.key": ci_key("q2"), "state.auditTrail.4.event.payload.type": "FailCI"})
    add("different-target-resubmit", request(DIRECT[:4] + [ev(4, "D", "Resubmit", expectedOldScope=scope(), newTarget=CMT)]), ids="TC-P008", checks={"summary.attempt": 2, "summary.targetCommit": CMT})
    for severity in ["P2", "P3"]:
        soft = DIRECT[:3] + [ev(3, "L", "RecordFinding", scope=scope(), finding={"findingId": "soft", "severity": severity, "description": "Optional improvement"})]
        add(f"{severity.lower()}-nonblocking", request(soft + [ev(4, "L", "PassReview", scope=scope(), reviewId="r1", evidenceRef="review:r1")]), ids="TC-P010", checks={"summary.phase": "REVIEW_PASSED"})
        add(f"{severity.lower()}-resolved", request(soft + [ev(4, "H", "ResolveFinding", scope=scope(), findingId="soft", evidenceRef="fixed")]), ids="TC-P010", checks={"state.findings.0.resolutions.0.resolvedBy": "H"})
    revoked = DIRECT[:5] + [ev(5, "H", "RevokeApproval", scope=scope(), approvalRef=approval_key(), reason="Review the latest decision")]
    add("revoke-reapprove", request(revoked + [approve(6, approval="a2"), ev(7, "K", "Merge", scope=scope(), approvalRef=approval_key("a2"))]), ids="TC-P011 D")
    distinct = request(DIRECT); distinct["policy"]["requireDistinctReviewerAndApprover"] = True
    add("distinct-allowed", distinct, ids="TC-P012 F")
    sha256 = request(DIRECT)
    def convert(value):
        if isinstance(value, dict): return {k: convert(v) for k, v in value.items()}
        if isinstance(value, list): return [convert(v) for v in value]
        return "a" * 64 if value == A else "b" * 64 if value == B else value
    sha256 = convert(sha256); sha256["policy"]["objectFormat"] = "sha256"
    add("sha256-direct", sha256, ids="TC-P002", checks={"summary.modelBaselineCommit": "b" * 64})
    big = request(DIRECT); big["events"][1]["payload"]["runOrdinal"] = 10**40 + 123
    add("large-natural", big, ids="TC-P013", checks={"state.ciHighWater": 10**40 + 123})

    def alter_init(name, change, error, ids, schema_valid=True):
        data = request([]); change(data)
        add(name, data, ids=ids, exit=2, error=error, schema_valid=schema_valid)
    alter_init("missing-developer", lambda d: d["initial"].update(developerId="absent"), "invalidInitialInput", "TC-N001")
    alter_init("developer-without-role", lambda d: d["policy"]["actors"][0].update(roles=[]), "invalidInitialInput", "TC-N001")
    alter_init("agent-approver-policy", lambda d: d["policy"]["actors"][1].update(roles=["Reviewer", "Approver"]), "invalidPolicy", "TC-N001")
    alter_init("duplicate-actor", lambda d: d["policy"]["actors"].append(copy.deepcopy(d["policy"]["actors"][0])), "invalidPolicy", "TC-N003")
    alter_init("duplicate-role", lambda d: d["policy"]["actors"][0].update(roles=["Developer", "Developer"]), "invalidPolicy", "TC-N003", False)
    alter_init("empty-delivery-id", lambda d: d["initial"].update(deliveryId=""), "invalidIdentifier", "TC-N002", False)
    alter_init("short-commit", lambda d: d["initial"].update(modelBaselineCommit="abcdef"), "invalidCommit", "TC-N002", False)
    alter_init("commit-trailing-newline", lambda d: d["initial"].update(modelBaselineCommit=A + "\n"), "invalidCommit", "TC-N002", False)
    alter_init("commit-uppercase", lambda d: d["initial"].update(modelBaselineCommit="A" * 40), "invalidCommit", "TC-N002", False)
    alter_init("unicode-blank-id", lambda d: d["initial"].update(deliveryId="\u2003\u3000"), "invalidIdentifier", "TC-N002", False)
    alter_init("control-id", lambda d: d["initial"].update(deliveryId="x\u0080y"), "invalidIdentifier", "TC-N002", False)
    alter_init("format-commit-mismatch", lambda d: d["policy"].update(objectFormat="sha256"), "invalidCommit", "TC-N002")
    wrong_delivery = ev(1, "L", "StartReview", scope=scope()); wrong_delivery["deliveryId"] = "other"
    negative("wrong-delivery", [DIRECT[0], wrong_delivery], "wrongDelivery", "TC-N004")
    negative("ci-before-submit", [ci(0, "q0", 0)], "invalidPhase", "TC-N005")
    negative("resolve-before-restart", REVALIDATION[:7] + [ev(7, "H", "ResolveFinding", scope=scope(2), findingId="f1", evidenceRef="fixed")], "invalidPhase", "TC-N005")
    repeated = ev(1, "L", "StartReview", scope=scope()); repeated["eventId"] = "e1"
    negative("duplicate-event", [DIRECT[0], repeated], "duplicateEventId", "TC-N006")
    for revision in [0, 2]:
        wrong_rev = ev(1, "L", "StartReview", scope=scope()); wrong_rev["expectedRevision"] = revision
        negative(f"revision-{revision}", [DIRECT[0], wrong_rev], "revisionMismatch", "TC-N007")
    negative("unknown-actor", [DIRECT[0], ev(1, "unknown", "StartReview", scope=scope())], "unknownActor", "TC-N008")
    unauthorized = ci(1, "q0", 0); unauthorized["actorId"] = "H"
    negative("ci-human-actor", [DIRECT[0], unauthorized], "unauthorizedActor", "TC-N009")
    negative("ci-unknown-actor", [DIRECT[0], ci(1, "q0", 0, actor="unknown-ci")],
        "unknownActor", "TC-N008 DG-R01")
    no_ci_role = copy.deepcopy(alternate_ci_policy)
    no_ci_role["actors"][-1]["roles"] = ["Controller"]
    add("ci-service-without-role", request([DIRECT[0], ci(1, "q0", 0, actor="C2")], no_ci_role),
        ids="TC-N009 DG-R01", exit=1, error="unauthorizedActor")
    negative("ci-agent-actor", [DIRECT[0], ci(1, "q0", 0, actor="L")],
        "unauthorizedActor", "TC-N009 DG-R01")
    nonservice_ci = copy.deepcopy(alternate_ci_policy)
    nonservice_ci["actors"][-1]["kind"] = "human"
    add("ci-nonservice-role-policy", request([DIRECT[0], ci(1, "q0", 0, actor="C2")], nonservice_ci),
        ids="TC-N001 TC-N009 DG-R01", exit=2, error="invalidPolicy")
    another = request([ev(0, "D2", "Submit", newTarget=B)]); another["policy"]["actors"].append({"id": "D2", "kind": "agent", "roles": ["Developer"]})
    add("wrong-developer", another, ids="TC-N010", exit=1, error="wrongDeveloper")
    for tag, prefix, fields in [
        ("StartReview", DIRECT[:1], {}), ("RecordFinding", DIRECT[:3], {"finding": {"findingId": "f2", "severity": "P1", "description": "self"}}),
        ("ResolveFinding", REVALIDATION[:4], {"findingId": "f1", "evidenceRef": "self"}),
        ("PassReview", DIRECT[:3], {"reviewId": "self", "evidenceRef": "self"}),
        ("RejectReview", DIRECT[:3], {"reviewId": "self", "reason": "self"})]:
        data = request(prefix + [ev(len(prefix), "D", tag, scope=scope(), **fields)])
        data["policy"]["actors"][0]["roles"].append("Reviewer")
        add(f"self-{tag.lower()}", data, ids="TC-N011 F", exit=1, error="selfReviewForbidden")
    data = request(DIRECT[:5]); data["policy"]["actors"][0].update(kind="human", roles=["Developer", "Approver"]); data["events"][-1]["actorId"] = "D"
    add("self-approval", data, ids="TC-N012 F", exit=1, error="selfApprovalForbidden")
    data = request(DIRECT[:5]); data["events"][-1]["actorId"] = "L"
    add("llm-approval", data, ids="TC-N013 F", exit=1, error="nonHumanApprover")
    data = request(REVALIDATION[:12]); data["policy"]["requireDistinctReviewerAndApprover"] = True
    add("distinct-required", data, ids="TC-N014 F", exit=1, error="distinctReviewerApproverRequired")
    for field, value in [("deliveryId", "other"), ("repositoryId", "other"), ("baselineCommit", CMT), ("targetCommit", CMT), ("attempt", 2), ("policyVersion", "other")]:
        badscope = scope(); badscope[field] = value
        negative(f"scope-{field}", [DIRECT[0], ev(1, "L", "StartReview", scope=badscope)], "scopeMismatch", "TC-N015")
    negative("submit-equals-baseline", [ev(0, "D", "Submit", newTarget=A)], "targetEqualsBaseline", "TC-N016")
    negative("resubmit-equals-baseline", DIRECT[:4] + [ev(4, "D", "Resubmit", expectedOldScope=scope(), newTarget=A)], "targetEqualsBaseline", "TC-N016")
    duplicate_finding = copy.deepcopy(REVALIDATION[3]); duplicate_finding.update(eventId="e5", expectedRevision=4); duplicate_finding["payload"]["finding"]["severity"] = "P3"
    negative("duplicate-finding", REVALIDATION[:4] + [duplicate_finding], "duplicateFindingId", "TC-N018")
    negative("finding-not-found", DIRECT[:3] + [ev(3, "H", "ResolveFinding", scope=scope(), findingId="absent", evidenceRef="fixed")], "findingNotFound", "TC-N019")
    negative("duplicate-resolution", REVALIDATION[:5] + [ev(5, "H", "ResolveFinding", scope=scope(), findingId="f1", evidenceRef="again")], "duplicateResolution", "TC-N020")
    negative("unresolved-p0", REVALIDATION[:4] + [ev(4, "L", "PassReview", scope=scope(), reviewId="r1", evidenceRef="review")], "unresolvedBlockers", "TC-N021 B")
    data = request(REVALIDATION[:4] + [ev(4, "L", "PassReview", scope=scope(), reviewId="r1", evidenceRef="review")]); data["events"][3]["payload"]["finding"]["severity"] = "P1"
    add("unresolved-p1", data, ids="TC-N021 B", exit=1, error="unresolvedBlockers")
    negative("old-resolution", REVALIDATION[:8] + [ev(8, "H", "PassReview", scope=scope(2), reviewId="r2", evidenceRef="review")], "unresolvedBlockers", "TC-N022 C")
    negative("reject-key-reused", REVALIDATION[:9] + [ev(9, "L", "PassReview", scope=scope(2), reviewId="rejection1", evidenceRef="review")], "duplicateEvidenceId", "TC-N023 E")
    negative("ci-key-reused", REVALIDATION[:7] + [ci(7, "q0", 99, attempt=2)], "duplicateEvidenceId", "TC-N024 E")
    add("same-stream-ci-key-reused-by-another-actor",
        request(DIRECT[:5] + [ci(5, "q0", 99, actor="C2")], alternate_ci_policy),
        ids="TC-N024 E DG-R01", exit=1, error="duplicateEvidenceId")
    add("same-stream-stale-ci-ordinal-from-another-actor",
        request(DIRECT[:5] + [ci(5, "another-invocation", 0, actor="C2")], alternate_ci_policy),
        ids="TC-N026 E DG-R01", exit=1, error="staleCiOrdinal")
    different_reporter_stream = ci(5, "q1", 1, actor="C2")
    different_reporter_stream["payload"]["stream"]["issuerId"] = "C2"
    add("different-ci-actor-still-requires-fixed-stream",
        request(DIRECT[:5] + [different_reporter_stream], alternate_ci_policy),
        ids="TC-N025 DG-R01", exit=1, error="wrongCiStream")
    wrong_stream = ci(5, "q1", 1); wrong_stream["payload"]["stream"]["pipelineId"] = "other"
    negative("wrong-ci-stream", DIRECT[:5] + [wrong_stream], "wrongCiStream", "TC-N025")
    negative("late-old-pass", DIRECT[:4] + [ci(4, "new-fail", 20, tag="FailCI"), ci(5, "late-pass", 10)], "staleCiOrdinal", "TC-N026 E")
    negative("equal-ci-ordinal", DIRECT[:5] + [ci(5, "q1", 0)], "staleCiOrdinal", "TC-N026")
    negative("old-scope-high-ordinal", REVALIDATION[:7] + [ci(7, "late", 99)], "scopeMismatch", "TC-N027 E")
    negative("approve-before-review", DIRECT[:3] + [approve(3)], "invalidPhase", "TC-N028")
    negative("approve-without-ci", review_first + [approve(3)], "missingCi", "TC-N028")
    failing = DIRECT[:4] + [ci(4, "q1", 1, tag="FailCI")]
    negative("approve-failed-ci", failing + [approve(5, invocation="q1")], "ciNotPassed", "TC-N029")
    negative("merge-failed-ci", failing + [ev(5, "K", "Merge", scope=scope(), approvalRef=approval_key())], "ciNotPassed", "TC-N029")
    for key in ["reviewRef", "ciRef"]:
        bad = approve(4); bad["payload"][key] = review_key(review="old") if key == "reviewRef" else ci_key("old")
        negative(f"approval-{key}", DIRECT[:4] + [bad], "evidenceReferenceMismatch", "TC-N030")
    negative("approval-exists", DIRECT[:5] + [approve(5, approval="a2")], "approvalAlreadyExists", "TC-N031")
    negative("approval-key-reused", revoked + [approve(6)], "duplicateEvidenceId", "TC-N031 D")
    data = request(DIRECT[:5] + [ev(5, "H2", "RevokeApproval", scope=scope(), approvalRef=approval_key(), reason="other")]); data["policy"]["actors"].append({"id": "H2", "kind": "human", "roles": ["Approver"]})
    add("revoke-other-human", data, ids="TC-N032", exit=1, error="notOriginalApprover")
    negative("revoke-missing", DIRECT[:4] + [ev(4, "H", "RevokeApproval", scope=scope(), approvalRef=approval_key(), reason="none")], "approvalNotFound", "TC-N032")
    negative("revoke-stale-ref", DIRECT[:5] + [ev(5, "H", "RevokeApproval", scope=scope(), approvalRef=approval_key("old"), reason="old")], "evidenceReferenceMismatch", "TC-N032")
    negative("merge-after-ci-update", REVALIDATION[:13] + [ev(13, "K", "Merge", scope=scope(2), approvalRef=approval_key())], "approvalNotFound", "TC-N033 G")
    add("ci-failure-clears-approval", request(DIRECT[:5] + [ci(5, "q1", 1, tag="FailCI")]), ids="TC-P003 TC-N033 G", checks={"state.activeApprovalEvidence": None, "state.activeReviewEvidence.key": review_key(), "state.activeCiEvidence.result": "fail"})
    negative("merge-after-resubmit", DIRECT[:5] + [ev(5, "D", "Resubmit", expectedOldScope=scope(), newTarget=B), ev(6, "K", "Merge", scope=scope(2), approvalRef=approval_key())], "invalidPhase", "TC-N033")
    # Every tagged constructor is rejected once MERGED, regardless of its other fields.
    samples = {e["payload"]["type"]: e for e in DIRECT + REVALIDATION + revoked + [ci(0, "fail", 3, tag="FailCI")]}
    for tag, sample in samples.items():
        event = copy.deepcopy(sample); event.update(eventId="after-merge", expectedRevision=6)
        negative("merged-" + tag.lower(), DIRECT + [event], "alreadyMerged", "TC-N034 H")

    def bad_json(name, data, mutate, error="schemaMismatch", ids="TC-N035"):
        data = copy.deepcopy(data); mutate(data)
        add(name, data, ids=ids, exit=2, error=error, schema_valid=False)
    base = request(DIRECT)
    for key in ["schemaVersion", "mode"]:
        bad_json("unknown-" + key, base, lambda d, k=key: d.update({k: "unknown"}))
    bad_json("input-snapshot", base, lambda d: d.update(state={}))
    bad_json("missing-policy-flag", base, lambda d: d["policy"].pop("requireDistinctReviewerAndApprover"))
    bad_json("missing-revision", base, lambda d: d["events"][0].pop("expectedRevision"))
    bad_json("unknown-event-type", base, lambda d: d["events"][0]["payload"].update(type="Teleport"))
    bad_json("unknown-role", base, lambda d: d["policy"]["actors"][0].update(roles=["Root"]))
    bad_json("unknown-kind", base, lambda d: d["policy"]["actors"][0].update(kind="root"))
    for value, name in [(-1, "negative"), (0.25, "fraction"), (True, "boolean"), (None, "null"), ("0", "string")]:
        bad_json("nat-" + name, base, lambda d, v=value: d["events"][0].update(expectedRevision=v))
    bad_json("unknown-envelope-field", base, lambda d: d["events"][0].update(kind="human"))
    bad_json("injected-createdBy", request(REVALIDATION), lambda d: d["events"][3]["payload"]["finding"].update(createdBy="H"), ids="TC-N017 TC-N035")
    bad_json("injected-resolutions", request(REVALIDATION), lambda d: d["events"][3]["payload"]["finding"].update(resolutions=[]), ids="TC-N017 TC-N035")
    bad_json("injected-sequence", request(REVALIDATION), lambda d: d["events"][4]["payload"].update(resolutionSequence=5), ids="TC-N017 TC-N035")
    bad_json("injected-ci-reportedBy", request(alternate_ci_direct, alternate_ci_policy),
        lambda d: d["events"][1]["payload"].update(reportedBy="C"), ids="TC-N017 TC-N035 DG-R01")
    bad_json("unknown-severity", request(REVALIDATION), lambda d: d["events"][3]["payload"]["finding"].update(severity="P9"))
    bad_json("unicode-blank-description", request(REVALIDATION), lambda d: d["events"][3]["payload"]["finding"].update(description="\u2003\u3000"))
    bad_json("empty-revoke-reason", request(revoked), lambda d: d["events"][-1]["payload"].update(reason="  "), error="emptyReason", ids="TC-N032 TC-N035")
    for name, raw in [("duplicate-top", '{"x":1,"x":2}'), ("duplicate-nested", '{"outer":{"x":1,"x":2}}'), ("duplicate-escaped", '{"x":1,"\\u0078":2}'), ("invalid-syntax", '{')]:
        path = f"fixtures/raw/{name}.json"
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(raw + "\n", encoding="utf-8", newline="\n")
        cases.append({"name": name, "covers": ["TC-N035"], "input": path, "schemaValid": False,
            "expected": {"exit": 2, "decision": "REJECT", "errorCode": "invalidJson", "acceptedEventCount": 0, "failedEventIndex": None}, "checks": {}})
    write("fixtures/manifest.json", {"schemaVersion": "delivery-governance-fixtures/0.3", "cases": cases,
        "coreOnlyObligations": ["Full input-state equality on rejection", "Raw DEVELOPING/attempt=7 returns invalidInternalState", "Missing Review in a raw REVIEW_PASSED state", "Resolve proof provenance"]})


def lean_fixtures():
    """Serialize explicit fixture data to typed Lean values for kernel witnesses."""
    def s(value): return json.dumps(value, ensure_ascii=False)
    def tup(values): return "⟨" + ", ".join(values) + "⟩"
    def sc(value): return tup([s(value[k]) for k in ["deliveryId", "repositoryId", "baselineCommit", "targetCommit"]] + [str(value["attempt"]), s(value["policyVersion"])])
    def stream(value): return tup([s(value["issuerId"]), s(value["pipelineId"])])
    def rk(value): return tup([s(value["reviewerId"]), s(value["reviewId"])])
    def ck(value): return tup([stream(value["stream"]), s(value["invocationId"])])
    def ak(value): return tup([s(value["approverId"]), s(value["approvalId"])])
    def event_code(event):
        p = event["payload"]; tag = p["type"]
        ctor = tag[0].lower() + tag[1:]
        if tag == "Submit": values = [s(p["newTarget"])]
        elif tag == "Resubmit": values = [sc(p["expectedOldScope"]), s(p["newTarget"])]
        elif tag == "StartReview": values = [sc(p["scope"])]
        elif tag == "RecordFinding":
            f = p["finding"]; values = [sc(p["scope"]), tup([s(f["findingId"]), "." + f["severity"].lower(), s(f["description"])])]
        elif tag == "ResolveFinding": values = [sc(p["scope"]), s(p["findingId"]), s(p["evidenceRef"])]
        elif tag in ["PassReview", "RejectReview"]: values = [sc(p["scope"]), s(p["reviewId"]), s(p.get("evidenceRef", p.get("reason")))]
        elif tag in ["PassCI", "FailCI"]: values = [sc(p["scope"]), stream(p["stream"]), s(p["invocationId"]), str(p["runOrdinal"]), s(p["evidenceRef"])]
        elif tag == "Approve": values = [sc(p["scope"]), s(p["approvalId"]), rk(p["reviewRef"]), ck(p["ciRef"])]
        elif tag == "RevokeApproval": values = [sc(p["scope"]), ak(p["approvalRef"]), s(p["reason"])]
        elif tag == "Merge": values = [sc(p["scope"]), ak(p["approvalRef"])]
        else: raise ValueError(tag)
        payload_code = "." + ctor + " " + " ".join(values)
        return tup([s(event["eventId"]), s(event["deliveryId"]), s(event["actorId"]), str(event["expectedRevision"]), payload_code])
    actors = "[" + ", ".join(tup([s(a["id"]), "." + a["kind"], "[" + ", ".join("." + r.lower() for r in a["roles"]) + "]"]) for a in POLICY["actors"]) + "]"
    policy = tup([s(POLICY["policyVersion"]), ".sha1", actors, stream(STREAM), "false"])
    initial = tup([s(INITIAL[k]) for k in ["deliveryId", "repositoryId", "developerId", "modelBaselineCommit"]])
    body = "import DeliveryGovernance.Core.Model\n\nnamespace DeliveryGovernance.Fixtures\n\n"
    body += "-- Typed versions of the two normative traces; generated from explicit fixture data.\n"
    body += f"def policy : Policy :=\n  {policy}\n\ndef initial : InitialInput :=\n  {initial}\n\n"
    for name, events in [("directEvents", DIRECT), ("revalidationEvents", REVALIDATION)]:
        body += f"def {name} : List Event :=\n  [" + ",\n   ".join(event_code(e) for e in events) + "]\n\n"
    body += "end DeliveryGovernance.Fixtures\n"
    target = ROOT / "DeliveryGovernance/Tests/Fixtures.lean"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    schemas()
    fixtures()
    lean_fixtures()
    print("Generated four schemas, two examples, and declarative fixture inputs.")
