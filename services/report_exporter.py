"""
图文表一体化智库诊断专报生成引擎 (V4)
"""

import os
import io
from datetime import datetime, timezone, timedelta
from typing import Dict, Optional
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.shared import Pt, RGBColor, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

from services.analytics_engine import (
    TIER_ORDER,
    compute_global_kpis_v4,
    compute_spatial_lq_hhi_v4,
    evaluate_weak_links_blas_mc_v4,
    analyze_network_structural_holes_v4,
    evaluate_policy_pareto_frontier_v4,
)

plt.rcParams["axes.unicode_minus"] = False
FONT_PATHS = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
]


def detect_font(paths=None):
    fm = matplotlib.font_manager
    for path in paths if paths is not None else FONT_PATHS + [x.fname for x in fm.fontManager.ttflist]:
        if not os.path.isfile(path):
            continue
        try:
            font = matplotlib.ft2font.FT2Font(path)
            if all(font.get_char_index(ord(ch)) for ch in "北京企业产业链"):
                fm.fontManager.addfont(path)
                return font.family_name
        except (OSError, RuntimeError, ValueError):
            continue
    return None


CJK = detect_font()
if CJK:
    plt.rcParams["font.sans-serif"] = [CJK, "DejaVu Sans"]


def _set_bg(cell, hex_c: str):
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_c}"/>'))


def _style_run(run, size_pt=10.0, bold=False, rgb=(30, 41, 59)):
    run.font.name = "微软雅黑"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*rgb)


def _render_fig1_structure(tables: Dict[str, pd.DataFrame]) -> io.BytesIO:
    master = tables["master_view"]
    qual = tables["fact_qualification"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.8), dpi=220)
    curr = master["highest_tier"].value_counts().reindex(TIER_ORDER, fill_value=0)
    hist = qual["qualification_type"].value_counts().reindex(TIER_ORDER, fill_value=0)
    y = np.arange(len(TIER_ORDER))
    ax1.barh(y - 0.18, curr.values, height=0.35, color="#1B365D", label="当前最高身份存量(家)")
    ax1.barh(y + 0.18, hist.values, height=0.35, color="#60A5FA", label="历史累计认定晋级(家次)")
    ax1.set_yticks(y)
    ax1.set_yticklabels([t.replace("企业", "") for t in TIER_ORDER], fontsize=8.5)
    ax1.set_title("梯度培育当前存量 vs 历史分类记录", fontsize=10, fontweight="bold", color="#1B365D")
    ax1.legend(fontsize=7.5, loc="upper right")
    ax1.grid(axis="x", linestyle="--", alpha=0.35)

    dist_s = master["district"].value_counts()
    x_d = np.arange(len(dist_s))
    bars = ax2.bar(x_d, dist_s.values, color="#2563EB", alpha=0.88, width=0.62)
    ax2.set_xticks(x_d)
    ax2.set_xticklabels(dist_s.index, rotation=35, ha="right", fontsize=8)
    ax2.set_title("当前样本区域分布", fontsize=10, fontweight="bold", color="#1B365D")
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    for b in bars:
        ax2.text(
            b.get_x() + b.get_width() / 2,
            b.get_height() + 0.8,
            f"{int(b.get_height())}",
            ha="center",
            fontsize=7.5,
        )
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", pil_kwargs={"compress_level": 2})
    plt.close(fig)
    buf.seek(0)
    return buf


def _render_fig2_mc_weaklinks(weak_df: pd.DataFrame) -> io.BytesIO:
    fig, ax1 = plt.subplots(figsize=(10.2, 3.9), dpi=220)
    df_s = weak_df.copy()
    x = np.arange(len(df_s))
    scores = df_s["vulnerability_score"].to_numpy()
    err_low = np.maximum(0.0, scores - df_s["ci90_low"].to_numpy())
    err_high = np.maximum(0.0, df_s["ci90_high"].to_numpy() - scores)
    colors = [
        "#DC2626" if p >= 65 else ("#D97706" if p >= 25 else "#1B365D") for p in df_s["mc_top3_prob_pct"]
    ]
    ax1.bar(x, scores, yerr=[err_low, err_high], capsize=3.5, color=colors, alpha=0.85, width=0.56)
    ax1.set_ylabel("薄弱风险分 V_k (0~100)", fontsize=8.5, color="#1B365D")
    ax1.set_xticks(x)
    ax1.set_xticklabels(
        [f"{r['segment_code']}\n{r['segment_name'][:6]}" for _, r in df_s.iterrows()],
        rotation=25,
        ha="right",
        fontsize=7.5,
    )
    ax1.set_ylim(0, 105)
    ax1.grid(axis="y", linestyle="--", alpha=0.3)

    ax2 = ax1.twinx()
    ax2.plot(x, df_s["mc_top3_prob_pct"].to_numpy(), color="#059669", marker="o", linewidth=1.8)
    ax2.set_ylabel("Top-3薄弱稳健率 (%)", fontsize=8.5, color="#059669")
    ax2.set_ylim(-5, 110)
    ax1.set_title(
        "有样本的环节五维薄弱度与1,000次蒙特卡洛权重稳健性检验",
        fontsize=10,
        fontweight="bold",
        color="#1B365D",
    )
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", pil_kwargs={"compress_level": 2})
    plt.close(fig)
    buf.seek(0)
    return buf


