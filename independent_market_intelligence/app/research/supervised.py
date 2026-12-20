"""Leakage-aware shallow tree and neural-network research baselines."""
from __future__ import annotations

import random
from math import isfinite, sqrt
from statistics import mean, pstdev
from typing import Iterable


def _build_dataset(returns: list[float], lookback: int, horizon: int):
    rows=[]; targets=[]; origins=[]
    for origin in range(lookback,len(returns)-horizon+1):
        history=returns[origin-lookback:origin]
        features=list(history)
        for width in (3,6,lookback):
            window=history[-width:]
            features.append(mean(window))
            features.append(pstdev(window) if len(window)>1 else 0.0)
            features.append(sum(window))
        target=sum(returns[origin:origin+horizon])
        rows.append(features); targets.append(target); origins.append(origin)
    return rows,targets,origins


def _sse(total: float, total_sq: float, count: int) -> float:
    return max(0.0,total_sq-total*total/count) if count else 0.0


def _fit_tree_node(x, y, depth, max_depth, min_leaf):
    count=len(y); total=sum(y); total_sq=sum(value*value for value in y)
    node={"value":total/count}
    if depth>=max_depth or count<2*min_leaf:
        return node
    parent_error=_sse(total,total_sq,count)
    best_gain=0.0; best=None
    feature_count=len(x[0])
    for feature in range(feature_count):
        ordered=sorted((x[index][feature],y[index]) for index in range(count))
        values=[item[0] for item in ordered]
        prefix=[0.0]; prefix_sq=[0.0]
        for _,target in ordered:
            prefix.append(prefix[-1]+target)
            prefix_sq.append(prefix_sq[-1]+target*target)
        step=max(1,count//16)
        positions=list(range(min_leaf,count-min_leaf+1,step))
        if count-min_leaf not in positions:
            positions.append(count-min_leaf)
        for position in positions:
            if values[position-1]>=values[position]:
                continue
            left_sum=prefix[position]; left_sq=prefix_sq[position]
            right_count=count-position
            right_sum=total-left_sum; right_sq=total_sq-left_sq
            gain=parent_error-_sse(left_sum,left_sq,position)-_sse(right_sum,right_sq,right_count)
            if gain>best_gain:
                best_gain=gain
                best=(feature,(values[position-1]+values[position])/2)
    if best is None:
        return node
    feature,threshold=best
    left_indices=[i for i,row in enumerate(x) if row[feature]<=threshold]
    right_indices=[i for i,row in enumerate(x) if row[feature]>threshold]
    if len(left_indices)<min_leaf or len(right_indices)<min_leaf:
        return node
    node.update({"feature":feature,"threshold":threshold,
        "left":_fit_tree_node([x[i] for i in left_indices],[y[i] for i in left_indices],
                              depth+1,max_depth,min_leaf),
        "right":_fit_tree_node([x[i] for i in right_indices],[y[i] for i in right_indices],
                               depth+1,max_depth,min_leaf)})
    return node


def _tree_predict(node, row):
    while "feature" in node:
        node=node["left"] if row[node["feature"]]<=node["threshold"] else node["right"]
    return node["value"]


def _standardize(train_x, other_x):
    width=len(train_x[0])
    centers=[mean(row[j] for row in train_x) for j in range(width)]
    scales=[max(pstdev(row[j] for row in train_x),1e-12) for j in range(width)]
    def transform(rows):
        return [[(row[j]-centers[j])/scales[j] for j in range(width)] for row in rows]
    return transform(train_x),transform(other_x),centers,scales


def _fit_mlp(train_x, train_y, *, seed: int, epochs: int = 80):
    rng=random.Random(seed)
    width=len(train_x[0]); hidden=8
    target_center=mean(train_y)
    target_scale=max(pstdev(train_y),1e-12)
    y=[(value-target_center)/target_scale for value in train_y]
    w1=[[rng.uniform(-0.08,0.08) for _ in range(width)] for _ in range(hidden)]
    b1=[0.0]*hidden
    w2=[rng.uniform(-0.08,0.08) for _ in range(hidden)]
    b2=0.0
    learning_rate=0.01
    order=list(range(len(train_x)))
    for _epoch in range(epochs):
        rng.shuffle(order)
        for index in order:
            row=train_x[index]
            activations=[]
            for unit in range(hidden):
                z=b1[unit]+sum(w1[unit][j]*row[j] for j in range(width))
                activations.append(__import__("math").tanh(z))
            prediction=b2+sum(w2[unit]*activations[unit] for unit in range(hidden))
            error=prediction-y[index]
            grad_hidden=[error*w2[unit]*(1-activations[unit]**2) for unit in range(hidden)]
            for unit in range(hidden):
                w2[unit]-=learning_rate*(error*activations[unit]+1e-5*w2[unit])
                b1[unit]-=learning_rate*grad_hidden[unit]
                for feature in range(width):
                    w1[unit][feature]-=learning_rate*(
                        grad_hidden[unit]*row[feature]+1e-5*w1[unit][feature])
            b2-=learning_rate*error
    return {"w1":w1,"b1":b1,"w2":w2,"b2":b2,
            "target_center":target_center,"target_scale":target_scale}


def _mlp_predict(model, rows):
    import math
    predictions=[]
    for row in rows:
        hidden=[math.tanh(model["b1"][unit]+sum(
            model["w1"][unit][j]*row[j] for j in range(len(row))))
            for unit in range(len(model["w1"]))]
        scaled=model["b2"]+sum(model["w2"][unit]*hidden[unit] for unit in range(len(hidden)))
        predictions.append(model["target_center"]+model["target_scale"]*scaled)
    return predictions


def _metrics(actual, predicted):
    errors=[prediction-target for target,prediction in zip(actual,predicted)]
    mae=mean(abs(value) for value in errors)
    rmse=sqrt(mean(value*value for value in errors))
    directional=sum((target>=0)==(prediction>=0) for target,prediction in zip(actual,predicted))/len(actual)
    baseline=mean(abs(value) for value in actual)
    return {"mae":mae,"rmse":rmse,"directional_accuracy":directional,
            "zero_return_baseline_mae":baseline,
            "mae_skill_vs_zero_baseline":1.0-mae/baseline if baseline>0 else None}


def evaluate_supervised_models(
    returns: Iterable[float],
    *,
    horizon: int = 3,
    lookback: int = 12,
    seed: int = 17,
    mlp_epochs: int = 80,
) -> dict:
    """Evaluate tree/MLP models with chronological purged train/validation/test."""
    raw_values=list(returns)
    if any(isinstance(value,bool) or not isinstance(value,(int,float)) for value in raw_values):
        raise ValueError("returns must contain only finite numeric observations")
    values=[float(value) for value in raw_values]
    if len(values)<120 or any(not isfinite(value) for value in values):
        raise ValueError("at least 120 finite ordered returns are required")
    if isinstance(horizon,bool) or not isinstance(horizon,int) or not 1<=horizon<=24:
        raise ValueError("horizon must be between 1 and 24")
    if isinstance(lookback,bool) or not isinstance(lookback,int) or not 8<=lookback<=64:
        raise ValueError("lookback must be between 8 and 64")
    if isinstance(mlp_epochs,bool) or not isinstance(mlp_epochs,int) or not 10<=mlp_epochs<=300:
        raise ValueError("mlp_epochs must be between 10 and 300")
    x,y,origins=_build_dataset(values,lookback,horizon)
    n=len(x)
    train_end=int(n*0.70)
    validation_end=int(n*0.85)
    validation_start=train_end+horizon
    test_start=validation_end+horizon
    if validation_start>=validation_end or test_start>=n or n-test_start<10:
        raise ValueError("insufficient rows after chronological purging")
    train_x=x[:train_end]; train_y=y[:train_end]
    validation_x=x[validation_start:validation_end]
    validation_y=y[validation_start:validation_end]
    test_x=x[test_start:]; test_y=y[test_start:]
    train_target_end_origin=origins[train_end-1]+horizon-1
    validation_first_origin=origins[validation_start]
    validation_target_end_origin=origins[validation_end-1]+horizon-1
    test_first_origin=origins[test_start]
    if train_target_end_origin>=validation_first_origin:
        raise ValueError("training labels overlap the chronological validation segment")
    if validation_target_end_origin>=test_first_origin:
        raise ValueError("validation labels overlap the untouched test segment")
    # Bound fit cost to the latest contiguous training observations.
    if len(train_x)>2000:
        train_x=train_x[-2000:]; train_y=train_y[-2000:]
    tree=_fit_tree_node(train_x,train_y,0,max_depth=3,min_leaf=10)
    tree_predictions=[_tree_predict(tree,row) for row in test_x]
    standardized_train,standardized_test,_,_=_standardize(train_x,test_x)
    mlp=_fit_mlp(standardized_train,train_y,seed=seed,epochs=mlp_epochs)
    mlp_predictions=_mlp_predict(mlp,standardized_test)
    return {
        "status":"RESEARCH_ONLY",
        "target":"sum of next horizon returns",
        "horizon_observations":horizon,
        "feature_lookback":lookback,
        "feature_count":len(x[0]),
        "rows_total":n,
        "train_rows_used":len(train_x),
        "validation_rows_purged_split":len(validation_y),
        "test_rows":len(test_y),
        "purge_gap_observations":horizon,
        "train_target_end_origin":train_target_end_origin,
        "validation_first_origin":validation_first_origin,
        "validation_target_end_origin":validation_target_end_origin,
        "test_first_origin":test_first_origin,
        "train_validation_purge_gap_observations":validation_start-train_end,
        "validation_test_purge_gap_observations":test_start-validation_end,
        "models":{
            "cart_regression_tree":{"metrics":_metrics(test_y,tree_predictions),
                                    "max_depth":3,"minimum_leaf":10},
            "one_hidden_layer_tanh_mlp":{"metrics":_metrics(test_y,mlp_predictions),
                                         "hidden_units":8,"epochs":mlp_epochs,
                                         "seed":seed},
        },
        "validation_role":"chronological holdout; not used for hyperparameter tuning",
        "preprocessing_fit_scope":"training segment only",
        "status_note":"No model is selected or promoted from this comparison.",
        "limitations":[
            "simple handcrafted lag/rolling features only",
            "small CART and MLP are baselines, not state-of-the-art learners",
            "no hyperparameter search or nested model selection is performed",
            "serial dependence and regime instability remain research risks",
        ],
    }
