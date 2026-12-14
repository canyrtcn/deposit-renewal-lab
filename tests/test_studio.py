"""Offline model studio, engine parity, data isolation and human controls."""
from datetime import date
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy

import httpx
from pydantic import ValidationError

from deposit_renewal.calibration import Formula, Window, evaluate_models, fit, history, score
from deposit_renewal.engine import evaluate
from deposit_renewal.examples import example
from deposit_renewal.providers import Failure
from deposit_renewal.studio import initial
from tests.support import SAMPLE, mapping, serving
from tests.test_copilot import query, read
from tests.test_market import RAW, CODE, NOW

CSV=(SAMPLE/"renewals.synthetic.csv").read_bytes()
CUTOFF=date(2026,1,1)
HEADER=b"date,matured,renewed,offered_rate\n"


def observations():
    return history(CSV,CUTOFF,"synthetic")


class Estimation(unittest.TestCase):
    def test_exact_decimal_language(self):
        def predict(text):
            return Formula(text).predict(D(".38"),D(".8"),D(".04"),D("2"))
        self.assertEqual(predict("alpha + beta * rate"), D(".80"))
        self.assertEqual(predict("sigmoid(0)"),D(".5"))
        self.assertEqual(predict("-(alpha - share) / 2"),D(".38"))
        self.assertEqual(predict("1"),D(1))
        self.assertEqual(predict("0"),D(0))

    def test_reject_code_nonfinite_and_unbounded_arithmetic(self):
        for expr in ["__import__('os')","rate.real","rate[1]","alpha if 1 else beta","rate**2",
                     "1//2","(lambda:0)()","unknown","1e999","sigmoid(1,2)","True","10000",
                     "0/0","2/0","-0.01","1.0001","sigmoid(1001)","+"*20+"1","1+"*40+"0"]:
            with self.subTest(expr=expr),self.assertRaises(Failure):
                Formula(expr).predict(D(0),D(0),D(0),D(0))

    def test_history_locale_and_grouping(self):
        raw=("Tarih;VadesiDolan;Yenilenen;TeklifFaizi\r\n"
             "2025-01-01;1.000,00;800;%38,5\r\n2025-01-01;3.000;1.800;0,40").encode("utf-8-sig")
        h=history(raw,CUTOFF,"realized")
        self.assertEqual((h.metadata["rows"],h.metadata["dates"]),(2,1))
        self.assertEqual(h.groups[0][0].rate,D(".385"))
        self.assertEqual(fit(h.groups[0],"weighted"),(D(".65"),0))

    def test_invalid_csv_does_not_become_training_data(self):
        for raw in [CSV,(SAMPLE/"portfolio.tr.csv").read_bytes(),b"\xff",b"",HEADER,HEADER+b"2026-01-01,100,80,0.4",
                    HEADER+b"2025-01-01,100,101,0.4",HEADER+b"2025-01-01,100,80,38",
                    HEADER+b"2025-01-01,0,0,0",HEADER+b"2025-01-01,100,-1,0.4",
                    HEADER+b"2025-01-01,100,80,0.4,PII",HEADER+2*b"2025-01-01,100,80,0.4\n",b"x"*2097153]:
            with self.subTest(raw=raw[:40]),self.assertRaises(Failure):
                history(raw,CUTOFF,"unknown" if raw==CSV else "realized")

    def test_window_validation(self):
        for kwargs in [dict(holdout=1),dict(lookback=251),dict(horizon=0),dict(horizon=True),dict(sql="select")]:
            with self.assertRaises(ValidationError):
                Window(**kwargs)
        with self.assertRaisesRegex(Failure,"few"):
            score(observations().groups,Window(holdout=24,horizon=12),"weighted")

    def test_changing_last_outcome_cannot_change_earlier_forecasts(self):
        h=observations()
        last=CSV.strip().splitlines()[-1].split(b",")
        last[2]=b"0"
        raw=b"\n".join(CSV.strip().splitlines()[:-1]+[b",".join(last)])
        changed=history(raw,CUTOFF,"synthetic")
        for family in ("weighted","logistic"):
            w=Window(horizon=3,lookback=10)
            a,b=[score(dataset.groups,w,family) for dataset in (h,changed)]
            self.assertEqual([p["predicted"] for p in a["points"]],[p["predicted"] for p in b["points"]])
            self.assertNotEqual(a["mae"],b["mae"])
            self.assertNotEqual(a["alpha"],b["alpha"])
            self.assertEqual(a["points"][0]["trained_through"],"2025-06-23")
            self.assertEqual(a["points"][0]["date"],"2025-06-26")

    def test_holdout_excludes_whole_date_and_uses_matured_weight(self):
        data=HEADER+b"".join(f"2025-01-0{i},100,60,0.3\n2025-01-0{i},300,80,0.4\n".encode() for i in range(1,6))
        h=history(data,CUTOFF,"realized")
        s=score(h.groups,Window(holdout=2),"weighted")
        self.assertEqual(s["alpha"],"0.35")
        self.assertEqual(s["mae"],"12.5")
        self.assertEqual(s["bias"],"0")
        self.assertEqual(s["points"][0]["trained_through"],"2025-01-03")

    def test_embargo_excludes_recent_known_dates_at_each_origin(self):
        model=score(observations().groups,Window(horizon=2,gap_days=4),"weighted")
        for row in model["points"]:
            self.assertEqual((date.fromisoformat(row["date"])-date.fromisoformat(row["trained_through"])).days,6)
        with self.assertRaisesRegex(Failure,"few"):
            score(observations().groups,Window(gap_days=365),"weighted")

    def test_manual_grid_with_no_overlap_never_wins_approval(self):
        data=HEADER+b"".join(f"2025-01-{i:02d},100,93,0.25\n".encode() for i in range(1,19))
        a=evaluate_models(history(data,CUTOFF,"realized"),Window(),initial(evaluate(example())))
        self.assertEqual(a["active"]["outside_grid"],5)
        self.assertFalse(a["common_support"])
        self.assertFalse(a["improved"])

    def test_live_lag_uses_decision_cutoff_instead_of_stale_file_end(self):
        model=initial(evaluate(example()))
        out=evaluate_models(observations(),Window(gap_days=4),model)
        self.assertEqual(out["proposed"]["fitted_through"],"2025-06-30")
        latest=history(CSV,date(2025,7,1),"synthetic")
        fresh=evaluate_models(latest,Window(gap_days=4),model)
        self.assertEqual(fresh["proposed"]["fitted_through"],"2025-06-27")

    def test_one_matched_day_or_tiny_volume_cannot_enable_approval(self):
        grid=initial(evaluate(example()))
        for pattern in (["0.25"]*19+["0.38"],["0.38"]*19+["0.25"]):
            data=HEADER+b"".join(f"2025-01-{i:02d},100,90,0.38\n".encode() for i in range(1,11))
            for i,r in enumerate(pattern,11):
                size=10000 if r=="0.25" else 100
                data+=f"2025-01-{i:02d},{size},{size*9//10},{r}\n".encode()
            result=evaluate_models(history(data,CUTOFF,"realized"),Window(holdout=20),grid)
            self.assertFalse(result["common_support"])
            self.assertFalse(result["improved"])

    def test_clamping_alone_cannot_make_a_candidate_win(self):
        data=HEADER+b"".join(f"2025-01-{i:02d},100,80,{0.25 if i==17 else 0.38}\n".encode() for i in range(1,19))
        out=evaluate_models(history(data,CUTOFF,"realized"),Window(),initial(evaluate(example())))
        self.assertTrue(out["common_support"])
        self.assertGreater(D(out["active"]["mae"]),D(out["proposed"]["mae"]))
        self.assertEqual(out["active"]["matched_mae"],out["proposed"]["matched_mae"])
        self.assertFalse(out["improved"])

    def test_rank_deficiency_and_logit_stability(self):
        case=initial(evaluate(example()))
        data=HEADER+b"".join(f"2025-01-{i:02d},100,80,0.38\n".encode() for i in range(1,19))
        a=evaluate_models(history(data,CUTOFF,"realized"),Window(),case)
        self.assertEqual(a["excluded"],[{"family":"logistic","reason":"rank"}])
        self.assertFalse(a["improved"])
        a=evaluate_models(observations(),Window(),case)
        self.assertTrue(a["improved"])
        self.assertEqual(a["proposed"]["family"],"logistic")
        self.assertLess(abs(D(a["proposed"]["beta"])-11),D(".1"))
        self.assertEqual([p["date"] for p in a["active"]["points"]],[p["date"] for p in a["proposed"]["points"]])