def _render_fig3_pareto(pareto_df: pd.DataFrame) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(9.8, 3.2), dpi=220)
    non_p = pareto_df[~pareto_df["is_pareto_optimal"]]
    opt_p = pareto_df[pareto_df["is_pareto_optimal"]].sort_values("lever_count")
    ax.scatter(
        non_p["lever_count"],
        non_p["qualified_seeds"],
        color="#94A3B8",
        s=45,
        alpha=0.75,
        label="次优政策组合",
    )
    ax.plot(
        opt_p["lever_count"],
        opt_p["qualified_seeds"],
        color="#16A34A",
        marker="D",
        markersize=7,
        linewidth=2.0,
        label="帕累托最优政策前沿",
    )
    for _, r in opt_p.drop_duplicates(subset=["lever_count"]).iterrows():
        ax.annotate(
            f"{r['qualified_seeds']}家 (+{r['net_unlocked']})",
            (r["lever_count"], r["qualified_seeds"]),
            textcoords="offset points",
            xytext=(0, 7),
            ha="center",
            fontsize=8,
            fontweight="bold",
            color="#166534",
        )
    # Leave room for the point labels at both boundaries.
    ax.margins(x=0.10, y=0.18)
    ax.set_xticks([0, 1, 2, 3, 4])
    ax.set_xticklabels(
        ["0项(现状基准)", "单杠杆(1项)", "双杠杆组合(2项)", "三杠杆组合(3项)", "四杠杆全开(4项)"],
        fontsize=8.5,
    )
    ax.set_ylabel("达标准“小巨人”种子数 (家)", fontsize=8.5)
    ax.set_title(
        "假设情景 · 16种政策组合解锁效率与帕累托前沿", fontsize=10, fontweight="bold", color="#1B365D"
    )
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(True, linestyle="--", alpha=0.35)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", pil_kwargs={"compress_level": 2})
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_diagnosis_report_v4_docx(
    tables: Dict[str, pd.DataFrame],
    custom_weights: Optional[Dict[str, float]] = None,
    output_path: Optional[str] = None,
    *,
    policy=None,
    scope="全部演示样本",
    disruptions=None,
) -> bytes:
    if not CJK:
        raise RuntimeError("请安装 Noto Sans CJK 或系统中文字体")
    if tables["master_view"].empty:
        raise ValueError("当前筛选为空")
    kpi_all = compute_global_kpis_v4(tables, pure_sme_only=False)
    kpi_sme = compute_global_kpis_v4(tables, pure_sme_only=True)
    sp = compute_spatial_lq_hhi_v4(tables, pure_sme_only=False)
    weak_df, used_w = evaluate_weak_links_blas_mc_v4(tables, custom_weights=custom_weights, mc_trials=1000)
    pol_res = evaluate_policy_pareto_frontier_v4(tables, **(policy or {}))
    net_res = analyze_network_structural_holes_v4(tables, disrupted_codes=disruptions)

    doc = Document()
    for sec in doc.sections:
        sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(1.9)
        sec.left_margin, sec.right_margin = Cm(2.2), Cm(2.2)

    p0 = doc.add_paragraph()
    _style_run(p0.add_run("研究原型   /   模拟数据，供方法演示，未经逐户核实"), 9.0, True, (180, 35, 24))
    pt = doc.add_paragraph()
    pt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_run(
        pt.add_run("北京市人工智能产业链优质中小企业画像与强链补链深度诊断专报"), 15.5, True, (27, 54, 93)
    )
    pm = doc.add_paragraph()
    pm.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _style_run(
        pm.add_run(
            f"{scope} （筛选后 {kpi_all['total_enterprises']} 家 / 纯优质中小企业 {kpi_sme['total_enterprises']} 家 | 覆盖北京 {kpi_all['total_districts']} 区） | 北京时间 {datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')}"
        ),
        8.5,
        False,
        (100, 116, 139),
    )

    def add_h(txt):
        p = doc.add_paragraph()
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(8), Pt(3)
        _style_run(p.add_run(txt), 11.5, True, (27, 54, 93))

    def add_p(txt):
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing, p.paragraph_format.space_after = 1.32, Pt(3)
        _style_run(p.add_run(txt), 9.5, False, (30, 41, 59))

    add_h("一、样本结构与空间分布")
    add_p(
        f"当前样本有 {kpi_all['total_qualifications']} 条历史记录，{kpi_all['total_supply_edges']} 对样本内关联。多重身份按条统计。"
    )
    add_p(
        "至少两家且区位熵达到 1.25 的组合包括 "
        + (
            "、".join(f"{x['district']}·{x['segment_name']}（{x['lq']}）" for x in sp["poles"][:3])
            or "暂无。单区样本无法判断相对集聚。"
        )
    )
    doc.add_picture(_render_fig1_structure(tables), width=Inches(6.3))

    add_h("二、五维拓扑耦合薄弱环节研判与1,000次蒙特卡洛稳健性验证")
    add_p(
        f"综合规模度({used_w['S_scale']:.2f})、高阶主体密度({used_w['H_high_tier']:.2f})、稳健创新密度({used_w['I_innovation']:.2f})、政采与研发({used_w['C_capital']:.2f})及本地拓扑耦合率({used_w['T_topology']:.2f})，经1,000次 Dirichlet 随机权重扰动检验的薄弱环节排序如下："
    )
    doc.add_picture(_render_fig2_mc_weaklinks(weak_df), width=Inches(6.3))

    add_p("区间表示权重扰动的第 5 至 95 百分位。样本过少时仅列观察值，不能据此推断全市短板。")
    add_p(
        "优先复查 "
        + (
            "、".join(weak_df.loc[weak_df.diagnosis_tag.str.startswith("优先"), "segment_name"])
            or "暂无满足条件的环节"
        )
    )
    add_h("三、政策情景与网络可达性")
    opts = dict(
        min_patents=2,
        min_rd_pct=30,
        pol_rd_center=True,
        pol_std_channel=True,
        pol_unicorn_fasttrack=False,
        pol_ip_precheck=False,
    )
    opts.update(policy or {})
    levers = (
        "、".join(
            t
            for t, k in zip(
                ["研发中心", "团标行标", "年限与梯度放宽", "专利预审"],
                ["pol_rd_center", "pol_std_channel", "pol_unicorn_fasttrack", "pol_ip_precheck"],
            )
            if opts[k]
        )
        or "无"
    )
    add_p(
        f"假设条件为专利至少 {opts['min_patents']} 项、研发占比至少 {opts['min_rd_pct']}%。启用措施为{levers}。"
    )
    add_p(
        f"共 {pol_res['total_candidates']} 家候选。基准 {pol_res['baseline_seeds']} 家，当前假设下 {pol_res['simulated_seeds']} 家，非官方申报条件。"
    )
    add_p(
        f"当前组合协同增量 {pol_res['selected_synergy']} 家，按组合净增减去各单项净增之和计算。"
    )
    add_p(
        "受阻源代码（范围内）" + ("、".join(sorted(net_res["disrupted_codes"])) or "无")
        + f"。样本内全部关系共 {kpi_all['total_supply_edges']} 对。"
        + f"模拟 {net_res['disrupted_count']} 家受阻，下游可达 {net_res['total_impacted_count']} 家，"
        + f"其中直接 {net_res['direct_impacted_count']} 家、级联 {net_res['cascade_impacted_count']} 家。可达性不代表实际断供。"
    )
    doc.add_picture(_render_fig3_pareto(pol_res["pareto_table"]), width=Inches(6.1))

    buf = io.BytesIO()
    doc.save(buf)
    raw = buf.getvalue()
    if output_path:
        with open(output_path, "wb") as f:
            f.write(raw)
    return raw
