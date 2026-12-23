"""
北京市人工智能产业链优质中小企业画像与强链补链研究平台 (V5 · Streamlit)
完整覆盖题面全部基本功能、进阶探索与动态更新重算要求
"""

import os
import pandas as pd
import numpy as np
import streamlit as st
import plotly.graph_objects as go

from services.db_service import EnterpriseDBServiceV4, parse_rfc4180_csv, verify_gb32100_credit_code
from services.llm_tagger import SEGMENT_KEYWORDS
from services.analytics_engine import (
    TIER_ORDER,
    HIGH_TIERS,
    NON_SME_TIERS,
    filter_master_scope,
    compute_global_kpis_v4,
    evaluate_weak_links_blas_mc_v4,
    analyze_network_structural_holes_v4,
    evaluate_policy_pareto_frontier_v4,
)
from services.evidence import read_public, annotate, verify_public
from contextlib import closing


def write_change(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (ValueError, KeyError) as error:
        st.error(f"本次写入已撤销。{error}")
        st.stop()


st.set_page_config(
    page_title="北京市AI产业链企业画像研究平台 V5 | 研究原型",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

db = EnterpriseDBServiceV4()
st.title("北京人工智能产业链 · 企业画像")
mode = st.sidebar.radio("研究数据", ["公开披露", "模拟研究", "认定名录", "AI 服务索引"])
if mode == "AI 服务索引":
    from services.filings import filings, select
    try:
        archive = filings()
    except (OSError, ValueError) as error:
        st.error(f"服务索引校验失败，已停止展示。{error}")
        st.stop()
    st.subheader("北京属地生成式 AI 服务")
    st.markdown(f"[国家网信办公告及 14 份附件]({archive['source']})　截至 2026 年 10 月 31 日")
    st.caption("325 条服务备案、246 条应用或功能登记，另有 1 条变更。单位包括企业、院校等。"
               "属地不等于注册地，登记不代表自研模型。编号可追踪同一服务的变更。")
    a, b = st.columns(2)
    kind = a.selectbox("事项类别", ["全部", "备案", "登记", "变更"])
    year = b.selectbox("事项年份", ["全部", "2026", "2025", "2024", "2023"])
    term = st.text_input("检索服务、单位或备案登记编号")
    events = select(archive, "" if kind == "全部" else kind, "" if year == "全部" else year, term)
    ids = len({e[6] for e in events})
    st.markdown(f"**{ids} 个服务编号**　{len(events)} 条记录　{len({r[5] for r in events})} 种单位署名")
    if events:
        out = pd.DataFrame([[kind, name, org, no, date, f"附件 {b} 第 {p} 页 序号 {i}",
                          archive["annex"][b-1]["url"]+f"#page={p}"] for b,p,i,kind,name,org,no,date in events],
                          columns=["事项","服务或应用","原表单位","编号","日期","定位","附件原文"])
        st.dataframe(out, hide_index=True, column_config={"附件原文": st.column_config.LinkColumn(display_text="原表")})
        st.download_button("导出服务检索结果",out.to_csv(index=False).encode("utf-8-sig"),"北京AI服务索引.csv")
    else:
        st.info("没有匹配记录，请减少筛选条件。")
    st.stop()

if mode == "认定名录":
    from services.roster import roster, area_group, has_profile

    with closing(db._connect()) as c:
        try:
            catalog = roster(verify_public(read_public(c)))
        except (ValueError, OSError) as error:
            st.error(f"名录校验失败，已停止展示。{error}")
            st.stop()
    st.subheader("北京市专精特新中小企业历次认定名录")
    st.caption("14 份公告，9,915 条记录，按信用代码去重 9,881 家。包含多个行业，不表示目前有效或具有 AI 业务。")
    batches = catalog["batches"]
    with st.expander("批次来源与统计口径"):
        st.write("区域筛选合并区名简称。表内保留原文，所属区不能用作注册地。同码异名需复核，不自动挂接研究档案。")
        for batch in batches:
            st.markdown(f"[{batch['title']} · {batch['day']} · {batch['area']} · {batch['count']} 条]({batch['url']})")
        st.caption("2023 年第四季度序号 127 和 2022 年第四季度序号 189 去除文本前缀单引号后通过校验。")
    a, b, d = st.columns(3)
    all_rows = catalog["rows"]
    group = a.selectbox("公告批次", ["全部"] + [batch["title"] for batch in batches])
    area = b.selectbox("公告区域", ["全部"] + sorted({area_group(r[4]) for r in all_rows}))
    kind = d.selectbox("AI 档案依据", ["全部"] + sorted({r[5] for r in all_rows}))
    keyword = st.text_input("检索名录企业名称或信用代码").strip().lower()
    matches = [[batches[i-1]["title"], n, name, code, batches[i-1]["area"],
                dist, status, batches[i-1]["url"]]
               for i, n, name, code, dist, status in all_rows
               if group in ("全部", batches[i-1]["title"]) and area in ("全部", area_group(dist))
               and kind in ("全部", status) and keyword in f"{name} {code}".lower()]
    companies = len({r[3] for r in matches})
    linked = len({r[3] for r in matches if has_profile(r[6])})
    st.markdown(f"**匹配 {companies:,} 家**　{len(matches):,} 条认定记录　已有公开档案 {linked} 家")
    if matches:
        directory = pd.DataFrame(matches, columns=["批次", "序号", "企业名称", "信用代码", "区域口径", "公告区域", "AI 关联依据", "公告"])
        st.dataframe(directory, hide_index=True, column_config={"公告": st.column_config.LinkColumn(display_text="原文")})
        st.download_button("导出名录筛选结果", directory.to_csv(index=False).encode("utf-8-sig"), "认定名录.csv")
    else:
        st.info("未找到企业，请减少筛选条件。")
    st.stop()
if mode == "公开披露":
    with closing(db._connect()) as c:
        try:
            from services.source_notes import source_notes
            source = verify_public(read_public(c))
            notes = source_notes(source)
        except ValueError as error:
            st.error(f"已暂停公开样本展示，请核对来源清单。{error}")
            st.stop()
    st.caption("左侧「认定名录」可查 9,881 家跨行业企业，「AI 服务索引」可查 571 个北京属地服务编号。三类记录有交集，不能相加。")
    st.caption("记录企业定期报告或正式认定批次。请按来源时点理解资质，产业环节为研究标注。")
    a, b, d = st.columns(3)
    dist = a.selectbox("登记区域", ["全部"] + sorted({r["district"] for r in source}))
    tier = b.selectbox("披露身份", ["全部"] + TIER_ORDER[:4])
    seg = d.selectbox(
        "产业环节",
        ["全部"] + list(SEGMENT_KEYWORDS),
        format_func=lambda x: SEGMENT_KEYWORDS[x]["name"] if x != "全部" else x,
    )
    from services.evidence import IDENTITY_BASES, PROOF_KINDS
    from services.public_sixdim import AREA_BASES, area_basis, public_sixdim

    sixdim_map = public_sixdim(source)
    left, mid, right = st.columns(3)
    origin = left.selectbox("身份来源", ["全部", *IDENTITY_BASES], key="proof_origin")
    basis = mid.selectbox("区划口径", ["全部", *AREA_BASES], key="area_basis_filter")
    proof = right.selectbox("AI 关联依据", ["全部", *PROOF_KINDS], key="proof_kind")
    st.caption("产品与服务按来源披露记录。专利申请只说明研发方向，业务关联仅支持企业层面判断。所属区双印证企业需另核跨区迁址变更。")
    kw = st.text_input("检索企业、产品、标签或代码")
    rows = [
        r
        for r in source
        if dist in ("全部", r["district"])
        and origin in ("全部", r["identity_basis"])
        and basis in ("全部", area_basis(r))
        and proof in ("全部", r["proof_kind"])
        and (tier == "全部" or tier in r["qualifications"])
        and seg in ("全部", r["segment_code"])
        and kw.lower()
        in " ".join(str(r[k]) for k in ("enterprise_name", "product", "tags", "credit_code")).lower()
    ]
    if rows:
        public_df = pd.DataFrame(rows)
        public_df["qualifications"] = public_df.qualifications.map("；".join)
        public_df["区划口径"] = [area_basis(r) for r in rows]
        public_df["上市代码"] = [sixdim_map.get(r["credit_code"], {}).get("stock_code", "") for r in rows]
        public_df["年报营收(亿)"] = [sixdim_map.get(r["credit_code"], {}).get("revenue_yi", None) for r in rows]
        public_df["tags"] = public_df.tags.map(
            lambda v: "'" + v if v.strip().startswith(("=", "+", "-", "@")) else v
        )
        st.download_button(
            "导出当前披露记录", public_df.to_csv(index=False).encode("utf-8-sig"), "公开披露样本.csv"
        )
    related = sum(len(r["qualifications"]) for r in rows)
    hits = f"匹配所选身份 {len(rows)} 条 · " if tier != "全部" else ""
    st.subheader(f"{len(rows)} 家企业 · {hits}全部关联身份 {related} 条")
    for box, vals in zip(
        st.columns(3),
        (
            [r["district"] for r in rows],
            [SEGMENT_KEYWORDS[r["segment_code"]]["name"] for r in rows],
            [q for r in rows for q in r["qualifications"]],
        ),
    ):
        if vals:
            box.bar_chart(pd.Series(vals).value_counts().rename("数量"), height=200)
    from services.public_research import public_structure, partnerships
    structure = public_structure(rows)
    pairs = partnerships(source, rows)
    st.caption(f"当前样本中 {structure['direct']} 家有产品或服务资料，覆盖 {structure['districts']} 个统计区域、"
               f"{structure['segments']} 个环节。经开区单列。历史材料不代表仍有效。")
    if rows:
        study = st.radio("研究工具", ["逐户查证", "样本集聚", "公开合作", "六维实证", "360°画像", "动态推送"], horizontal=True)
        if study == "样本集聚":
            st.write("区位商 LQ = 该区某环节占比 ÷ 当前样本中该环节占比。只描述所选样本，无法估计全市份额。")
            st.caption("多区、多环节下，区域与环节各至少 5 家、交叉至少 3 家且 LQ ≥ 1.25 才列出。"
                       "移除任意 1 家后的最低 LQ 用于提示敏感性，未重新应用样本数门槛。")
            if structure["poles"]:
                display = pd.DataFrame([{"区域":v["district"],"环节":SEGMENT_KEYWORDS[v["segment"]]["name"],
                             "区内占比":f'{v["joint"]}/{v["district_n"]}',
                             "样本占比":f'{v["segment_n"]}/{len(rows)}',"LQ":round(v["lq"],3),
                             "移除单户最低 LQ":round(v["floor"],3)} for v in structure["poles"]])
                st.dataframe(display,hide_index=True)
                st.download_button("导出当前集聚提示",display.to_csv(index=False).encode("utf-8-sig"),"样本集聚.csv")
            else:
                st.info("当前范围无法形成有效比较，或没有满足人数和区位商门槛的组合。")
            if structure["concentration"]:
                st.caption("区域集中度 HHI 为该环节企业在各区域所占比例的平方和。小样本容易出现高值。")
                st.dataframe(pd.DataFrame([{"环节":SEGMENT_KEYWORDS[v["segment"]]["name"],"样本数":v["count"],
                               "区域 HHI":round(v["hhi"],4),"提示":"不足 5 家" if v["count"]<5 else ""}
                               for v in structure["concentration"]]), hide_index=True)
        elif study == "公开合作":
            st.caption("只展示双方都在筛选范围内的公开事项。合作不等于交易，两条记录不代表三方合作。")
            if not pairs:
                st.info("未匹配双方均在当前范围的已核合作。请放宽筛选。")
            for event in pairs:
                st.markdown(f'**{event["left_name"]}　·　{event["right_name"]}**')
                st.write(event["detail"])
                st.markdown(f'[{event["date"]}　{event["category"]}　查看原文]({event["source"]})')
        elif study == "六维实证":
            st.caption("按题面六类参考维度归集上市/挂牌与标杆企业公开披露。未披露营收或研发占比保持 NULL，严禁推造。")
            scoped_six = [sixdim_map[r["credit_code"]] for r in rows if r["credit_code"] in sixdim_map]
            if scoped_six:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "企业名称": x["enterprise_name"],
                            "证券代码": x["stock_code"],
                            "报告期": x["report_period"],
                            "年报营收(亿)": "未披露 (NULL)" if x["revenue_yi"] is None else f'{x["revenue_yi"]:.2f}',
                            "研发投入(万)": "未披露" if x["rd_expense_wan"] is None else f'{x["rd_expense_wan"]:.2f}',
                            "研发占比(%)": "未披露" if x["rd_ratio_pct"] is None else f'{x["rd_ratio_pct"]:.2f}%',
                            "发明专利": "未披露" if x["invention_patents"] is None else x["invention_patents"],
                            "资质与人才要点": f'{x["qual_detail"]} ｜ {x["talent_note"]}',
                        }
                        for x in scoped_six
                    ]),
                    hide_index=True,
                )
            else:
                st.info("当前筛选范围内无已归集的六维实证档案，请放宽筛选查看全部 16 家样本。")
        elif study == "360°画像":
            from services.filings import filings as load_filings
            from services.research_recommender import build_enterprise_360
            from services.roster import roster as load_roster

            fb_list = st.session_state.setdefault("pub_feedback", [])
            pick_map = {r["credit_code"]: r for r in rows}
            sel_cc = st.selectbox(
                "选择企业查看一企一档 360° 全景画像",
                list(pick_map),
                format_func=lambda c: f"{pick_map[c]['enterprise_name']}（{pick_map[c]['district']} · {SEGMENT_KEYWORDS[pick_map[c]['segment_code']]['name']}）",
                key="profile360_sel",
            )
            c_act1, c_act2 = st.columns([1, 4])
            if c_act1.button("⭐ 关注并更新动态权重", key="star360_" + sel_cc):
                fb_list.append({"credit_code": sel_cc, "action": "star", "tags": pick_map[sel_cc].get("tags", "")})
                st.success(f"已记录对 {pick_map[sel_cc]['enterprise_name']} 的关注反馈，切换「动态推送」可查看实时调权结果。")
            if not fb_list or fb_list[-1].get("credit_code") != sel_cc:
                fb_list.append({"credit_code": sel_cc, "action": "view", "tags": pick_map[sel_cc].get("tags", "")})
            prof = build_enterprise_360(
                sel_cc, source, sixdim_map, partnerships(source, source),
                load_roster(source), load_filings(), notes,
            )
            st.markdown(f"### {prof['enterprise_name']}（`{prof['credit_code']}`）")
            st.caption(
                f"区域：{prof['district']}（{prof['area_basis']}） ｜ 产业链：{prof['chain_layer']} · {prof['segment_name']} ｜ "
                f"样本内同环节 {prof['peer_context']['same_segment']} 家、同区 {prof['peer_context']['same_district']} 家"
            )
            st.write(f"**主导产品**：{prof['product']}　｜　**披露身份**：{' / '.join(prof['qualifications'])}　｜　**证据强度**：{prof['proof_kind']}")
            if prof["sixdim"]:
                sx = prof["sixdim"]
                st.markdown(
                    f"**六维实证档案（{sx['report_period']}）**：① 资质：{sx['qual_detail']}；② 登记：{sx['listing_status']}（{sx['stock_code']}，成立 {sx['founded_date']}）；"
                    f"③ 创新：高企 {sx['high_tech_status']} / 专利 {sx['invention_patents'] if sx['invention_patents'] is not None else '未披露'} / 研发投入 {sx['rd_expense_wan'] if sx['rd_expense_wan'] is not None else '未披露'} 万元；"
                    f"④ 成长：年报营收 {sx['revenue_yi'] if sx['revenue_yi'] is not None else '未公开披露(NULL)'} 亿元 / {sx['financing_round']}；"
                    f"⑤ 人才：研发占比 {sx['rd_ratio_pct'] if sx['rd_ratio_pct'] is not None else '未披露'}%（{sx['talent_note']}）；⑥ 产业链：{sx['chain_role_note']}"
                )
            else:
                st.info("该企业尚未归集年报/招股书六维量化指标，营收与研发占比严格保持未公开披露（NULL）。")
            if prof["roster_history"]:
                st.markdown("**认定名录历次记录（14 批次检索）**")
                st.dataframe(pd.DataFrame(prof["roster_history"])[["title", "day", "serial", "area_type", "area", "status"]], hide_index=True)
            if prof["filing_events"]:
                st.markdown("**国家网信办生成式 AI 服务备案/登记记录**")
                st.dataframe(pd.DataFrame(prof["filing_events"])[["kind", "product", "service_no", "date", "annex", "page"]], hide_index=True)
            if prof["partnerships"]:
                st.markdown("**已核产业链实名合作**")
                for p_ev in prof["partnerships"]:
                    st.markdown(f"- **{p_ev['partner_name']}**（{p_ev['date']} · {p_ev['category']}）：{p_ev['detail']} [原文]({p_ev['source']})")
        elif study == "动态推送":
            from services.research_recommender import compute_dynamic_recommendations
            from services.roster import roster as load_roster

            fb_list = st.session_state.setdefault("pub_feedback", [])
            boosts = st.session_state.setdefault("pub_boost_terms", [])
            bc1, bc2, bc3 = st.columns([4, 1.5, 1.5])
            new_kw = bc1.text_input("手动加权关注词（如：算力、芯片、机器人）", key="boost_kw_input")
            if bc2.button("加入关注词", key="boost_kw_add") and new_kw.strip():
                if new_kw.strip() not in boosts:
                    boosts.append(new_kw.strip())
            if bc3.button("清空反馈重置", key="boost_kw_reset"):
                fb_list.clear()
                boosts.clear()
                st.rerun()
            rec = compute_dynamic_recommendations(
                fb_list, source, load_roster(source), sixdim_map, partnerships(source, source), boost_terms=boosts
            )
            st.caption(
                f"已采集研究员反馈 {rec['feedback_count']} 次（查看×1.0 / 关注×2.5 / 标注×3.0，指数衰减 γ=0.85）；"
                "未来沉淀多期季度面板后可平滑接入 Attention-LSTM 预测梯队晋级与风险预警。"
            )
            if rec["keyword_weights"]:
                st.markdown("**当前动态关键词权重**：" + "　".join(f"`{k}`({w:.2f})" for k, w in rec["keyword_weights"][:10]))
            st.markdown("#### 一、公开库高相关动态推送（224 家未查看样本）")
            if rec["public_recs"]:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "推荐分": x["score"], "企业名称": x["enterprise_name"], "区域": x["district"],
                            "产业链环节": x["segment_name"], "主导产品": x["product"],
                            "白盒推荐理由": " ｜ ".join(x["reasons"]),
                        }
                        for x in rec["public_recs"]
                    ]),
                    hide_index=True,
                )
            else:
                st.info("暂无未查看推荐项，可清空反馈或浏览其他企业。")
            st.markdown("#### 二、认定名录待核线索推送（来自 9,881 家跨行业名录 · 严格隔离未入公开库）")
            if rec["pending_recs"]:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "线索分": x["score"], "企业名称": x["enterprise_name"], "区域": x["district"],
                            "认定批次": f"{x['batch_title']} #{x['serial']}", "白盒线索说明": " ｜ ".join(x["reasons"]),
                        }
                        for x in rec["pending_recs"]
                    ]),
                    hide_index=True,
                )
            else:
                st.info("请先在「360°画像」点击关注企业或手动输入关注词，即可从 9,881 家待核名录生成高相关待核线索。")
    if rows:
        by_code = {r["credit_code"]: r for r in rows}
        select, edit, tags, commit = st.columns([4, 3, 3, 1.5])
        cc = select.selectbox("选择企业编辑标注", list(by_code),
                              format_func=lambda code: by_code[code]["enterprise_name"])
        focus = by_code[cc]
        seg_new = edit.selectbox("研究环节", list(SEGMENT_KEYWORDS),
                                 index=list(SEGMENT_KEYWORDS).index(focus["segment_code"]),
                                 format_func=lambda x: SEGMENT_KEYWORDS[x]["name"], key=cc+"s")
        tags_new = tags.text_input("研究标签", focus["tags"], key=cc+"t")
        commit.write(" ")
        if commit.button("保存标注", key=cc+"b"):
            annotate(db, cc, tags_new.strip(), seg_new)
            st.session_state.setdefault("pub_feedback", []).append(
                {"credit_code": cc, "action": "annotate", "tags": tags_new.strip()}
            )
            st.session_state["public_saved"] = focus["enterprise_name"]
            st.rerun()
    if "public_saved" in st.session_state:
        st.success(st.session_state.pop("public_saved") + " 的研究标注已保存。")
    for r in rows:
        code = r["credit_code"]
        sx = sixdim_map.get(code)
        tag_six = " · 六维实证" if sx else ""
        label = f'{r["enterprise_name"]} · {r["product"]} · {r["proof_kind"]}{tag_six}'
        with st.expander(label, expanded=len(rows)==1):
            lines = ["　·　".join([code, r["district"], area_basis(r), r["period"], " / ".join(r["qualifications"])]),
                     SEGMENT_KEYWORDS[r["segment_code"]]["name"] + "　·　" + r["identity_basis"] + "　·　" + r["note"]]
            if sx:
                rev_txt = "未公开披露 (NULL)" if sx["revenue_yi"] is None else f'{sx["revenue_yi"]:.2f} 亿元'
                rd_txt = "未公开披露" if sx["rd_expense_wan"] is None else f'{sx["rd_expense_wan"]:.2f} 万元'
                ratio_txt = "未公开披露" if sx["rd_ratio_pct"] is None else f'{sx["rd_ratio_pct"]:.2f}%'
                pat_txt = "未公开披露" if sx["invention_patents"] is None else f'{sx["invention_patents"]} 项'
                lines.append(
                    f'**六维实证（{sx["report_period"]}）**　① 资质：{sx["qual_detail"]} ｜ ② 登记：{sx["listing_status"]}（{sx["stock_code"]}，成立 {sx["founded_date"]}）'
                    f' ｜ ③ 创新：高企 {sx["high_tech_status"]} / 发明专利 {pat_txt} / 研发投入 {rd_txt}'
                    f' ｜ ④ 成长：年报营收 {rev_txt} / {sx["financing_round"]}'
                    f' ｜ ⑤ 人才：研发占比 {ratio_txt}（{sx["talent_note"]}）'
                    f' ｜ ⑥ 产业链：{sx["chain_role_note"]}　[来源]({sx["source_url"]})'
                )
            if event := notes.get(code):
                lines.append(f'独立补充材料（不计入原产品核验）　{event["detail"]} [{event["title"]}]({event["url"]})')
            if r["proof_locator"] != r["note"]:
                lines.append(r["proof_kind"]+"　·　"+r["proof_locator"])
            links = [("source","身份依据"),("registration","登记信息"),("extra","补充依据")]
            if r["proof_url"] not in (r["source"], r["registration"], r["extra"]):
                links.append(("proof_url","AI 关联依据"))
            lines.append("　".join(f"[{title}]({r[k]})" for k,title in links if r[k]))
            st.markdown("  \n".join(lines))
            if r["tags"]:
                st.text("研究标签　" + r["tags"])
    if not rows:
        st.info("当前筛选无记录，请放宽条件。")
    st.stop()
