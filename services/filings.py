"""National filing events in Beijing. A service number is not a legal entity identifier."""
from collections import Counter
from pathlib import Path
import json, hashlib

PATH = Path(__file__).resolve().parents[1] / "data/filings.json"
DIGEST = "274efe5934fdd82cc3c0e41c979ab46d9d0ca0a925bfecc019d5f0bf75bd7066"
SOURCE = "https://www.cac.gov.cn/2024-04/02/c_1713729983803145.htm"


def filings(path=PATH):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("国家网信办附件索引校验失败")
    data = json.loads(raw)
    events = data["events"]
    if (data["source"] != SOURCE or len(data["annex"]) != 14
            or Counter(e[3] for e in events) != {"备案":325,"登记":246,"变更":1}
            or len({e[6] for e in events if e[3] != "变更"}) != 571):
        raise ValueError("服务编号或记录类型异常")
    return data


def select(data, kind="", year="", text=""):
    term = text.strip().lower()
    return [e for e in data["events"]
            if (not kind or kind == e[3]) and (not year or e[7][:4] == year)
            and term in " ".join(e[4:7]).lower()]


# Manually matched by attachment and serial. No fuzzy names or score threshold.
# Each tuple encodes a qualification, an event and the reviewed research segment.
LINKS = (
    (14,296,1,53,"小冰大模型","L2-01"),
    (14,374,6,366,"BR-LLM","L2-01"),
    (14,71,6,371,"水滴水守","L2-01"),
    (14,356,9,681,"惠智","L2-01"),
    (14,598,9,345,"北斗精灵AI助手","L3-04"),
    (3,530,12,957,"灵智慧行","L2-01"),
    (14,241,12,958,"问津","L2-01"),
    (1,1223,13,1067,"中移云智服","L2-01"),
    (1,821,13,1075,"爱学","L2-01"),
    (1,1731,14,1174,"枢极","L2-01"),
    (14,56,14,753,"得到大脑","L3-04"),
    (3,21,14,773,"超级懂","L3-04"),
)


# Jurisdiction-only SRDI batches corroborated by GB 32100-2015 registration division code.
# Each tuple encodes (batch, serial, annex, filing_serial, product_title, segment_code).
CORROBORATED_LINKS = (
    (8, 466, 13, 993, "智爱客", "L2-01"),
    (6, 262, 13, 1082, "嘉速玄策", "L2-01"),
    (7, 439, 7, 528, "中车斫轮", "L3-01"),
    (6, 98, 9, 375, "AI医疗助手", "L3-02"),
    (6, 95, 9, 364, "柠7", "L3-04"),
    (5, 135, 12, 961, "曜灵工业", "L3-01"),
    (6, 134, 1, 75, "Rubik魔方大模型", "L2-01"),
    (7, 95, 13, 1069, "Keepace ai", "L3-04"),
    (12, 46, 7, 538, "文曲星", "L2-01"),
    (12, 194, 6, 206, "AI教师助手", "L3-04"),
    (11, 123, 7, 464, "大羽安全应急", "L3-04"),
    (11, 68, 2, 144, "思想天璞模型", "L3-01"),
    (10, 36, 11, 510, "新氧医美", "L3-02"),
    (4, 203, 12, 914, "易诚融智", "L3-04"),
    (7, 437, 9, 626, "星光决策智能", "L2-01"),
    (7, 896, 14, 757, "微短剧智能审核平台", "L3-04"),
    (7, 292, 1, 48, "语鲸大模型", "L2-01"),
    (11, 147, 1, 49, "孟子GPT", "L2-01"),
    (12, 110, 14, 1193, "TEENIAI", "L3-04"),
    (4, 179, 1, 105, "UniDiffuser多模态大模型", "L2-01"),
    (7, 341, 14, 765, "ChatLibrary", "L3-04"),
    (11, 76, 6, 213, "站酷智画", "L3-04"),
    (12, 151, 12, 915, "灵鲸招考", "L3-04"),
    (12, 370, 7, 465, "星空教育", "L3-04"),
    (2, 290, 9, 682, "粉笔", "L3-04"),
    (7, 260, 1, 50, "CharacterGLM", "L2-01"),
    (12, 51, 6, 209, "AI行程助手", "L3-04"),
    (2, 295, 6, 212, "Kingsha智能客服", "L3-04"),
    (7, 266, 1, 20, "面壁露卡 LUCA", "L2-01"),
    (7, 844, 6, 207, "顶尖搜问", "L3-04"),
    (6, 54, 9, 388, "AiPPT", "L3-04"),
    (10, 208, 3, 228, "小哆睿问", "L2-01"),
    (10, 44, 12, 592, "快看AI对话", "L3-04"),
    (12, 251, 12, 598, "小黑盒智能客服", "L3-04"),
    (13, 115, 5, 154, "PerfXCloud", "L1-03"),
    (6, 616, 14, 733, "电能易购", "L3-04"),
    (8, 671, 6, 361, "玄黄", "L2-01"),
    (10, 198, 3, 223, "量星问", "L2-01"),
    (13, 2, 9, 376, "电子社保卡", "L3-04"),
)


