"""Human acceptance using fixed synthetic fixtures only.
No operational workspace, user data, SQL execution or external connection.
"""
import ctypes
from contextlib import ExitStack
from html import escape
import importlib.util
import json
import os
from pathlib import Path
import sys
import uuid

from bs_skye_workbench.generation_plan import construction_outcome, freeze_plan
from bs_skye_workbench.generation_bundle import review, required_decisions, build_members, encode_zip, verify_zip
from bs_skye_workbench.publication import open_publication, digest
from bs_skye_workbench.sql_static import _decode
from bs_skye_workbench.timekeeping import utc_now
from bs_skye_workbench.windows import WindowsApi, WindowsControlError, local_path

spec=importlib.util.spec_from_file_location("op6_corporate_lab",Path(__file__).with_name("gate-op6.py"))
lab=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=lab
spec.loader.exec_module(lab)


def prepare(svc, load, expected, scenario):
    summary, plan = freeze_plan(svc,load)
    lab.require(plan is not None and summary["plan_status"]=="FROZEN_CANDIDATE_ONLY","LAB_PLAN")
    doc=json.loads(plan.document)
    lab.require([s["name"] for s in doc["scripts"]]==list(expected),"LAB_ORDER")
    lab.require([c.revised for c in plan.candidates]==list(expected.values()),"LAB_EXPECTED_BYTES")
    outcome=construction_outcome(plan)
    lab.require(outcome["changed_scripts"]==(3 if scenario=="mixed" else 0),"LAB_CHANGES")
    lab.require(outcome["scripts"]==(8 if scenario=="mixed" else 5),"LAB_COUNT")
    if scenario=="unchanged":
        lab.require(outcome["legitimate_no_default_blocks"]==2 and
                    outcome["protected_value_blocks"]==1 and
                    outcome["unresolved_blocks"]==0,"LAB_NO_DEFAULT_CLASSIFICATION")
    lab.require(svc.summary(load)["generation"]=="BLOCKED","LAB_OPERATIONAL_GATE")
    return plan


def html_report(plan, reviewed, scenario):
    doc=json.loads(plan.document)
    outcome=construction_outcome(plan)
    rows=[]
    for script,candidate in zip(doc["scripts"],plan.candidates,strict=True):
        name=escape(script["name"])
        before=escape(_decode(candidate.original)[0])
        after=escape(_decode(candidate.revised)[0])
        blocks="".join("<tr><td>"+escape(str(b["ordinal"]))+"</td><td>"+escape(str(b["line"]))+
                       "</td><td>"+escape(b["state"])+"</td><td>"+escape(b["reason"])+
                       "</td><td>"+escape(", ".join(b["alerts"]))+"</td></tr>" for b in script["blocks"])
        rows.append("<section><h2>"+name+" — "+("AJUSTADO" if script["changes"] else "PRESERVADO")+
                    "</h2><table><tr><th>Bloco</th><th>Linha</th><th>Estado</th><th>Motivo</th><th>Alertas</th></tr>"+
                    blocks+"</table><div class='pair'><div><h3>Original</h3><pre>"+before+
                    "</pre></div><div><h3>Resultado simulado</h3><pre>"+after+"</pre></div></div></section>")
    return ("<!doctype html><html lang='pt-BR'><meta charset='utf-8'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>BS Skye — teste sintético</title><style>"
            "body{font:15px system-ui;margin:2rem;color:#182536}section{border-top:1px solid #b8c5d0;margin-top:2rem}"
            ".pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:1rem}"
            "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f4f7;padding:1rem}"
            "table{border-collapse:collapse}td,th{border:1px solid #c5ced6;padding:.4rem;text-align:left}"
            ".warning{background:#fff2cf;padding:1rem}</style>"
            "<h1>Teste humano — "+escape(scenario)+"</h1><p class='warning'>"
            "FIXTURES SINTÉTICAS. NÃO EXECUTAR SQL. Nenhum dado real é lido. Geração operacional BLOCKED.</p>"
            "<p>Scripts: "+str(outcome["scripts"])+" · Ajustados: "+str(outcome["changed_scripts"])+
            " · Preservados: "+str(outcome["preserved_scripts"])+"</p>"
            "<p>Confira todas as linhas, motivos e alertas; aprove o conjunto apenas se correto. "
            "A aprovação vincula somente esta simulação sintética; não prova E07/E08.</p>"
            "<p>SHA-256 da revisão:</p><pre>"+reviewed.fingerprint+"</pre>"+"".join(rows)+"</html>").encode("utf-8")


