"""Pure creative diagnostics. Inputs are anonymous categories and aggregate observations."""
from collections import Counter, defaultdict
from statistics import median


# Family gates come from the workspace. Each row describes an original zh-TW writing exercise.
# name, opening pattern, evidence to show, failure to avoid
CATALOG = {
    "news_shock": [
        ("release_demo", "剛上線的功能，從第一個操作開始", "已開放的實機畫面", "把候補寫成開放"),
        ("rule_change", "新規則剛公開，哪個步驟要重做？", "生效日期與適用對象", "把局部測試當成全面生效"),
        ("unexpected_access", "正式開放後，誰能多做哪一步？", "資格與權限對照", "漏講限制"),
        ("first_run", "剛實測新功能，先看第一個結果", "未剪掉關鍵步驟的錄影", "把一次測試推廣到所有人"),
    ],
    "proof_number": [
        ("time_delta", "實測同一工作前後耗時", "等量任務的計時", "略過準備成本"),
        ("cost_delta", "拆解同一需求兩種帳單", "同期間同用量的明細", "漏算必要加購"),
        ("loss", "拆解一次失誤的代價", "已核實的損失", "把推估當事實"),
        ("receipt", "公開實驗結果與分母", "可重查的彙總報表", "只挑表現最好的一天"),
        ("replacement", "實測哪幾步可以換掉", "逐步功能對照", "把部分取代講成全部"),
        ("failure_rate", "實測幾次，哪一步最常失敗", "同條件成功與失敗次數", "小樣本下定論"),
        ("step_count", "拆解完成一件事要幾步", "可重現的操作清單", "把關鍵步驟藏進剪接"),
    ],
    "pain_question": [
        ("repeat_work", "同一件事還要重做幾次？", "重複操作的畫面", "泛問效率"),
        ("missing_step", "最後確認時漏了哪一項？", "檢查清單與漏項", "製造不存在的風險"),
        ("handoff", "交接時誰在等誰？", "可匿名重現的流程", "怪罪個人"),
        ("diagnosis", "結果卡在哪一段？", "拆開前後兩段的指標", "把相關當原因"),
        ("choice", "遇到這個限制，該選哪個？", "兩個可行選項的代價", "假兩難"),
    ],
    "contrarian_truth": [
        ("counterexample", "為什麼這次常見建議失效？", "可核實的反例", "把特例當定律"),
        ("hidden_cost", "為什麼省了月費，總成本卻增加？", "被忽略的時間或費用", "誇大隱形成本"),
        ("wrong_fix", "為什麼修了表面問題還是卡住？", "錯誤修法與修正結果", "責怪讀者"),
        ("reversal", "老實說，哪個結果讓我改變做法", "前後決策與新證據", "只演反轉"),
        ("tradeoff", "為什麼我放棄看起來更好的選項？", "同條件利弊", "隱藏適用場景"),
        ("wrong_metric", "為什麼數字變漂亮，生意沒變好？", "同期間兩個指標", "混用不同母體"),
    ],
    "imperative_stop": [
        ("pause_check", "先別執行，確認這個欄位", "可見的風險欄位", "只有警告沒有解法"),
        ("irreversible", "先別按下不可逆操作", "確認畫面與安全替代", "誤稱無法復原"),
        ("duplicate", "別再重送，先查第一次的結果", "狀態查詢步驟", "未查證就鼓勵重試"),
        ("scope", "先別套用到全部對象", "適用範圍與例外", "沒有具體例外"),
    ],
}
FORMULAS = {row[0]: family for family, rows in CATALOG.items() for row in rows}
REEL = {
    "visual": ("result", "screen", "split", "motion", "scene", "diagram"),
    "spoken": ("question", "claim", "story", "warning", "instruction"),
    "overlay": ("number", "contrast", "label", "question", "outcome"),
    "payoff": ("early_demo", "late_demo", "early_receipt", "late_receipt", "steps", "live_edit"),
}
# Productive combinations name previously unseen structures without retaining captions or handles.
SHAPE = (("scene", "object", "number", "dialogue", "result"),
         ("contrast", "gap", "reversal", "sequence", "constraint"),
         ("demo", "chart", "receipt", "checklist", "story"))