st.caption("模拟研究 · 原稿数据仅供方法演示，资质及上下游关系未经逐条核实。")
tables = db.load_all_tables()
master_all = tables["master_view"]

# ==================== 侧边栏：双口径切换、全局过滤、动态样本与专报导出 ====================
with st.sidebar:
    st.markdown("### 🧭 智库双口径与数据治理中心")
    pure_sme = st.toggle("按中小企业标签筛选（排除龙头和冠军）", value=False)
    sel_dists = st.multiselect(
        "全局行政区/经开区过滤", options=sorted(master_all["district"].unique()), default=[]
    )
    sel_layers = st.multiselect(
        "全局产业链层级过滤", options=["基础支撑层", "关键技术层", "行业应用层"], default=[]
    )

    st.divider()
    report_slot = st.container()
    c_sb1, c_sb2 = st.columns(2)
    if c_sb1.button("⚡ 载入新批次样本", use_container_width=True):
        demo_p = os.path.join(os.path.dirname(__file__), "data", "增量导入演示样例_2026新批次公示企业.csv")
        with open(demo_p, "r", encoding="utf-8-sig") as f:
            recs, _ = parse_rfc4180_csv(f.read())
        res = write_change(db.upsert_batch_records, recs)
        st.session_state["flash_msg"] = (
            f"动态Upsert成功：新增 {res['inserted']} 家，更新 {res['updated']} 家，跳过关系 {res['skipped_edges']} 条，触发低置信度待复核 {len(res['low_confidence_reviews'])} 条！"
        )
        st.rerun()
    if c_sb2.button("重置模拟库", disabled=not st.checkbox("确认重置模拟修改")):
        db.reset_to_baseline()
        st.session_state["flash_msg"] = "已恢复至 模拟基准。"
        st.rerun()

    if "flash_msg" in st.session_state:
        st.info(st.session_state.pop("flash_msg"))