def matched(roster_data, data):
    from services.db_service import checked
    from services.roster import area_group
    ledger = {(b,n):(name,code,dist) for b,n,name,code,dist,_ in roster_data["rows"]}
    result = []
    for b,n,annex,serial,title,segment in LINKS:
        meta = roster_data["batches"][b-1]
        name, code, dist = ledger[b,n]
        matching = [e for e in data["events"] if (e[0],e[2],e[4],e[5]) == (annex,serial,title,name)]
        if len(matching)!=1 or meta["area"]!="注册区域":
            raise ValueError("产品与认定主体关联错误")
        _,page,_,kind,_,_,no,date = matching[0]
        if kind not in ("备案","登记") or len([r for r in data["events"] if r[6]==no])!=1:
            raise ValueError("服务编号有变更或重复，暂停自动关联")
        source = data["annex"][annex-1]["url"] + "#page=" + str(page)
        note = (f"认定附件序号 {n}，原注册区域“{dist}”。国家网信办附件 {annex} 第 {page} 页"
                f"{kind}序号 {serial}，{date}，{no}。按{kind}类别暂归研究环节，"
                "不能推定自研基础模型、现有客户或当前运营状态。")
        result.append(dict(credit_code=checked(code), enterprise_name=name, district=area_group(dist),
            segment_code=segment, product=f"{title}（生成式 AI {'服务备案' if kind=='备案' else '应用登记'}）",
            period=f'{meta["day"]} 市经信局{meta["title"]}认定', source=meta["url"],
            extra=SOURCE, qualifications=["专精特新中小企业"], note=note, identity_basis="批次认定",
            proof_kind="产品与服务", proof_url=source, proof_locator=note))
    return result


def matched_corroborated(roster_data, data):
    """Match CAC filing events against jurisdiction-only SRDI batches corroborated by GB 32100."""
    from services.db_service import checked
    from services.roster import area_group, gb32100_district
    ledger = {(b,n):(name,code,dist) for b,n,name,code,dist,_ in roster_data["rows"]}
    result = []
    for b,n,annex,serial,title,segment in CORROBORATED_LINKS:
        meta = roster_data["batches"][b-1]
        name, code, dist = ledger[b,n]
        grouped = area_group(dist)
        matching = [e for e in data["events"] if (e[0],e[2],e[4],e[5]) == (annex,serial,title,name)]
        if len(matching)!=1 or meta["area"]!="所属区" or gb32100_district(code)!=grouped:
            raise ValueError("所属区与 GB 32100 登记区划或网信办备案主体不一致")
        _,page,_,kind,_,_,no,date = matching[0]
        if kind not in ("备案","登记") or len([r for r in data["events"] if r[6]==no])!=1:
            raise ValueError("服务编号有变更或重复，暂停自动关联")
        source = data["annex"][annex-1]["url"] + "#page=" + str(page)
        note = (f"认定附件序号 {n}，原表列所属区“{dist}”，与 GB 32100 登记区划码 {code[2:8]}（{grouped}）一致"
                f"（若后续跨区迁址需另核工商变更）。国家网信办附件 {annex} 第 {page} 页"
                f"{kind}序号 {serial}，{date}，{no}。按{kind}类别暂归研究环节，"
                "不能推定自研基础模型、现有客户或当前运营状态。")
        result.append(dict(credit_code=checked(code), enterprise_name=name, district=grouped,
            segment_code=segment, product=f"{title}（生成式 AI {'服务备案' if kind=='备案' else '应用登记'}）",
            period=f'{meta["day"]} 市经信局{meta["title"]}认定', source=meta["url"],
            extra=SOURCE, qualifications=["专精特新中小企业"], note=note, identity_basis="批次认定",
            proof_kind="产品与服务", proof_url=source, proof_locator=note))
    return result