def write_new(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def run_case(root, scenario, actor, repository):
    with lab.laboratory(scenario=scenario) as (svc,load,expected):
        frozen=prepare(svc,load,expected,scenario)
        reviewed=review(frozen,required_decisions(frozen))
        preview=root/(scenario+"-PREVIA-SINTETICA.html")
        write_new(preview,html_report(frozen,reviewed,scenario))
        print("Abra a prévia local e confira todos os scripts:",preview,flush=True)
        try:
            os.startfile(str(preview))
        except OSError:
            print("Abertura automática indisponível; abra o HTML pelo Explorador.")
        explicit=input("SHA-256 da revisão sintética (Enter para rejeitar): ").strip()
        if explicit!=reviewed.fingerprint:
            print(json.dumps({"scenario":scenario,"status":"REJECTED","generation":"BLOCKED"}),flush=True)
            return False
        approved_utc=utc_now()
        operation=root/(scenario+"-publication")
        with open_publication(operation,repository_root=repository) as store:
            store.approve(plan_hash=reviewed.fingerprint,explicit_hash=explicit,actor=actor)
        fresh=prepare(svc,load,expected,scenario)
        members=build_members(frozen,fresh,reviewed,approved_review_sha256=explicit,
            actor=actor,approved_utc=approved_utc,
            audit={"scope":lab.KIND,"stage":"PRE_PUBLICATION","events":[
                {"code":"HUMAN_SYNTHETIC_PLAN_APPROVED","utc":approved_utc},
                {"code":"FRESH_PLAN_MATCH"}]})
        raw=encode_zip(members)
        verify_zip(raw,members,frozen)
        with open_publication(operation,repository_root=repository) as store:
            store.publish(raw,plan_hash=review(fresh,required_decisions(fresh)).fingerprint,
                          approved_hash=explicit,actor=actor)
        with open_publication(operation,repository_root=repository) as store:
            committed=store.read_committed()
            lab.require(committed==raw,"LAB_COMMITTED_BYTES")
            verify_zip(committed,members,frozen)
        manifest=json.loads(members["manifest.json"])
        result={"scenario":scenario,"status":"PASS","scope":lab.KIND,
                "scripts":manifest["scripts_count"],"changed":manifest["changed_scripts"],
                "unchanged":manifest["unchanged_scripts"],"publication":"COMMITTED",
                "originals":"PASS","generation":"BLOCKED","package_sha256":digest(committed)}
        write_new(root/(scenario+"-EVIDENCE.json"),json.dumps(result,sort_keys=True).encode("ascii"))
        print("Pacote sintético verificado:",operation/"package.zip",flush=True)
        print(json.dumps(result,sort_keys=True),flush=True)
        return True


def main():
    if len(sys.argv)!=1:
        raise ValueError("LAB_NO_ARGUMENTS")
    api=WindowsApi()
    actor=api.actor()
    if ctypes.windll.shell32.IsUserAnAdmin():
        raise WindowsControlError("Execute sem privilégios administrativos.")
    parent=Path(local_path(os.environ.get("LOCALAPPDATA","")))
    api.check_volume(parent.drive)
    repository=Path(__file__).resolve().parents[1]
    root=parent/("BS-Skye-Synthetic-Lab-"+uuid.uuid4().hex)
    lab.require(not root.is_relative_to(repository) and not repository.is_relative_to(root),"LAB_OUTPUT_LOCATION")
    with ExitStack() as stack:
        for ancestor in reversed(root.parents):
            stack.enter_context(api.handle(ancestor,directory=True))
        lab.require(parent.resolve(strict=True)==parent,"LAB_OUTPUT_LOCATION")
        root.mkdir(mode=0o700,exist_ok=False)
        handle=stack.enter_context(api.handle(root,directory=True,security=True))
        api.require_private(handle,actor,protected=True)
        results=[run_case(root,s,actor.value,repository) for s in ("mixed","unchanged")]
    print(json.dumps({"status":"PASS" if all(results) else "NOT_ACCEPTED",
                      "scope":"SYNTHETIC_HUMAN_TEST_ONLY","generation":"BLOCKED"}))
    return 0 if all(results) else 2


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (OSError,RuntimeError,ValueError,EOFError,KeyboardInterrupt) as exc:
        print(json.dumps({"status":"FAIL","code":type(exc).__name__,
                          "scope":"SYNTHETIC_HUMAN_TEST_ONLY","generation":"BLOCKED"}))
        raise SystemExit(2) from None