kpis = compute_global_kpis_v4(
    tables, pure_sme_only=pure_sme, districts=sel_dists or None, layers=sel_layers or None
)
master_scoped = filter_master_scope(
    tables, pure_sme_only=pure_sme, districts=sel_dists or None, layers=sel_layers or None
)

if master_scoped.empty:
    st.info("当前筛选无样本，请调整左侧区域或层级。")
    st.stop()
from services.analytics_engine import scope_tables

tables = scope_tables(tables, pure_sme, sel_dists, sel_layers)
master_all = master_scoped
k_cols = st.columns(6)
k_cols[0].metric(
    "当前口径在库企业", f"{kpis['total_enterprises']} 家", f"覆盖北京 {kpis['total_districts']} 个区"
)
k_cols[1].metric("梯度资质认定记录", f"{kpis['total_qualifications']} 条", "历史身份按记录累计")
k_cols[2].metric(
    "小巨人 + 单项冠军",
    f"{kpis['little_giant_and_champions']} 家",
    f"高阶主体占 {kpis['high_tier_ratio_pct']}%",
)
k_cols[3].metric(
    "发明专利储备汇总",
    f"{kpis['total_invention_patents']:,} 项",
    f"均值{kpis['mean_patents']} / 中位{kpis['median_patents']}项",
)
k_cols[4].metric(
    "平均研发人员占比", f"{kpis['avg_rd_ratio_pct']}%", f"海淀集聚占 {kpis['haidian_ratio_pct']}%"
)
k_cols[5].metric("上下游模拟关联边", f"{kpis['total_supply_edges']} 条", "GB32100双端校验锚定")