class StudioHTTP(unittest.TestCase):
    def setUp(self):
        self.path=Path(self.enterContext(tempfile.TemporaryDirectory()))/"data.db"
        self.c=self.enterContext(serving(self.path,configure=lambda app:setattr(self,"app",app)))
        self.demo=self.c.send("config")["demo"]
        self.orig=self.c.send("evaluate",self.demo)
        self.ref=dict(saved=False,preview_id=self.orig["id"])
        self.state=self.c.send("studio/state",self.ref)
        self.edit=dict(**self.ref,revision=0,spec=self.state["spec"])
        self.service=self.app.state.copilot.studio

    def ask(self,text,handle=""):
        return read(self.c,query(self.ref["preview_id"],text,handle))[-2]

    def load(self,raw=CSV,kind="synthetic",status=200,confirmed="true"):
        return self.c.send("studio/history?preview_id="+self.ref["preview_id"]+
                    "&saved=false&kind="+kind+"&confirmed="+confirmed,raw,status=status)

    def propose(self):
        h=self.load()
        return self.c.send("studio/analyze",dict(**self.ref,revision=0,window={},history_id=h["sha256"]))

    def act(self,v,action,confirmed=False,status=200):
        return self.c.send("studio/action",dict(**self.ref,action=action,revision=0,
                           draft=v["draft"],confirmed=confirmed),status=status)

    def test_catalog_and_new_tools(self):
        tools=self.c.send("ai/tools")["tools"]
        self.assertEqual(len({t["name"] for t in tools}),10)
        for t in tools:
            self.assertFalse(t["inputSchema"]["additionalProperties"])
            self.assertEqual(t["inputSchema"]["required"],["scenario"])
        self.assertEqual(self.ask("Calibrate model")["reason"],"nohistory")
        self.load()
        for name,text in [("inspect_portfolio","Portföyü incele"),("analyze_market","Piyasayı incele"),
                          ("calibrate_model","Modeli kalibre et"),("backtest_model","Geriye dönük test"),
                          ("propose_equation","Denklem öner"),("generate_report","Rapor hazırla")]:
            result=self.ask(text)
            self.assertEqual(result["tool"],name)
            self.assertEqual("draft" in result,name=="propose_equation")
        self.assertEqual(result["report"]["result"],self.orig["decision"]["decision_sha256"])
        self.assertEqual(result["report"]["scenarios"][0]["eligible"],2)
        self.assertEqual(result["portfolio"]["total"],"100000000")
        self.assertFalse(result["market"]["active"])
        self.assertEqual(self.c.send("decisions"),[])

    def test_published_market_same_basis(self):
        m=self.c.send("market/file?code="+CODE,RAW)
        r=self.c.send("evaluate",self.demo|dict(market=dict(code=CODE,dataset=m["dataset"],as_of=NOW)))
        self.ref["preview_id"]=r["id"]
        result=self.ask("Analyze market")["market"]
        self.assertTrue(result["active"])
        self.assertEqual(result["bp"],r["source"]["market"]["spread_bp"])
        self.assertEqual(result["revision"],r["source"]["market"]["revision"])

    def test_preview_parity_and_change_without_writes(self):
        preview=self.c.send("studio/preview",self.edit)
        self.assertFalse(preview["allowed"])
        self.assertNotIn("draft",preview)
        v=preview["view"]
        self.assertEqual(v["curves"]["cross"]["rate"],"0.56")
        self.assertEqual(v["base_choice"],self.orig["decision"]["results"]["base_choice"])
        self.assertEqual(v["protection_cost"],self.orig["decision"]["results"]["protection_cost"])
        s=self.edit["spec"]
        s.update(equation="share + alpha",alpha="0.01",funding="0.46")
        s["shocks"]["joint"].update(factor="2",capacity="18000000")
        s["offers"][0]["rate"]="0.351"
        v=self.c.send("studio/preview",self.edit)["view"]
        self.assertEqual(v["base"]["outcomes"][0]["share"],"0.61")
        self.assertEqual(v["stresses"][0]["outcomes"][0]["share"],"0.41")
        self.assertIsNone(v["protected_choice"]["selected"])
        self.assertEqual(self.c.send("decisions"),[])

    def test_unsafe_or_outside_policy_rejected(self):
        for path,val in [("policy.capacity","30000000"),("policy.min_rate","0.1"),("policy.step","0.0001"),
                         ("policy.min_retention","0.01"),("funding","1.01"),("alpha","1001"),
                         ("shocks.joint.factor","5.01"),("shocks.joint.required",False),("offers.0.rate","0.41x"),
                         ("offers.0.rate","0.38"),("offers.0.share","1.01"),("equation","1/0"),
                         ("equation","0.01"),("equation","rate.real"),("equation","share + 0.2")]:
            with self.subTest(path=path,val=val):
                body=json.loads(json.dumps(self.edit))
                keys=path.split(".")
                obj=body["spec"]
                for k in keys[:-1]:
                    obj=obj[int(k) if k.isdigit() else k]
                obj[keys[-1]]=val
                self.c.send("studio/preview",body,status=422)
        self.assertEqual(self.c.send("studio/state",self.ref)["events"],[])

    def test_no_unconfirmed_data_and_sample_separation(self):
        self.load(confirmed="false",status=422)
        self.load(kind="realized",status=422)
        self.load(raw=(SAMPLE/"portfolio.tr.csv").read_bytes(),status=422)
        self.load(raw=HEADER+b"2100-01-01,100,90,0.38",status=422)
        self.assertIsNone(self.c.send("studio/state",self.ref)["history"])
        self.assertEqual(self.load()["sha256"],sha256(CSV).hexdigest())

    def test_no_improvement_and_forged_parameters(self):
        h=self.load()
        v=self.c.send("studio/manual",dict(**self.edit,history_id=h["sha256"]))
        self.assertFalse(v["allowed"])
        self.act(v,"approve",True,422)
        spec=self.ask("propose equation")["spec"]
        spec["alpha"]="0"
        self.c.send("studio/manual",self.edit|dict(spec=spec,history_id=h["sha256"]),status=422)
        self.assertEqual(self.c.send("decisions"),[])

    def test_edit_reject_expired_and_changed_history_invalidate_approval(self):
        for action in ("edit","reject"):
            v=self.propose()
            self.assertEqual(self.act(v,action)["spec"],v["spec"])
            self.act(v,"approve",True,422)
        v=self.propose()
        self.service.pending=(self.service.pending[0],0)
        self.act(v,"approve",True,422)
        v=self.propose()
        self.load(CSV+b"\n" if not CSV.endswith(b"\n") else CSV.rstrip())
        self.act(v,"approve",True,422)
        self.assertEqual(self.c.send("decisions"),[])

    def test_compare_approve_persist_and_rollback(self):
        v=self.propose()
        self.assertTrue(v["allowed"])
        before=self.act(v,"compare")
        self.assertEqual(before["before"],self.edit["spec"])
        self.assertEqual(before["after"],v["spec"])
        self.act(v,"approve",False,422)
        result=self.act(v,"approve",True)
        self.assertEqual(result["revision"],1)
        self.act(v,"approve",True,422)
        old=self.c.send("decisions/"+self.orig["id"])
        self.assertEqual(old["decision"],self.orig["decision"])
        active=dict(saved=True,preview_id=result["decision"])
        new=self.c.send("decisions/"+active["preview_id"])
        self.assertEqual(new["source"]["studio"]["history"],sha256(CSV).hexdigest())
        self.assertEqual(new["source"]["studio"]["kind"],"synthetic")
        self.assertNotEqual(old["decision"]["decision_sha256"],new["decision"]["decision_sha256"])
        self.c.send("studio/preview",self.edit|dict(revision=1,history_id=v["history"]),status=422)
        with serving(self.path) as other:
            state=other.send("studio/state",active)
            self.assertIsNone(state["history"])
            self.assertEqual(state["spec"],v["spec"])
            other.send("studio/preview",dict(**active,revision=1,spec=state["spec"]))
            undo=dict(**active,revision=1,action="rollback",target=0)
            other.send("studio/action",undo,status=422)
            rolled=other.send("studio/action",dict(**undo,confirmed=True))
            self.assertEqual(rolled,dict(revision=2,decision=old["id"]))
        state=self.c.send("studio/state",self.ref)
        self.assertEqual(state["spec"],before["before"])
        self.assertEqual([a["action"] for a in state["events"]],["rollback","approve","compare","proposal","history"])

    def test_impact_series_matches_engine_for_each_offer_and_scenario(self):
        curves=self.c.send("analytics",self.ref)
        data=self.orig["decision"]["results"]
        scenarios=[data["base"],*data["stresses"]]
        self.assertEqual(len(curves["impact"]),len(data["base"]["outcomes"]))
        for i,item in enumerate(curves["impact"]):
            rows=[s["outcomes"][i] for s in scenarios]
            self.assertEqual(D(item["gap"]),max(D(r["uncovered"]) for r in rows))
            self.assertEqual([D(x) for x in item["loss"]],
                             [D(rows[0]["retained"])-D(r["retained"]) for r in rows])

    def test_chat_coefficients_are_drafts_until_confirmed(self):
        v=self.ask("Set alpha=0.01 beta=0.98")
        self.assertEqual(v["tool"],"propose_equation")
        self.assertEqual(v["before"]["equation"],"share")
        self.assertEqual(v["spec"]["equation"],"alpha + beta * share")
        self.assertEqual(self.c.send("studio/state",self.ref)["revision"],0)
        self.act(v,"approve",False,422)
        r=self.act(v,"approve",True)
        state=self.c.send("studio/state",dict(saved=True,preview_id=r["decision"]))
        self.assertEqual((state["revision"],state["spec"]["beta"]),(1,"0.98"))

    def test_manual_assumption_is_explicit_and_immutable(self):
        self.edit["spec"]["funding"]="0.46"
        v=self.c.send("studio/manual",self.edit)
        r=self.act(v,"approve",True)
        saved=self.c.send("decisions/"+r["decision"])
        self.assertEqual(saved["source"]["studio"]["kind"],"assumption")
        self.assertEqual(saved["decision"]["results"]["base"]["funding_rate"],"0.46")

    def test_byod_requires_realized_history_for_fitted_approval(self):
        meta=self.c.send("sources/file?format=json",(SAMPLE/"portfolio.json").read_bytes())
        imported=self.c.send("evaluate",self.demo|dict(dataset=meta["dataset"],mapping=mapping()))
        self.ref["preview_id"]=imported["id"]
        demo=self.propose()
        self.assertTrue(demo["simulation_only"])
        self.assertFalse(demo["allowed"])
        self.act(demo,"approve",True,422)
        # Independent fixture exercising the attested-history path. All test rows are fictitious.
        data=HEADER+b"".join(f"2025-07-{i:02d},100000,{72000+100*(i%5)},0.38\n".encode() for i in range(1,24))
        h=self.load(data,kind="realized")
        draft=self.ask("Denklem öner")
        self.assertTrue(draft["allowed"])
        self.assertEqual(draft["spec"]["family"],"weighted")
        r=self.act(draft,"approve",True)
        saved=self.c.send("decisions/"+r["decision"])
        self.assertEqual(saved["source"]["studio"]["history"],h["sha256"])
        self.assertEqual(saved["source"]["studio"]["kind"],"realized")
        self.assertEqual(saved["source"]["content_sha256"],imported["source"]["content_sha256"])
        self.assertNotIn("2025-07-01,100000",json.dumps(saved))

    def test_history_expiry_and_draft_origin(self):
        draft=self.propose()
        self.service.loaded=(*self.service.loaded[:2],0)
        self.act(draft,"approve",True,422)
        self.assertEqual(self.ask("Backtest model")["reason"],"nohistory")
        self.assertFalse(self.c.send("decisions"))

    def test_fitted_offer_reprice_preserves_equation_and_audit_history(self):
        v=self.propose()
        result=self.act(v,"approve",True)
        ref=dict(preview_id=result["decision"],saved=True,revision=1)
        self.service.loaded=None
        spec=deepcopy(v["spec"])
        spec["offers"][1]["rate"]="0.39"
        draft=self.c.send("studio/manual",dict(**ref,spec=spec))
        self.assertTrue(draft["allowed"] and draft["conditions_only"])
        self.assertEqual(draft["training"],v["history"])
        new=self.c.send("studio/action",dict(**ref,action="approve",draft=draft["draft"],confirmed=True))
        saved=self.c.send("decisions/"+new["decision"])["source"]["studio"]
        self.assertEqual(saved["spec"]["beta"],v["spec"]["beta"])
        self.assertEqual(saved["history"],v["history"])

    def test_same_family_refresh_scores_saved_coefficients_only_on_new_dates(self):
        data=HEADER+b"".join(f"2025-07-{i:02d},100,72,0.38\n".encode() for i in range(1,14))
        h=self.load(data,"realized")
        v=self.c.send("studio/analyze",dict(**self.ref,revision=0,window={},history_id=h["sha256"]))
        result=self.act(v,"approve",True)
        ref=dict(preview_id=result["decision"],saved=True,revision=1)
        old=self.c.send("studio/analyze",dict(**ref,window={},history_id=h["sha256"]))
        self.assertFalse(old["allowed"] or old["analysis"]["fresh_test"])
        data+=b"".join(f"2025-07-{i:02d},100,82,0.38\n".encode() for i in range(14,25))
        h=self.c.send("studio/history?preview_id="+result["decision"]+"&saved=true&kind=realized&confirmed=true",data)
        new=self.c.send("studio/analyze",dict(**ref,window={},history_id=h["sha256"],family="weighted"))
        self.assertTrue(new["allowed"])
        active=new["analysis"]["active"]
        self.assertEqual(active["alpha"],"0.72")
        self.assertEqual(active["frozen_through"],"2025-07-13")
        self.assertEqual(D(active["mae"]),D("10"))
        self.assertGreater(D(new["spec"]["alpha"]),D(active["alpha"]))
        self.assertEqual(self.c.send("studio/state",dict(saved=True,preview_id=result["decision"]))["revision"],1)

    def test_policy_only_version_preserves_model_without_claiming_improved_fit(self):
        v=self.propose()
        r=self.act(v,"approve",True)
        ref=dict(preview_id=r["decision"],saved=True,revision=1)
        self.service.loaded=None
        spec=v["spec"]
        spec["policy"]["min_retention"]="0.76"
        candidate=self.c.send("studio/manual",dict(**ref,spec=spec))
        self.assertTrue(candidate["conditions_only"])
        self.assertIsNone(candidate["analysis"])
        r=self.c.send("studio/action",dict(**ref,action="approve",draft=candidate["draft"],confirmed=True))
        saved=self.c.send("decisions/"+r["decision"])
        self.assertEqual(saved["source"]["studio"]["history"],v["history"])
        self.assertEqual(saved["source"]["studio"]["spec"]["beta"],spec["beta"])

    def test_model_output_uses_strict_human_action_contract(self):
        draft=self.propose()
        body=dict(**self.ref,action="approve",revision=0,draft=draft["draft"],confirmed=True)
        for changes in [dict(spec=draft["spec"]),dict(confirmed=1),dict(confirmed="true"),
                        dict(revision=1),dict(draft="a"*64),dict(tool="approve")]:
            self.c.send("studio/action",body|changes,status=422)
        self.assertEqual(self.c.send("decisions"),[])
        self.assertEqual(self.ask("Compare offers")["base"],"0.38")

    def test_chain_detects_edited_payload_and_truncation(self):
        self.ask("inspect portfolio")
        self.propose()
        with self.service.records.connection() as db:
            db.execute("DELETE FROM studio_events WHERE seq=(SELECT MAX(seq) FROM studio_events)")
        self.assertEqual(self.c.send("studio/state",self.ref,status=422)["error"],"integrity")
        with self.service.records.connection() as db:
            db.execute("UPDATE studio_events SET body='{}' WHERE seq=1")
        self.assertEqual(self.c.send("studio/state",self.ref,status=422)["error"],"integrity")

    def test_remote_tool_selection_is_scoped_and_private_history_stays_local(self):
        seen=[]
        def route(req):
            seen.append(req.content)
            return httpx.Response(200,json={"choices":[{"finish_reason":"tool_calls","message":{
                "tool_calls":[{"function":{"name":"propose_equation","arguments":'{"scenario":"base"}'}}]}}]})
        self.app.state.copilot.transport=httpx.MockTransport(route)
        handle=self.c.send("ai/configure",dict(provider="custom",model="qa",endpoint="https://test.invalid/v1",key="test"))["handle"]
        self.load()
        v=self.ask("Propose equation",handle)
        self.assertEqual(v["model"],"custom/qa")
        self.assertEqual(len(seen),1)
        self.assertNotIn(b"2025-06-01",seen[0])
        self.assertNotIn(v["history"].encode(),seen[0])
        self.assertNotIn(b"25000000",seen[0])
        self.load(CSV.replace(b"1000000,",b"1000001,",1),kind="realized")
        events=read(self.c,query(self.ref["preview_id"],"Propose equation",handle))
        self.assertEqual(events[0]["reason"],"private")
        self.assertEqual(events[-2]["model"],"local")
        self.assertEqual(len(seen),1)
        self.assertEqual(self.c.send("studio/state",self.ref)["events"][0]["tool"],"propose_equation")
