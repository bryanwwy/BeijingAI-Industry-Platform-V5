"""Render the current, already scoped snapshot. Never share cached data between sessions."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from services.analytics_engine import HIGH_TIERS, TIER_ORDER, compute_spatial_lq_hhi_v4


def render_distribution(tables):
    master_scoped = tables["master_view"]
    r1_c1, r1_c2, r1_c3 = st.columns([1.05, 1.05, 1.1])
    with r1_c1:
        st.markdown("##### 1. 北京市各行政区/经开区企业分布")
        dist_grp = (master_scoped.assign(high=master_scoped.highest_tier.isin(HIGH_TIERS))
                    .groupby("district", as_index=False)
                    .agg(企业总数=("credit_code", "size"), 高阶主体数=("high", "sum"))
                    .sort_values("企业总数", ascending=False))
        fig_d = go.Figure()
        fig_d.add_trace(
            go.Bar(x=dist_grp["district"], y=dist_grp["企业总数"], name="企业总数", marker_color="#1B365D")
        )
        fig_d.add_trace(
            go.Bar(
                x=dist_grp["district"],
                y=dist_grp["高阶主体数"],
                name="高阶主体(小巨人/冠军/龙头)",
                marker_color="#0D9488",
            )
        )
        fig_d.update_layout(
            barmode="group",
            height=330,
            margin=dict(l=10, r=10, t=10, b=10),
            legend=dict(orientation="h", y=1.12),
        )
        st.plotly_chart(fig_d, use_container_width=True)

    with r1_c2:
        st.markdown("##### 2. 产业链主环节分布")
        seg_grp = (
            master_scoped.groupby(["segment_code", "segment_name", "chain_layer"])
            .size()
            .reset_index(name="主环节企业数")
            .sort_values("segment_code")
        )
        colors = {"基础支撑层": "#1E40AF", "关键技术层": "#0F766E", "行业应用层": "#B45309"}
        fig_s = go.Figure(
            data=[go.Bar(x=g["主环节企业数"].tolist(), y=g.segment_name.tolist(), name=layer,
                         marker_color=colors.get(layer, "#1B365D"), orientation="h",
                         hovertemplate="%{y} · 主环节 %{x} 家<extra>%{fullData.name}</extra>")
                  for layer, g in seg_grp.groupby("chain_layer", sort=False)],
            layout=dict(height=330, margin=dict(l=10,r=10,t=10,b=10), xaxis_title="主环节企业数",
                        legend=dict(orientation="h", y=1.12), barmode="stack"))
        st.plotly_chart(fig_s, use_container_width=True)

    with r1_c3:
        st.markdown("##### 3. 不同培育类型存量 vs 历史身份记录")
        qual_sub = tables["fact_qualification"]
        st.caption(f"当前 {len(master_scoped)} 家 · 历史 {len(qual_sub)} 家次，一家企业可有多条历史记录。")
        curr_c = master_scoped["highest_tier"].value_counts().reindex(TIER_ORDER, fill_value=0)
        hist_c = qual_sub["qualification_type"].value_counts().reindex(TIER_ORDER, fill_value=0)
        fig_t = go.Figure()
        fig_t.add_trace(
            go.Bar(
                y=TIER_ORDER,
                x=curr_c.values,
                name="当前最高身份存量",
                orientation="h",
                marker_color="#1B365D",
            )
        )
        fig_t.add_trace(
            go.Bar(
                y=TIER_ORDER,
                x=hist_c.values,
                name="历史累计认定家次",
                orientation="h",
                marker_color="#60A5FA",
            )
        )
        fig_t.update_layout(
            barmode="group",
            height=330,
            margin=dict(l=10, r=10, t=10, b=10),
            legend=dict(orientation="h", y=1.12),
        )
        st.plotly_chart(fig_t, use_container_width=True)

    st.markdown("##### 4. “行政区划 — 产业链三层 — 梯度培育身份”三维结构流向 (Sankey)")
    if not master_scoped.empty:
        d_nodes = list(master_scoped["district"].value_counts().index)
        l_nodes = ["基础支撑层", "关键技术层", "行业应用层"]
        t_nodes = [t for t in TIER_ORDER if t in set(master_scoped["highest_tier"])]
        all_labels = d_nodes + l_nodes + t_nodes
        idx_map = {k: i for i, k in enumerate(all_labels)}
        ss, st_l, sv = [], [], []
        for _, r in (
            master_scoped.groupby(["district", "chain_layer"]).size().reset_index(name="v").iterrows()
        ):
            if r["chain_layer"] in idx_map:
                ss.append(idx_map[r["district"]])
                st_l.append(idx_map[r["chain_layer"]])
                sv.append(int(r["v"]))
        for _, r in (
            master_scoped.groupby(["chain_layer", "highest_tier"]).size().reset_index(name="v").iterrows()
        ):
            if r["chain_layer"] in idx_map and r["highest_tier"] in idx_map:
                ss.append(idx_map[r["chain_layer"]])
                st_l.append(idx_map[r["highest_tier"]])
                sv.append(int(r["v"]))
        fig_sk = go.Figure(
            data=[
                go.Sankey(
                    node=dict(pad=12, thickness=16, label=all_labels),
                    link=dict(source=ss, target=st_l, value=sv),
                )
            ]
        )
        fig_sk.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig_sk, use_container_width=True)

    sp = compute_spatial_lq_hhi_v4(tables)
    sp_c1, sp_c2 = st.columns([1.35, 1.0])
    with sp_c1:
        st.markdown("##### 5. 产业集聚特征一：各区×所选环节 区位熵 (LQ_ij) 专业化集聚热力图")
        matrix = sp["lq_matrix"]
        st.caption("0 表示本区没有该环节企业。空白列表示筛选范围内没有该环节样本，无法计算区位熵。")
        values = [[None if np.isnan(v) else v for v in row] for row in matrix.values.tolist()]
        fig_lq = go.Figure(
            data=[go.Heatmap(x=matrix.columns.tolist(), y=matrix.index.tolist(), z=values, hoverongaps=False,
                             colorscale="Blues", texttemplate="%{z:.2f}",
                             hovertemplate="%{y} · %{x}<br>LQ %{z:.2f}<extra></extra>")],
            layout=dict(height=380, margin=dict(l=10,r=10,t=15,b=15), yaxis_autorange="reversed"))
        st.plotly_chart(fig_lq, use_container_width=True)
    with sp_c2:
        st.markdown("##### 6. 产业集聚特征二：各环节空间赫芬达尔指数 (HHI_j) 与极化格局")
        if len(sp["count_matrix"]) < 2:
            st.caption("当前范围不足两个区域，不能据此比较区际集聚。")
        shown = sp["hhi_table"].copy()
        if not shown.empty:
            shown.loc[shown.main_count == 0, ["spatial_hhi", "leading_share_pct"]] = np.nan
        st.caption("固定当前区域范围，逐户剔除本环节一家企业，查看 HHI 是否跨过 0.30 或 0.52。"
                   "按未舍入值分档。少于两区或环节不足三家时不判断稳定性。")
        st.dataframe(shown, use_container_width=True, height=380, hide_index=True,
                     column_order=["segment_name", "main_count", "spatial_hhi", "spatial_pattern",
                                   "influence", "loo_low", "loo_high", "leading_district",
                                   "leading_share_pct", "segment_code"],
                     column_config={"segment_name": "环节", "main_count": "企业数", "spatial_hhi": "HHI",
                                    "spatial_pattern": "集中度", "influence": "剔除一家",
                                    "loo_low": "剔除后最低", "loo_high": "剔除后最高",
                                    "leading_district": "首位区", "leading_share_pct": "各首位区占比 (%)",
                                    "segment_code": "编码"})