if st.checkbox("查看与基准相比的逐户变化"):
    from services.analytics_engine import changes
    import sqlite3

    with closing(sqlite3.connect("file:" + str(db.backup_path) + "?mode=ro", uri=True)) as base:
        prior = pd.read_sql_query(
            """SELECT e.credit_code,e.short_name,e.highest_tier,e.is_sme,e.district,e.custom_tags,
            c.segment_code,c.chain_layer,c.core_product,c.review_status,m.invention_patents,m.rd_personnel_ratio_pct
            FROM dim_enterprise e JOIN rel_enterprise_chain c USING(credit_code)
            JOIN fact_enterprise_metrics m USING(credit_code) WHERE c.role_type='主环节'""",
            base,
        )
    prev = filter_master_scope({"master_view": prior}, pure_sme, sel_dists, sel_layers)
    diff = changes(prev, master_scoped)
    st.caption(
        f"相同筛选下 {len(prev)} → {len(master_scoped)} 家。共 {diff['信用代码'].nunique()} 家发生变动。"
    )
    st.dataframe(diff, hide_index=True, use_container_width=True)
pages = ["分布与集聚", "薄弱环节", "重点对比", "政策模拟", "配套网络", "企业管理"]
page = st.radio("研究视图", pages, horizontal=True, label_visibility="collapsed")
for key, default in {
    "weights": None,
    "policy": dict(pol_unicorn_fasttrack=True),
    "sources": ["91110108MA0044ED5J", "91110108799022234R"],
}.items():
    st.session_state.setdefault(key, default)
# ==================== Tab 1: 区域分布、环节分布、类型分布、桑基流向、区位熵LQ与空间HHI ====================
if page == pages[0]:
    from distribution_view import render_distribution

    render_distribution(tables)