RATES = {"hold": ("held3", "starts", "visual"),
         "finish": ("completed", "held3", "payoff"),
         "share": ("shares", "reach", "presentation")}
COUNTERS = {"starts", "held3", "completed", "reach"}
POINTS = {"scroll_stop_bite": 25, "reader_first_value": 25, "format_fit": 20,
          "conversion_mechanic": 15, "voice_hygiene": 15, "judge": 100}


class CreativeError(ValueError):
    """Safe, input-independent guidance for operators."""


def require(ok, message):
    if not ok:
        raise CreativeError(message)


def discovery(name):
    parts = name.split(".")
    return len(parts) == 4 and parts[0] == "probe" and all(
        term in allowed for term, allowed in zip(parts[1:], SHAPE))


def guide(families):
    return {family: [dict(formula=name, opener=line, evidence=proof, avoid=trap)
                     for name, line, proof, trap in CATALOG[family]] for family in families}


def validate_tags(row, platform):
    if "formula" in row:
        name = row["formula"]
        require(isinstance(name, str) and (discovery(name) or
                (name in FORMULAS and FORMULAS[name] == row.get("hook"))), "Formula and hook disagree")
    if row.keys() & REEL.keys():
        require(platform == "instagram" and all(row.get(k) in allowed for k, allowed in REEL.items()),
                "Supply all four Reel tags on Instagram only")


def validate_prediction(scores):
    require(isinstance(scores, dict) and POINTS.keys() - {"judge"} <= scores.keys() <= POINTS.keys(),
            "Supply the five original subscores and optional judge")
    for key, value in scores.items():
        require(type(value) in (float, int) and 0 <= value <= POINTS[key], "Invalid score")


def validate_counts(metrics, platform):
    if metrics.keys() & {"starts", "held3", "completed"}:
        require(platform == "instagram" and "starts" in metrics, "Reel observations require starts")
        require(metrics["starts"] >= metrics.get("held3", metrics["starts"]) >= metrics.get("completed", 0),
                "Check Reel counts for the same cohort")


def audit(groups):
    """One preselected cohort per distinct reference account, no cross-account view ranking."""
    require(isinstance(groups, list) and groups, "Supply one array per reference account")
    counts = defaultdict(Counter)
    used, top_n, bottom_n = 0, 0, 0
    for group in groups:
        require(isinstance(group, list), "Expected a list of comparable posts")
        for item in group:
            require(isinstance(item, dict) and item.keys() == {"views", "formula"}
                    and type(item["views"]) is int and 0 <= item["views"] <= 10**9
                    and isinstance(item["formula"], str)
                    and (item["formula"] == "unknown" or item["formula"] in FORMULAS or discovery(item["formula"])), "Invalid reference row")
        if len(group) < 6:
            continue
        rows = sorted(group, key=lambda x: x["views"])
        size = len(rows) // 3
        low, high = rows[size - 1]["views"], rows[-size]["views"]
        if low >= high or median(x["views"] for x in rows) == 0:
            continue
        # Keep ties together without putting middling posts on both sides.
        bottom = Counter(x["formula"] for x in rows if x["views"] <= low)
        top = Counter(x["formula"] for x in rows if x["views"] >= high)
        nt, nb = sum(top.values()), sum(bottom.values())
        used += 1
        top_n += nt
        bottom_n += nb
        for key in top.keys() | bottom.keys():
            counts[key].update(top=top[key], bottom=bottom[key],
                               wins=int(top[key]*nb > bottom[key]*nt),
                               losses=int(top[key]*nb < bottom[key]*nt))
    report = []
    for name, count in sorted(counts.items()):
        candidate = name != "unknown" and count["wins"] >= 2 and count["wins"] > count["losses"]
        report.append(dict(formula=name, **count, candidate=candidate,
                           newStructure=discovery(name)))
    return dict(cohorts=used, skipped=len(groups)-used, top=top_n, bottom=bottom_n,
                evidence=report, hypotheses=[r["formula"] for r in report if r["candidate"]])


