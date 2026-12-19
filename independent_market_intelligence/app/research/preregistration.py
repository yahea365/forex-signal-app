from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, pstdev
from math import sqrt, erfc
from statistics import NormalDist

FAMILIES={"SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}
HOLD_BARS={"SCALP":1,"SWING":3,"MULTI_DAY":12,"FUTURE_TURNING_POINT":3}
COST_KEYS=("spread_bps","commission_bps","slippage_bps","swap_bps")


def _finite_number(value, name, minimum=0.0, maximum=1000.0):
    if isinstance(value,bool) or not isinstance(value,(int,float)):
        raise ValueError(f"{name} must be numeric")
    value=float(value)
    if not math.isfinite(value) or value<minimum or value>maximum:
        raise ValueError(f"{name} must be finite and between {minimum} and {maximum}")
    return value


def calculate_required_sample_size(minimum_detectable_effect_bps,
                                  expected_std_dev_bps,
                                  target_power=0.8,
                                  alpha=0.05,
                                  design_effect=1.0):
    """Normal-approximation sample size for a two-sided one-sample mean test.

    design_effect is a preregistered inflation factor for dependence/clustering.
    This is planning guidance, not a substitute for HAC/clustered inference.
    """
    effect=_finite_number(minimum_detectable_effect_bps,
                         "minimum_detectable_effect_bps",1e-9,100000.0)
    sigma=_finite_number(expected_std_dev_bps,"expected_std_dev_bps",1e-9,100000.0)
    power=_finite_number(target_power,"target_power",0.5,0.999)
    significance=_finite_number(alpha,"alpha",0.001,0.2)
    inflation=_finite_number(design_effect,"design_effect",1.0,100.0)
    normal=NormalDist()
    z_alpha=normal.inv_cdf(1.0-significance/2.0)
    z_power=normal.inv_cdf(power)
    independent_n=((z_alpha+z_power)*sigma/effect)**2
    required=max(2,int(math.ceil(independent_n*inflation)))
    return {
        "method":"TWO_SIDED_NORMAL_APPROXIMATION",
        "minimum_detectable_effect_bps":effect,
        "expected_std_dev_bps":sigma,
        "target_power":power,
        "alpha":significance,
        "design_effect":inflation,
        "independent_observations_before_inflation":int(math.ceil(independent_n)),
        "required_observations":required,
        "assumptions":["independent observations before design-effect inflation",
                       "approximately normal sampling distribution of the mean",
                       "effect and volatility assumptions fixed before final holdout"],
        "limitations":["approximation; not exact finite-sample power",
                       "design effect must conservatively reflect dependence",
                       "does not correct multiple testing"],
    }


def _timestamp(value,name):
    if not isinstance(value,str):
        raise ValueError(f"{name} must be timezone-aware ISO-8601")
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be timezone-aware ISO-8601") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return dt.astimezone(timezone.utc)


def _signal(closes,index,fast,slow,family):
    if index<slow or index<5:
        return 0
    fast_mean=mean(closes[index-fast+1:index+1])
    slow_mean=mean(closes[index-slow+1:index+1])
    if family=="FUTURE_TURNING_POINT":
        prior=closes[index-2]-closes[index-5]
        recent=closes[index]-closes[index-2]
        return 1 if prior<0<recent else (-1 if prior>0>recent else 0)
    if family=="SCALP":
        momentum=closes[index]/closes[index-3]-1
        return 1 if fast_mean>slow_mean and momentum>0 else (-1 if fast_mean<slow_mean and momentum<0 else 0)
    return 1 if closes[index]>fast_mean>slow_mean else (-1 if closes[index]<fast_mean<slow_mean else 0)


def _returns(candles,family,params,start,end,hold,cost_bps):
    closes=[float(c["close"]) for c in candles]
    values=[]
    # Only signals formed inside [start,end); each fill begins at the next bar open.
    for i in range(max(start,params["slow"],5),min(end-hold,len(candles)-hold),hold):
        direction=_signal(closes,i,params["fast"],params["slow"],family)
        if direction==0:
            continue
        entry=float(candles[i+1]["open"])
        exit_price=float(candles[i+hold]["close"])
        values.append(direction*(exit_price/entry-1)*10000.0-cost_bps)
    return values


def _hac_tstat(values,max_lag=5):
    n=len(values)
    if n<2:
        return None
    mu=mean(values)
    centered=[x-mu for x in values]
    long_run=sum(x*x for x in centered)/n
    lag_limit=min(max_lag,n-1)
    for lag in range(1,lag_limit+1):
        covariance=sum(centered[i]*centered[i-lag] for i in range(lag,n))/n
        long_run+=2*(1-lag/(lag_limit+1))*covariance
    if long_run<=0:
        return None
    return mu/sqrt(long_run/n)


def _validate_snapshot(snapshot):
    candles=snapshot.get("candles")
    if not isinstance(candles,list) or len(candles)<300:
        raise ValueError("at least 300 candles are required for locked final holdout research")
    previous=None
    for i,candle in enumerate(candles):
        if not isinstance(candle,dict):
            raise ValueError(f"candle {i} must be an object")
        vals=[]
        for key in ("open","high","low","close"):
            value=candle.get(key)
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:
                raise ValueError(f"invalid {key} at candle {i}")
            vals.append(float(value))
        o,h,l,cl=vals
        if h<max(o,cl,l) or l>min(o,cl,h):
            raise ValueError(f"invalid OHLC range at candle {i}")
        stamp=candle.get("timestamp")
        if isinstance(stamp,(int,float)) and not isinstance(stamp,bool) and math.isfinite(stamp):
            order=float(stamp)
        else:
            order=_timestamp(stamp,f"candle {i} timestamp").timestamp()
        if previous is not None and order<=previous:
            raise ValueError("candles must be strictly increasing")
        previous=order
    required=("snapshot_id","checksum_sha256","symbol","timeframe","source","source_timestamp")
    if any(not snapshot.get(k) for k in required):
        raise ValueError("snapshot checksum and complete provenance are required")
    _timestamp(snapshot["source_timestamp"],"source_timestamp")


def normalize_protocol(record,snapshot):
    if not isinstance(record,dict):
        raise ValueError("protocol must be an object")
    _validate_snapshot(snapshot)
    family=str(record.get("family") or "").upper()
    if family not in FAMILIES:
        raise ValueError("unsupported family")
    if str(record.get("symbol") or "").upper()!=str(snapshot["symbol"]).upper():
        raise ValueError("protocol symbol must match the immutable snapshot")
    if str(record.get("timeframe") or "").upper()!=str(snapshot["timeframe"]).upper():
        raise ValueError("protocol timeframe must match the immutable snapshot")
    if str(record.get("snapshot_id") or "")!=snapshot["snapshot_id"]:
        raise ValueError("protocol snapshot_id does not match the stored snapshot")
    hypothesis=str(record.get("hypothesis") or "").strip()
    if len(hypothesis)<20 or len(hypothesis)>2000:
        raise ValueError("hypothesis must contain 20 to 2000 characters")
    metric=str(record.get("primary_metric") or "NET_EXPECTANCY_BPS").upper()
    if metric!="NET_EXPECTANCY_BPS":
        raise ValueError("primary_metric must be NET_EXPECTANCY_BPS")
    candidates=record.get("parameter_candidates")
    if not isinstance(candidates,list) or not 1<=len(candidates)<=32:
        raise ValueError("parameter_candidates must contain 1 to 32 frozen candidates")
    normalized=[]
    for candidate in candidates:
        if not isinstance(candidate,dict):
            raise ValueError("each parameter candidate must be an object")
        fast=candidate.get("fast"); slow=candidate.get("slow")
        if type(fast) is not int or type(slow) is not int or not 2<=fast<slow<=150:
            raise ValueError("each candidate requires integer 2 <= fast < slow <= 150")
        normalized.append({"fast":fast,"slow":slow})
    if len({(x["fast"],x["slow"]) for x in normalized})!=len(normalized):
        raise ValueError("duplicate parameter candidates are not allowed")
    fraction=_finite_number(record.get("holdout_fraction",0.25),"holdout_fraction",0.2,0.4)
    costs=record.get("costs_bps")
    if not isinstance(costs,dict) or any(key not in costs for key in COST_KEYS):
        raise ValueError("all four cost components are required")
    costs={key:_finite_number(costs[key],key,0,100) for key in COST_KEYS}
    if sum(costs.values())>400:
        raise ValueError("total round-trip costs cannot exceed 400 bps")
    min_trades=record.get("min_oos_trades",50)
    if type(min_trades) is not int or not 30<=min_trades<=10000:
        raise ValueError("min_oos_trades must be an integer from 30 to 10000")
    power_record=record.get("power_analysis")
    if not isinstance(power_record,dict):
        raise ValueError("power_analysis must declare minimum detectable effect and expected standard deviation")
    power=calculate_required_sample_size(
        power_record.get("minimum_detectable_effect_bps"),
        power_record.get("expected_std_dev_bps"),
        power_record.get("target_power",0.8),
        power_record.get("alpha",0.05),
        power_record.get("design_effect",1.0),
    )
    correction_family=str(record.get("correction_family_id") or f"{snapshot['symbol']}:{family}:{snapshot['timeframe']}").strip()
    if not correction_family or len(correction_family)>120:
        raise ValueError("correction_family_id must contain 1 to 120 characters")
    source=str(snapshot["source"]).strip().lower()
    if any(token in source for token in ("synthetic","fixture","test-","demo")):
        raise ValueError("synthetic, fixture, test and demo snapshots cannot be preregistered")
    return {
        "protocol_id":str(record.get("protocol_id") or "").strip(),
        "registered_at":datetime.now(timezone.utc).isoformat(),
        "family":family,"symbol":str(snapshot["symbol"]).upper(),
        "timeframe":str(snapshot["timeframe"]).upper(),
        "snapshot_id":snapshot["snapshot_id"],
        "snapshot_checksum_sha256":snapshot["checksum_sha256"],
        "source":snapshot["source"],"source_timestamp":snapshot["source_timestamp"],
        "hypothesis":hypothesis,"primary_metric":metric,
        "parameter_candidates":normalized,"holdout_fraction":fraction,
        "costs_bps":costs,"total_cost_bps":sum(costs.values()),
        "min_oos_trades":min_trades,"power_analysis":power,"correction_family_id":correction_family,
        "selection_policy":"SELECT_ON_DEVELOPMENT_ONLY; EVALUATE_ONE_FROZEN_CONFIGURATION_ON_FINAL_HOLDOUT",
        "final_holdout_policy":"ONE_SHOT_IMMUTABLE; NO_REPEATED_TUNING",
        "promotion":"DISABLED",
    }


def evaluate_protocol(protocol,snapshot):
    _validate_snapshot(snapshot)
    if snapshot["snapshot_id"]!=protocol["snapshot_id"] or snapshot["checksum_sha256"]!=protocol["snapshot_checksum_sha256"]:
        raise ValueError("stored snapshot checksum does not match preregistered protocol")
    candles=snapshot["candles"]
    n=len(candles)
    holdout_start=int(n*(1.0-protocol["holdout_fraction"]))
    if holdout_start<150 or n-holdout_start<80:
        raise ValueError("development or final holdout partition is too small")
    family=protocol["family"]
    hold=HOLD_BARS[family]
    cost=protocol["total_cost_bps"]
    ranked=[]
    minimum_development_trades=max(10,protocol["min_oos_trades"]//2)
    for params in protocol["parameter_candidates"]:
        dev=_returns(candles,family,params,0,holdout_start,hold,cost)
        if len(dev)>=minimum_development_trades:
            ranked.append((sum(dev),len(dev),params))
    if not ranked:
        raise ValueError("development partition has insufficient trades for any preregistered parameter candidate")
    # Deterministic tie-break: higher development net, then more observations,
    # then smaller fast and slow windows. Final holdout is not read for selection.
    ranked.sort(key=lambda row:(row[0],row[1],-row[2]["fast"],-row[2]["slow"]),reverse=True)
    selected=ranked[0][2]
    oos=_returns(candles,family,selected,holdout_start,n,hold,cost)
    baseline=[]
    for i in range(holdout_start,n-hold,hold):
        entry=float(candles[i+1]["open"])
        exit_price=float(candles[i+hold]["close"])
        baseline.append((exit_price/entry-1)*10000.0-cost)
    wins=[x for x in oos if x>0]
    losses=[x for x in oos if x<0]
    net=sum(oos)
    expectancy=mean(oos) if oos else None
    hac=_hac_tstat(oos)
    p_value=(erfc(abs(hac)/sqrt(2)) if hac is not None else 1.0)
    enough=len(oos)>=protocol["min_oos_trades"]
    power_adequate=len(oos)>=protocol["power_analysis"]["required_observations"]
    positive=net>0
    beats_baseline=bool(oos and net>sum(baseline))
    statistically_screened=(len(oos)>=50 and hac is not None and hac>=2.8)
    return {
        "protocol_id":protocol["protocol_id"],
        "family":family,"symbol":protocol["symbol"],"timeframe":protocol["timeframe"],
        "snapshot_id":protocol["snapshot_id"],
        "snapshot_checksum_sha256":protocol["snapshot_checksum_sha256"],
        "development_bars":holdout_start,"final_holdout_bars":n-holdout_start,
        "selected_parameters":selected,
        "minimum_development_trades":minimum_development_trades,
        "eligible_development_candidates":len(ranked),
        "development_candidate_scores":[
            {"parameters":row[2],"development_net_bps":round(row[0],6),"development_trades":row[1]}
            for row in ranked],
        "final_holdout_trade_count":len(oos),
        "power_analysis":{**protocol["power_analysis"],
            "observed_oos_trades":len(oos),
            "sample_size_adequate":power_adequate},
        "final_holdout_wins":len(wins),"final_holdout_losses":len(losses),
        "final_holdout_breakeven":len(oos)-len(wins)-len(losses),
        "net_win_rate":(len(wins)/len(oos) if oos else None),
        "net_expectancy_bps":expectancy,
        "total_net_return_bps":net,
        "total_cost_bps":len(oos)*cost,
        "baseline_net_return_bps":sum(baseline),
        "hac_t_statistic":hac,"uncorrected_two_sided_p_value":p_value,
        "evidence":{
            "minimum_oos_sample":enough,
            "planned_power_sample_achieved":power_adequate,
            "positive_net_return":positive,
            "beats_predefined_passive_baseline":beats_baseline,
            "statistical_screen":statistically_screened,
        },
        "status":"OOS_SCREEN_PENDING_HOLM_CORRECTION_AND_INDEPENDENT_REVIEW",
        "final_holdout_evaluated_once":True,
        "parameter_selection_used_final_holdout":False,
        "data_source_authentication":"NOT_PERFORMED",
        "fill_authentication":"NOT_APPLICABLE_CANDLE_BACKTEST",
        "cost_assumptions":"DECLARED_NOT_BROKER_VERIFIED",
        "promotion":"DISABLED","signal_delivery":"DISABLED","trade_execution":"DISABLED",
    }


class PreregistrationRegistry:
    def __init__(self,path):
        self.path=str(path)
        Path(self.path).parent.mkdir(parents=True,exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS preregistered_protocols(
                protocol_id TEXT PRIMARY KEY, registered_at TEXT NOT NULL,
                config_sha256 TEXT NOT NULL, protocol_json TEXT NOT NULL,
                result_json TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_protocol_registered ON preregistered_protocols(registered_at)")
            db.execute("""CREATE TABLE IF NOT EXISTS correction_families(
                correction_family_id TEXT PRIMARY KEY, sealed_at TEXT NOT NULL,
                hypothesis_count INTEGER NOT NULL, manifest_sha256 TEXT NOT NULL)""")

    def register(self,record,snapshot):
        protocol=normalize_protocol(record,snapshot)
        if not protocol["protocol_id"]:
            import uuid
            protocol["protocol_id"]=str(uuid.uuid4())
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT config_sha256,registered_at,protocol_json FROM preregistered_protocols WHERE protocol_id=?",
                           (protocol["protocol_id"],)).fetchone()
            if row:
                protocol["registered_at"]=json.loads(row[2])["registered_at"]
            config=json.dumps(protocol,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
            digest=hashlib.sha256(config.encode()).hexdigest()
            if row:
                if row[0]!=digest:
                    raise ValueError("protocol_id already exists with different frozen configuration")
                return {"protocol_id":protocol["protocol_id"],"config_sha256":digest,
                        "registered_at":row[1],"status":"ALREADY_PREREGISTERED"}
            sealed=db.execute("SELECT 1 FROM correction_families WHERE correction_family_id=?",
                              (protocol["correction_family_id"],)).fetchone()
            if sealed:
                raise ValueError("correction family is sealed; no additional hypotheses may be registered")
            db.execute("INSERT INTO preregistered_protocols VALUES(?,?,?,?,NULL)",
                       (protocol["protocol_id"],protocol["registered_at"],digest,config))
        return {"protocol_id":protocol["protocol_id"],"config_sha256":digest,
                "registered_at":protocol["registered_at"],"status":"PRE_REGISTERED_FINAL_HOLDOUT_LOCKED"}

    def get(self,protocol_id):
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT protocol_json,result_json FROM preregistered_protocols WHERE protocol_id=?",
                           (protocol_id,)).fetchone()
        if not row:
            return None
        return json.loads(row[0]),(json.loads(row[1]) if row[1] else None)

    def evaluate_once(self,protocol_id,snapshot):
        found=self.get(protocol_id)
        if not found:
            raise KeyError("preregistered protocol not found")
        protocol,existing=found
        if existing:
            return {**existing,"status":"ALREADY_EVALUATED_IMMUTABLE"}
        result=evaluate_protocol(protocol,snapshot)
        serialized=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False)
        with sqlite3.connect(self.path) as db:
            cursor=db.execute("UPDATE preregistered_protocols SET result_json=? WHERE protocol_id=? AND result_json IS NULL",
                              (serialized,protocol_id))
            if cursor.rowcount==0:
                row=db.execute("SELECT result_json FROM preregistered_protocols WHERE protocol_id=?",
                               (protocol_id,)).fetchone()
                return json.loads(row[0])
        return result

    def list(self,limit=1000):
        with sqlite3.connect(self.path) as db:
            rows=db.execute("SELECT protocol_json,result_json FROM preregistered_protocols ORDER BY registered_at DESC LIMIT ?",
                            (min(max(int(limit),1),5000),)).fetchall()
        return [{"protocol":json.loads(row[0]),"result":json.loads(row[1]) if row[1] else None}
                for row in rows]

    def seal_correction_family(self,correction_family_id):
        family=str(correction_family_id or "").strip()
        if not family or len(family)>120:
            raise ValueError("correction_family_id must contain 1 to 120 characters")
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            rows=db.execute(
                "SELECT protocol_id,config_sha256 FROM preregistered_protocols WHERE json_extract(protocol_json,'$.correction_family_id')=? ORDER BY protocol_id",
                (family,),
            ).fetchall()
            if not rows:
                raise ValueError("cannot seal an empty correction family")
            manifest=[{"protocol_id":row[0],"config_sha256":row[1]} for row in rows]
            canonical=json.dumps(manifest,sort_keys=True,separators=(",",":"))
            digest=hashlib.sha256(canonical.encode()).hexdigest()
            existing=db.execute(
                "SELECT sealed_at,hypothesis_count,manifest_sha256 FROM correction_families WHERE correction_family_id=?",
                (family,),
            ).fetchone()
            if existing:
                if existing[1]!=len(manifest) or existing[2]!=digest:
                    raise ValueError("sealed correction family manifest integrity mismatch")
                return {"correction_family_id":family,"status":"ALREADY_SEALED",
                        "sealed_at":existing[0],"hypothesis_count":existing[1],
                        "manifest_sha256":existing[2]}
            sealed_at=datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO correction_families VALUES(?,?,?,?)",
                       (family,sealed_at,len(manifest),digest))
        return {"correction_family_id":family,"status":"SEALED",
                "sealed_at":sealed_at,"hypothesis_count":len(manifest),
                "manifest_sha256":digest,"registration":"CLOSED"}

    def holm_audit(self,correction_family_id):
        # Multiple-testing correction must include the complete registered family;
        # do not silently truncate at the public listing endpoint's page-size limit.
        with sqlite3.connect(self.path) as db:
            rows=db.execute("SELECT protocol_json,result_json FROM preregistered_protocols").fetchall()
        registered=[]
        for protocol_json,result_json in rows:
            protocol=json.loads(protocol_json)
            if protocol.get("correction_family_id")==correction_family_id:
                registered.append({"protocol":protocol,
                    "result":json.loads(result_json) if result_json else None})
        with sqlite3.connect(self.path) as db:
            sealed_row=db.execute(
                "SELECT sealed_at,hypothesis_count,manifest_sha256 FROM correction_families WHERE correction_family_id=?",
                (correction_family_id,),
            ).fetchone()
        family_sealed=sealed_row is not None
        if sealed_row and sealed_row[1]!=len(registered):
            raise ValueError("sealed correction family hypothesis count mismatch")
        if not registered:
            return {"correction_family_id":correction_family_id,"registered_hypotheses":0,
                    "completed_hypotheses":0,"pending_hypotheses":0,
                    "method":"HOLM_BONFERRONI","alpha":0.05,"results":[],
                    "promotion":"DISABLED","family_status":"EMPTY_NOT_SEALED"}
        hypotheses=[]
        for item in registered:
            result=item["result"]
            raw=(float(result.get("uncorrected_two_sided_p_value",1.0))
                 if result else 1.0)
            hypotheses.append({
                "protocol_id":item["protocol"]["protocol_id"],
                "raw_p_value":raw,
                "status":"COMPLETED" if result else "REGISTERED_NOT_RUN",
            })
        ordered=sorted(hypotheses,key=lambda row:row["raw_p_value"])
        m=len(ordered)
        adjusted=[]
        running=0.0
        for index,row in enumerate(ordered):
            value=min(1.0,(m-index)*row["raw_p_value"])
            running=max(running,value)
            adjusted.append({
                **row,
                "holm_adjusted_p_value":running,
                "reject_null_at_0_05":family_sealed and running<=0.05 and row["status"]=="COMPLETED",
                "interpretation":"SCREEN_ONLY_APPROXIMATE_NORMAL_P_VALUE_FROM_HAC_T_STATISTIC",
            })
        return {"correction_family_id":correction_family_id,
                "registered_hypotheses":m,
                "completed_hypotheses":sum(row["status"]=="COMPLETED" for row in ordered),
                "pending_hypotheses":sum(row["status"]!="COMPLETED" for row in ordered),
                "method":"HOLM_BONFERRONI","alpha":0.05,"results":adjusted,
                "family_status":"SEALED" if family_sealed else "OPEN_NOT_FINAL",
                "sealed_at":sealed_row[0] if sealed_row else None,
                "manifest_sha256":sealed_row[2] if sealed_row else None,
                "final_rejections_authorized":family_sealed,
                "promotion":"DISABLED","note":"All registered hypotheses, including unrun tests, remain in the correction family. No final rejection is reported until the family is sealed. Approximate p-values; small-sample and non-normality limitations remain."}