# ==================== Tab 2: 薄弱环节五维动态权重 + 1000次蒙特卡洛稳健性 ====================
if page == pages[1]:
    st.caption("仅对有样本的环节排序。缺失的数值按零作保守情景。区间表示权重敏感性，不代表真实风险概率。")
    st.subheader("产业链薄弱环节研判与 1,000 次权重扰动检验")
    wc = st.columns(6)
    ss = st.session_state
    if "_entropy" not in ss:
        ss["_entropy"] = ss.weights is None
    use_ent_w = wc[5].checkbox("采用五维熵权客观基准", key="_entropy")
    raw = {}
    for i, (axis, title, initial) in enumerate([
        ("S_scale", "规模度权重 w1", 0.22),
        ("H_high_tier", "高阶密度权重 w2", 0.23),
        ("I_innovation", "稳健创新权重 w3", 0.26),
        ("C_capital", "政采研发权重 w4", 0.20),
        ("T_topology", "拓扑耦合权重 w5", 0.09),
    ]):
        key = "_weight_" + axis
        if key not in ss:
            ss[key] = ss.get("manual_weights", {}).get(axis, initial)
        raw[axis] = wc[i].slider(title, 0.05, 0.55, step=0.01, key=key, disabled=use_ent_w)
    ss.manual_weights = raw
    cw = None if use_ent_w else raw
    st.session_state.weights = cw
    weak_df, w_used = evaluate_weak_links_blas_mc_v4(
        tables, pure_sme_only=pure_sme, custom_weights=cw, mc_trials=1000
    )

    st.caption("实际归一化权重（w1 至 w5）  " + " · ".join(f"{x:.1%}" for x in w_used.values()))
    mc1, mc2 = st.columns([1.15, 1.05])
    with mc1:
        fig_mc = go.Figure()
        fig_mc.add_trace(
            go.Bar(
                x=weak_df["segment_name"],
                y=weak_df["vulnerability_score"],
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=weak_df["ci90_high"] - weak_df["vulnerability_score"],
                    arrayminus=weak_df["vulnerability_score"] - weak_df["ci90_low"],
                ),
                name="五维薄弱风险分(含权重扰动区间)",
                marker_color="#1B365D",
            )
        )
        fig_mc.add_trace(
            go.Scatter(
                x=weak_df["segment_name"],
                y=weak_df["mc_top3_prob_pct"],
                mode="lines+markers",
                name="Top-3相对薄弱上榜率(%)",
                line=dict(color="#DC2626", width=2.5),
            )
        )
        fig_mc.update_layout(
            height=400, margin=dict(l=10, r=10, t=25, b=10), legend=dict(orientation="h", y=1.12)
        )
        st.plotly_chart(fig_mc, use_container_width=True)
    with mc2:
        # Match the offline radius rule so a zero median still has a visible marker.
        patents = weak_df["median_patents"]
        fig_q = go.Figure(go.Scatter(
            x=weak_df["S_scale"].tolist(), y=weak_df["H_high_tier"].tolist(),
            text=weak_df["segment_name"].tolist(), mode="markers+text",
            customdata=patents.tolist(),
            marker=dict(size=(14 + 1.6 * np.sqrt(patents)).clip(16, 42).tolist(),
                        color=weak_df["vulnerability_score"].tolist(),
                        colorscale="RdYlBu_r", cmin=0, cmax=100, showscale=True,
                        colorbar=dict(title="薄弱分")),
            hovertemplate="%{text}<br>规模 %{x:.3f} · 高阶密度 %{y:.3f}"
                          "<br>专利中位数 %{customdata} · 薄弱分 %{marker.color}<extra></extra>",
        ))
        fig_q.update_layout(title="规模与高阶密度（气泡大小反映专利中位数）",
                            xaxis_title="规模度", yaxis_title="高阶密度")
        fig_q.add_hline(y=0.45, line_dash="dash", line_color="#94A3B8")
        fig_q.add_vline(x=0.45, line_dash="dash", line_color="#94A3B8")
        fig_q.update_traces(textposition="top center")
        fig_q.update_layout(height=400, margin=dict(l=10, r=10, t=35, b=10))
        st.plotly_chart(fig_q, use_container_width=True)

    st.dataframe(
        weak_df[
            [
                "vuln_rank",
                "segment_code",
                "chain_layer",
                "segment_name",
                "main_count",
                "high_tier_count",
                "median_patents",
                "local_coupling_pct",
                "vulnerability_score",
                "ci90_low",
                "ci90_high",
                "mc_top3_prob_pct",
                "diagnosis_tag",
                "policy_suggestion",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

# ==================== Tab 3: 重点企业识别与同赛道多企业 6 维雷达 PK 台 ====================
if page == pages[2]:
    st.caption("研究评分用于横向比较，缺失值按零作保守情景。")
    st.subheader("同赛道重点企业 6 维能力雷达同屏对标台 (支持任选 2～4 家企业并排 PK)")
    preset_map = {
        "国产AI算力芯片四强": ["寒武纪", "摩尔线程", "昆仑芯", "清微智能"],
        "基座大模型四独角兽": ["智谱华章", "月之暗面", "百川智能", "面壁智能"],
        "AI框架与推理引擎四锐": ["第四范式", "潞晨科技", "硅基流动", "趋境科技"],
        "具身智能与人形机器人四先锋": ["石头科技", "云迹科技", "银河通用", "星动纪元"],
    }
    from services.analytics_engine import comparison_codes, comparison_labels

    # Streamlit deletes hidden widget keys. Keep choices in separate session state.
    ss = st.session_state
    presets = list(preset_map)
    previous = ss.get("compare_preset", presets[0])
    if "_compare_group" not in ss:
        ss["_compare_group"] = previous
    p_choice = st.radio("快捷加载同赛道重点企业组", options=presets,
                        key="_compare_group", horizontal=True)
    labels = comparison_labels(dict(zip(master_scoped.credit_code, master_scoped.short_name)))
    valid = comparison_codes(master_scoped, preset_map[p_choice])
    if len(valid) < len(preset_map[p_choice]):
        st.info("部分预设企业不在当前范围或简称重名，请按信用代码手动选择。")
    if p_choice != previous or "_compare_seats" not in ss:
        ss["_compare_seats"] = valid if p_choice != previous else ss.get("compare_seats", valid)
    visible = comparison_codes(master_scoped, [], ss["_compare_seats"])
    if ss["_compare_seats"] != visible:
        ss["_compare_seats"] = visible
    picked_pk = st.multiselect(
        "自定义选择对标企业（最多 4 家）", options=list(labels), key="_compare_seats",
        max_selections=4, format_func=labels.__getitem__,
    )
    ss.compare_preset = p_choice
    ss.compare_seats = list(picked_pk)
    if not picked_pk:
        st.info("当前没有对比企业。请按信用代码选择，或切换预设组。")
    if picked_pk:
        codes = comparison_codes(master_scoped, [], picked_pk)
        sub_pk = master_scoped.set_index("credit_code", drop=False).loc[codes].copy()
        from services.analytics_engine import missing_radar_axes
        sub_pk["待核维度"] = sub_pk.apply(lambda r: "、".join(missing_radar_axes(r)) or "无", axis=1)
        if sub_pk["待核维度"].ne("无").any():
            st.warning("含待核维度，雷达中的零填充仅用于情景比较，原始表中的空值不代表零。")
        pk_c1, pk_c2 = st.columns([1.0, 1.35])
        with pk_c1:
            fig_rad = go.Figure()
            theta_cats = [
                "梯度资质能级",
                "专利与标准",
                "软著与注册商标",
                "研发人才密度",
                "政采市场活跃",
                "科技奖项背书",
            ]
            for _, r in sub_pk.iterrows():
                from services.analytics_engine import radar_scores

                vals = radar_scores(r)
                fig_rad.add_trace(
                    go.Scatterpolar(
                        r=vals + [vals[0]],
                        theta=theta_cats + [theta_cats[0]],
                        fill="toself",
                        name=labels[r["credit_code"]],
                    )
                )
            fig_rad.update_layout(height=410, polar=dict(radialaxis=dict(visible=True, range=[0, 100])))
            st.plotly_chart(fig_rad, use_container_width=True)
        with pk_c2:
            st.dataframe(
                sub_pk[
                    [
                        "short_name",
                        "credit_code",
                        "district",
                        "highest_tier",
                        "segment_name",
                        "invention_patents",
                        "software_copyrights",
                        "trademarks_count",
                        "standards_count",
                        "gov_bid_count",
                        "待核维度",
                        "tech_awards_count",
                        "rd_personnel_ratio_pct",
                        "core_team_tag",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                height=410,
            )

# ==================== Tab 4: 小巨人晋级差距诊断与 16 组合帕累托政策沙盘 ====================
if page == pages[3]:
    st.caption("假设年限按 2026 年减成立年份计算。措施数量作为成本代理。结果不用于资质认定。")
    st.subheader("研究假设，非申报条件 · 16种政策组合帕累托沙盘")
    pc1, pc2, pc3, pc4, pc5, pc6 = st.columns(6)
    defaults = dict(min_patents=2, min_rd_pct=30.0, pol_rd_center=True,
                    pol_std_channel=True, pol_unicorn_fasttrack=True, pol_ip_precheck=False)
    for k, default in defaults.items():
        st.session_state.setdefault("_policy_" + k, st.session_state.policy.get(k, default))
    sb_pat = pc1.slider("发明专利门槛(≥2)", 2, 40, step=2, key="_policy_min_patents")
    sb_rd = pc2.slider("研发占比门槛(%)", 15.0, 60.0, step=5.0, key="_policy_min_rd_pct")
    sw_a = pc3.checkbox("政策A：联合市级研发中心", key="_policy_pol_rd_center")
    sw_b = pc4.checkbox("政策B：团标/行标绿色通道", key="_policy_pol_std_channel")
    sw_c = pc5.checkbox("政策C：年限与梯度放宽", key="_policy_pol_unicorn_fasttrack")
    sw_d = pc6.checkbox("政策D：知识产权快速预审", key="_policy_pol_ip_precheck")

    st.session_state.policy = dict(
        min_patents=sb_pat,
        min_rd_pct=sb_rd,
        pol_rd_center=sw_a,
        pol_std_channel=sw_b,
        pol_unicorn_fasttrack=sw_c,
        pol_ip_precheck=sw_d,
    )
    pol_res = evaluate_policy_pareto_frontier_v4(
        tables,
        min_patents=sb_pat,
        min_rd_pct=sb_rd,
        pol_rd_center=sw_a,
        pol_std_channel=sw_b,
        pol_unicorn_fasttrack=sw_c,
        pol_ip_precheck=sw_d,
    )
    pm1, pm2, pm3, pm4 = st.columns(4)
    pm1.metric("后备成长型企业池", f"{pol_res['total_candidates']} 家")
    pm2.metric("现状全达标头号种子", f"{pol_res['baseline_seeds']} 家")
    pm3.metric(
        "当前组合模拟达标数", f"{pol_res['simulated_seeds']} 家", f"+{pol_res['delta_unlocked']} 家净增解锁"
    )
    pm4.metric(
        "当前组合协同增量", f"{pol_res['selected_synergy']:+d} 家",
        help="当前净增减去所选各单项净增之和。表示筛选规则的组合效应，不代表现实政策因果效果。"
    )

    st.caption(f"当前组合协同增量 = 当前净增 − 各单项净增之和。16 种组合中最大协同增量为 {pol_res['max_synergy_bonus']} 家。表中 selected 标记当前组合。")
    pa1, pa2 = st.columns([1.0, 1.4])
    with pa1:
        st.markdown("##### 2^4=16种政策组合解锁效率与帕累托最优标记")
        st.dataframe(
            pol_res["pareto_table"].drop(columns=["bits"]),
            use_container_width=True,
            height=380,
            hide_index=True,
        )
    with pa2:
        st.markdown("##### 后备重点企业逐户《冲刺国家级“小巨人”差距诊断卡》")
        st.caption("保留已选项，列出达到模拟门槛最少还需增加的措施。A 至 D 对应上方开关，待核表示缺少判断依据。")
        st.dataframe(pol_res["diagnosis_table"], use_container_width=True, height=380, hide_index=True,
                     column_config={"minimum_addition": "最少追加", "credit_code": "信用代码",
                                    "short_name": "企业", "gap_diagnosis": "差距"})

# ==================== Tab 5: 链主配套图谱、结构洞识别与断链级联压力测试 ====================
if page == pages[4]:
    st.caption("点击下方企业选择框聚焦两阶关系。模拟可达性只表示需要排查的下游范围。")
    st.subheader("产业链龙头—配套中小企业上下游关联图谱、Burt结构洞识别与断链级联压力测试")
    ent_label_map = {
        f"{r.short_name} · {r.credit_code} ({r.segment_name} | {r.highest_tier})": r.credit_code
        for r in master_all.itertuples()
    }
    gc1, gc2 = st.columns([1.0, 1.3])
    with gc1:
        ego_pick = st.selectbox(
            "🔍 聚焦单家链主/骨干企业的 1～2 阶配套生态圈 (Ego-Network)",
            options=["当前样本全景"] + list(ent_label_map.keys()),
        )
        ego_cc = None if ego_pick == "当前样本全景" else ent_label_map[ego_pick]
    with gc2:
        labels = [k for k, v in ent_label_map.items() if v in st.session_state.sources]
        if "_disrupted" not in st.session_state or any(
            k not in ent_label_map for k in st.session_state._disrupted
        ):
            st.session_state["_disrupted"] = labels
        dis_picks = st.multiselect(
            "⚠️ 选择模拟“供应受阻/断链压力测试”的节点企业", options=list(ent_label_map.keys()), key="_disrupted"
        )
        dis_ccs = [ent_label_map[k] for k in dis_picks]

    st.session_state.sources = dis_ccs
    net_res = analyze_network_structural_holes_v4(tables, disrupted_codes=dis_ccs, ego_center_code=ego_cc)
    nm1, nm2, nm3, nm4 = st.columns(4)
    nm1.metric("模拟受阻源头节点", f"{net_res['disrupted_count']} 家")
    nm2.metric("1阶直接下游", f"{net_res['direct_impacted_count']} 家")
    nm3.metric("2阶+多阶级联波及", f"{net_res['cascade_impacted_count']} 家")
    nm4.metric(
        "全链受波及企业占比",
        f"{net_res['impacted_ratio_pct']}%",
        f"累计波及 {net_res['total_impacted_count']} 家",
    )

    G = net_res["graph"]
    visible_nodes = net_res["ego_nodes"] if ego_cc else set(G.nodes())
    layer_x = {"基础支撑层": 0.0, "关键技术层": 1.0, "行业应用层": 2.0}
    pos = {}
    for lname, xv in layer_x.items():
        lnodes = sorted(
            [n for n in visible_nodes if G.nodes[n].get("chain_layer") == lname],
            key=lambda c: G.nodes[c].get("segment_code", ""),
        )
        for idx_n, n_cc in enumerate(lnodes):
            pos[n_cc] = (xv + (idx_n % 3) * 0.13, -(idx_n // 3) * 0.55)

    ex_norm, ey_norm, ex_hit, ey_hit = [], [], [], []
    hit_all = net_res["disrupted_codes"] | net_res["direct_codes"] | net_res["cascade_codes"]
    for u, v in G.edges():
        if u not in pos or v not in pos:
            continue
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        if u in hit_all and v in hit_all:
            ex_hit += [x0, x1, None]
            ey_hit += [y0, y1, None]
        else:
            ex_norm += [x0, x1, None]
            ey_norm += [y0, y1, None]

    fig_g = go.Figure()
    fig_g.add_trace(
        go.Scatter(
            x=ex_norm,
            y=ey_norm,
            mode="lines",
            line=dict(width=0.9, color="#CBD5E1"),
            hoverinfo="none",
            name="正常供应赋能边",
        )
    )
    fig_g.add_trace(
        go.Scatter(
            x=ex_hit,
            y=ey_hit,
            mode="lines",
            line=dict(width=2.2, color="#EA580C"),
            hoverinfo="none",
            name="断链风险传导边",
        )
    )

    nx_l, ny_l, ntxt, ncol, nsz, nhov = [], [], [], [], [], []
    ck_lookup = dict(
        zip(net_res["centrality_table"]["credit_code"], net_res["centrality_table"]["chokepoint_score"])
    )
    for n_cc in visible_nodes:
        d = G.nodes[n_cc]
        x, y = pos[n_cc]
        cs = ck_lookup.get(n_cc, 10.0)
        nx_l.append(x)
        ny_l.append(y)
        ntxt.append(d["short_name"])
        nsz.append(10 + min(16, cs * 0.16))
        if n_cc in net_res["disrupted_codes"]:
            ncol.append("#DC2626")
            st_t = "【受阻源头】"
        elif n_cc in net_res["direct_codes"]:
            ncol.append("#EA580C")
            st_t = "【1阶直接断供】"
        elif n_cc in net_res["cascade_codes"]:
            ncol.append("#F59E0B")
            st_t = "【2阶+级联波及】"
        elif ego_cc and n_cc == ego_cc:
            ncol.append("#059669")
            st_t = "【当前聚焦中心】"
        else:
            ncol.append("#1B365D" if d["highest_tier"] in HIGH_TIERS else "#3B82F6")
            st_t = "【运行正常】"
        nhov.append(
            f"{st_t} {d['short_name']}<br>环节：{d['segment_name']}<br>梯度：{d['highest_tier']}<br>复合瓶颈分：{cs}"
        )

    fig_g.add_trace(
        go.Scatter(
            x=nx_l,
            y=ny_l,
            mode="markers+text",
            text=ntxt,
            textposition="middle right",
            hovertext=nhov,
            hoverinfo="text",
            marker=dict(color=ncol, size=nsz, line=dict(width=1, color="#fff")),
            name="产业链主体",
        )
    )
    fig_g.update_layout(
        height=520,
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            tickvals=[0.13, 1.13, 2.13],
            ticktext=["上游：基础支撑层", "中游：关键技术层", "下游：行业应用层"],
        ),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        margin=dict(l=10, r=40, t=15, b=15),
    )
    st.plotly_chart(fig_g, use_container_width=True)

    tb_c1, tb_c2 = st.columns(2)
    with tb_c1:
        st.markdown("##### 🛡️ 同城备份/补链替代推荐名单（多准则匹配分排序）")
        st.dataframe(net_res["backup_recommendations"], use_container_width=True, hide_index=True)
    with tb_c2:
        st.markdown("##### 🔑 全链咽喉与 Burt 结构洞桥梁重点企业榜")
        st.dataframe(net_res["centrality_table"].head(12), use_container_width=True, hide_index=True)

    with st.expander(f"逐户核对模拟传播路径 · {net_res['total_impacted_count']} 家"):
        st.caption("从受阻源沿供应方向列出一条最短路径。同长按信用代码顺序选择。路径可达不代表实际断供。")
        st.dataframe(net_res["impact_table"], use_container_width=True, hide_index=True,
                     column_config={"short_name": "企业", "steps": "阶数", "credit_code": "信用代码",
                                    "path_names": "传播路径", "path_codes": "路径信用代码"})

    with st.expander("➕ 在线新增产业链上下游供应关联边（写入SQLite后图谱与结构洞指标实时更新）"):
        ec1, ec2, ec3, ec4 = st.columns([1, 1, 1.2, 0.7])
        sname_cc_map = {r.short_name + " · " + r.credit_code: r.credit_code for r in master_all.itertuples()}
        snames_all = list(sname_cc_map)
        up_s = ec1.selectbox("上游供给企业", snames_all, index=0)
        dn_s = ec2.selectbox("下游客户/应用企业", snames_all, index=min(10, len(snames_all) - 1))
        rel_t = ec3.text_input("供应/技术赋能关系描述", "国产AI算力/大模型技术配套协同")
        if ec4.button("保存关联关系", disabled=up_s == dn_s or not rel_t.strip()):
            write_change(db.add_supply_chain_edge, sname_cc_map[up_s], sname_cc_map[dn_s], rel_t)
            st.session_state["flash_msg"] = f"已保存 [{up_s} -> {dn_s}] 上下游关联边并刷新全站图谱！"
            st.rerun()

# ==================== Tab 6: 多维分类标签管理、GB32100动态导入、HITL复核与审计日志 ====================
if page == pages[5]:
    st.subheader("企业多维度分类检索、标签在线管理与 GB 32100-2015 动态数据更新中心")
    fc1, fc2, fc3, fc4 = st.columns([1.4, 1, 1, 1])
    kw_q = fc1.text_input("🔍 关键词 / 信用代码 / 产品 / 园区 / 团队", "")
    f_seg = fc2.selectbox(
        "按产业链细分环节筛选", ["全部环节"] + [f"{k} {v['name']}" for k, v in SEGMENT_KEYWORDS.items()]
    )
    f_tier = fc3.selectbox("按企业培育类型筛选", ["全部类型"] + TIER_ORDER)
    all_tags = sorted(
        {t.strip() for s in master_scoped["custom_tags"].dropna() for t in str(s).replace("；",";").split(";") if t.strip()}
    )
    f_tag = fc4.selectbox("按自定义业务标签筛选", ["全部标签"] + all_tags)

    df_dir = master_scoped.copy()
    query = kw_q.strip().lower()
    if query:
        fields = ["credit_code", "enterprise_name", "short_name", "core_product",
                  "custom_tags", "industrial_park", "core_team_tag"]
        hit = np.fromiter(
            (any(query in str(v).lower() for v in row if pd.notna(v))
             for row in df_dir[fields].itertuples(index=False, name=None)),
            dtype=bool, count=len(df_dir),
        )
        df_dir = df_dir.loc[hit]
    if f_seg != "全部环节":
        df_dir = df_dir[df_dir["segment_code"] == f_seg.split(" ")[0]]
    if f_tier != "全部类型":
        df_dir = df_dir[df_dir["highest_tier"] == f_tier]
    if f_tag != "全部标签":
        match_tag = df_dir["custom_tags"].fillna("").map(
            lambda x: f_tag in {v.strip() for v in x.replace("；",";").split(";")}
        )
        df_dir = df_dir.loc[match_tag.astype(bool)]

    dir_left, dir_right = st.columns([1.35, 1.0])
    with dir_left:
        st.dataframe(
            df_dir[
                [
                    "credit_code",
                    "short_name",
                    "district",
                    "highest_tier",
                    "segment_code",
                    "segment_name",
                    "invention_patents",
                    "rd_personnel_ratio_pct",
                    "custom_tags",
                ]
            ],
            use_container_width=True,
            height=340,
            hide_index=True,
        )

        bt1, bt2 = st.columns([1.5, 0.8])
        batch_tag_txt = bt1.text_input(
            "🏷️ 对当前筛选命中的全部企业一键批量追加研究标签", placeholder="如：十五五重点跟踪"
        )
        if bt2.button("执行批量打标", use_container_width=True) and batch_tag_txt.strip():
            n_upd = write_change(
                db.batch_append_custom_tag, list(df_dir["credit_code"]), batch_tag_txt.strip()
            )
            st.session_state["flash_msg"] = f"已为 {n_upd} 家企业批量追加标签 [{batch_tag_txt.strip()}]！"
            st.rerun()

    with dir_right:
        st.markdown("##### 🏢 单企业 360° 画像、分类归属与自定义标签在线修订")
        if df_dir.empty:
            st.info("无匹配企业")
        else:
            pick_Pool = dict(zip(df_dir.credit_code, df_dir.short_name))
            sel_ename = st.selectbox(
                "选择企业查看/修订属性（保存后全站分析结果即时动态更新）",
                options=list(pick_Pool),
                format_func=lambda x: pick_Pool[x] + " · " + x,
            )
            erow = master_all[master_all["credit_code"] == sel_ename].iloc[0]
            ecc = erow["credit_code"]
            q_hist = tables["fact_qualification"][tables["fact_qualification"]["credit_code"] == ecc]
            st.caption(
                f"信用代码：`{ecc}` ｜ 园区：{erow['industrial_park']} ｜ 团队：{erow['core_team_tag']}"
            )
            st.info(
                "模拟历史："
                + " ➔ ".join([f"{q['valid_from']} {q['qualification_type']}" for _, q in q_hist.iterrows()])
            )

            # Compare with the previous display, not the row re-read on submit.
            previous = st.session_state.get("profile_displayed")
            st.session_state.profile_displayed = erow.copy()
            ed_c1, ed_c2 = st.columns(2)
            ed_tier = ed_c1.selectbox(
                "修订培育梯度类型", TIER_ORDER, index=TIER_ORDER.index(erow["highest_tier"])
            )
            seg_keys = list(SEGMENT_KEYWORDS.keys())
            ed_seg = ed_c2.selectbox(
                "修订主产业链环节",
                seg_keys,
                index=seg_keys.index(erow["segment_code"]),
                format_func=lambda k: f"{k} {SEGMENT_KEYWORDS[k]['name']}",
            )
            ed_c3, ed_c4, ed_c5 = st.columns(3)
            ed_pat = ed_c3.number_input(
                "有效发明专利(项)",
                min_value=0,
                value=int(erow["invention_patents"]) if pd.notna(erow["invention_patents"]) else None,
                placeholder="待核，留空表示未知",
            )
            ed_rd = ed_c4.number_input(
                "研发人员占比(%)",
                min_value=0.0,
                max_value=100.0,
                value=(
                    float(erow["rd_personnel_ratio_pct"]) if pd.notna(erow["rd_personnel_ratio_pct"]) else None
                ),
            )
            ed_ctr = ed_c5.selectbox(
                "市级研发机构", ["是", "否", "未知"],
                index={"是": 0, "否": 1}.get(erow["has_municipal_rd_center"], 2)
            )
            ed_tags = st.text_input("自定义业务标签（分号分隔）", value=str(erow["custom_tags"] or ""))

            if st.button(
                "💾 保存分类/指标/标签修订并动态重算全站图表", type="primary", use_container_width=True
            ):
                if previous is None or previous["credit_code"] != ecc:
                    st.error("选择已变化，请核对当前企业再保存。")
                    st.stop()
                write_change(
                    db.update_enterprise_classification_and_metrics,
                    ecc,
                    ed_tier,
                    ed_seg,
                    ed_pat,
                    ed_rd,
                    ed_ctr,
                    ed_tags,
                    expected=previous,
                )
                st.session_state["flash_msg"] = (
                    f"已更新 [{sel_ename}] 的分类标签与指标，全站统计分析已同步刷新！"
                )
                st.rerun()

    st.divider()
    imp_c1, imp_c2, imp_c3 = st.columns([1.05, 1.05, 1.1])
    with imp_c1:
        st.markdown("##### 📥 RFC-4180 CSV 批量导入 (含 GB32100-MOD31 门禁)")
        up_f = st.file_uploader("上传新批次企业 CSV 文件", type=["csv"])
        if up_f is not None:
            raw_txt = up_f.getvalue().decode("utf-8-sig", errors="replace")
            valid_r, err_r = parse_rfc4180_csv(raw_txt)
            if err_r:
                st.warning("GB 32100-2015 门禁拦截异常行：\n" + "\n".join(err_r[:5]))
            if valid_r and st.button(f"确认 Upsert 入库 ({len(valid_r)} 条合规记录)"):
                res = write_change(db.upsert_batch_records, valid_r)
                st.session_state["flash_msg"] = (
                    f"新增 {res['inserted']} 家，更新 {res['updated']} 家，拦截 {len(err_r)+res['rejected_count']} 条，跳过关系 {res['skipped_edges']} 条。"
                    + " / ".join(res["rejected_reasons"][:3])
                )
                st.rerun()

    with imp_c2:
        st.markdown("##### 👩‍🔬 LLM 智能打标低置信度 (<0.85) 人机复核台")
        pend = tables["rel_enterprise_chain"][
            (tables["rel_enterprise_chain"]["role_type"] == "主环节")
            & (tables["rel_enterprise_chain"]["llm_confidence"] < 0.85)
        ]
        if pend.empty:
            st.caption(
                "当前无低置信度待复核记录（点击左侧边栏【⚡ 载入新批次样本】可触发跨界医疗大模型样本复核演示）。"
            )
        else:
            for _, pr in pend.iterrows():
                st.warning(
                    f"待复核：**{pr['short_name']}** | 建议：{pr['segment_code']} (置信度 {pr['llm_confidence']:.2f})\n依据：{pr['evidence_snippet']}"
                )
                t_seg = st.selectbox(
                    "专家确认环节",
                    list(SEGMENT_KEYWORDS.keys()),
                    index=list(SEGMENT_KEYWORDS.keys()).index(pr["segment_code"]),
                    key=f"rv_{pr['map_id']}",
                )
                if st.button("✅ 确认锁定", key=f"bt_{pr['map_id']}"):
                    write_change(db.confirm_chain_review, pr["map_id"], t_seg)
                    st.rerun()

    with imp_c3:
        st.markdown("##### 📜 sys_audit_log 实时数据治理审计流水")
        st.dataframe(tables["sys_audit_log"].head(12), use_container_width=True, height=230, hide_index=True)

with report_slot:
    from hashlib import sha256

    ss = st.session_state
    scope = " · ".join(
        [kpis["scope_name"], "、".join(sel_dists) or "全部区域", "、".join(sel_layers) or "全部层级"]
    )
    generate_now = st.button("生成当前范围专报")
    # Validate every outstanding download, including changes made in another session.
    if generate_now or "report" in ss:
        sig = sha256(repr((scope, ss.weights, ss.policy, ss.sources)).encode())
        for key in ("master_view", "rel_supply_chain", "rel_enterprise_chain", "fact_qualification"):
            sig.update(pd.util.hash_pandas_object(tables[key]).values.tobytes())
        token = sig.hexdigest()
    if generate_now:
        from services.report_exporter import generate_diagnosis_report_v4_docx

        try:
            ss.report = (
                token,
                generate_diagnosis_report_v4_docx(
                    tables, ss.weights, policy=ss.policy, scope=scope, disruptions=ss.sources
                ),
            )
        except (ValueError, RuntimeError) as err:
            st.error(str(err))
    if "report" in ss and ss.report[0] == token:
        st.download_button("下载 Word", ss.report[1], "北京AI产业链_模拟专报.docx")