def diagnostics(posts, policy):
    """Compare only to earlier mature Reels of the same format. Missing counters stay absent."""
    history = defaultdict(list)
    findings = []
    for row in posts:
        m = row[48]
        rates = {}
        action = None
        for name, (num, den, test) in RATES.items():
            if num not in m or m.get(den, 0) < max(1, policy["minPostViews"]):
                continue
            value = m[num] / m[den]
            prior = history[row["format"], name]
            ready = len(prior) >= policy["minTrials"] and len({d for d, _ in prior}) >= policy["minDays"]
            baseline = median(v for _, v in prior) if ready else None
            rates[name] = dict(rate=round(value, 4), n=len(prior), median=baseline)
            if action is None and baseline is not None and value < baseline:
                action = test
            prior.append((row["day"], value))
        if rates:
            findings.append(dict(at=row["at"], slot=row["slot"], rates=rates,
                                 test=None if m["negative"] else action))
    return findings[-5:]


def calibration(posts, reward):
    """Disjoint day pairs per dimension. Earlier and later pairs must agree before changing influence."""
    by_context = defaultdict(list)
    for row in posts:
        if "prediction" in row:
            by_context[row["format"], row["scenario"], row["persona"]].append(row)
    votes = defaultdict(list)
    for (fmt, _, _), rows in by_context.items():
        for key in POINTS:
            first = None
            for row in rows:
                if key not in row["prediction"]:
                    continue
                if first is None:
                    first = row
                    continue
                if row["day"] == first["day"]:
                    continue
                delta = row["prediction"][key] - first["prediction"][key]
                # Never compare measured conversions with missing attribution.
                if any((k in row[48]) != (k in first[48]) for k in
                       ("conversions", "activations", "dms", "saves", "shares")):
                    first = row
                    continue
                actual = reward(row) - reward(first)
                if actual and delta:
                    votes[fmt, key].append((row["day"], delta * actual > 0))
                first = None
    report = defaultdict(dict)
    for (fmt, key), pairs in votes.items():
        pairs.sort()
        # Avoid counting a busy day as several independent validations.
        daily = defaultdict(list)
        for day, hit in pairs:
            daily[day].append(hit)
        observations = [sum(hits)/len(hits) for hits in daily.values()]
        weight = 1.0
        if len(observations) >= 6:
            earlier, later = observations[-6:-3], observations[-3:]
            if max(sum(earlier), sum(later)) <= 1 and sum(earlier + later) <= 1:
                weight = 0.5
            elif min(sum(earlier), sum(later)) >= 2 and sum(earlier + later) >= 5:
                weight = 1.25
        report[fmt][key] = dict(pairs=len(pairs), days=len(daily), weight=weight,
                                accuracy=round(sum(hit for _, hit in pairs)/len(pairs), 3))
    return dict(report)


def score_pool(pool, weights, judged):
    """Use only survivors. Keep original penalties and store raw, never adjusted, forecasts."""
    require(isinstance(pool, list) and 1 <= len(pool) <= 6, "Expected one to six survivors")
    scored = []
    for index, item in enumerate(pool):
        require(item["passed_hard_gates"] is True and not item["hard_failures"], "Disqualified candidate")
        scores = dict(item["subscores"])
        if "tw_voice_hygiene" in scores:
            scores["voice_hygiene"] = scores.pop("tw_voice_hygiene")
        require("judge" not in scores, "Judge score must come from the blind round")
        if judged and len(pool) > 1:
            points = item["llmPoints"]
            require(type(points) in (float, int) and points % 0.5 == 0, "Missing or invalid blind judge points")
            scores["judge"] = round(100 * points / (len(pool) - 1), 2)
        validate_prediction(scores)
        total = item["total_score"]
        require(type(total) in (float, int) and 0 <= total <= 100, "Invalid raw total")
        adjusted = total
        for key, value in scores.items():
            weight = weights.get(key, {}).get("weight", 1)
            adjusted += (value / 10 * weight if key == "judge" else value * (weight - 1))
        scored.append(dict(index=index, hook=item["hook_family"], prediction=scores,
                           priority=round(adjusted, 3)))
    if judged and len(pool) > 1:
        require(sum(item["llmPoints"] for item in pool) == len(pool)*(len(pool)-1)/2,
                "Blind judge round incomplete")
    return sorted(scored, key=lambda item: -item["priority"])
