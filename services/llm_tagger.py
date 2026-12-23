"""
带原文证据溯源的“LLM 智能产业链打标 + 低置信度人机协同复核”组件 (V4)
研究自定义分类，参考《国家人工智能产业综合标准化体系建设指南（2024版）》3层12环节
"""

import os
import json
from typing import Dict, Any, List, Tuple

SEGMENT_KEYWORDS: Dict[str, Dict[str, Any]] = {
    "L1-01": {
        "layer": "基础支撑层",
        "name": "AI算力芯片与处理器",
        "keywords": [
            "智能芯片",
            "GPU",
            "XPU",
            "ASIC",
            "可重构计算",
            "类脑",
            "加速卡",
            "NVMe",
            "SSD",
            "存力",
            "高通量众核",
            "异构推理加速SoC",
        ],
    },
    "L1-02": {
        "layer": "基础支撑层",
        "name": "智能传感器与感知硬件",
        "keywords": [
            "MEMS",
            "激光雷达",
            "毫米波雷达",
            "传感器",
            "晶圆代工",
            "AR光学",
            "光波导",
            "光学动作捕捉",
            "RGBD双目",
            "星载边缘AI",
        ],
    },
    "L1-03": {
        "layer": "基础支撑层",
        "name": "智算云底座与算力调度",
        "keywords": [
            "智算云",
            "公共智算中心",
            "超算云",
            "算力调度",
            "算力池化",
            "异构混训",
            "信创AI私有云",
            "并行文件存储",
            "智算网络",
        ],
    },
    "L1-04": {
        "layer": "基础支撑层",
        "name": "AI数据服务与高质量语料",
        "keywords": [
            "训练数据",
            "数据集",
            "语料库",
            "数据标注",
            "RLHF",
            "点云连续帧标注",
            "数据治理",
            "数据湖",
            "向量多模数据库",
        ],
    },
    "L2-01": {
        "layer": "关键技术层",
        "name": "基础大模型与生成式AI",
        "keywords": [
            "基础大模型",
            "通用大语言模型",
            "千亿参数",
            "基座大模型",
            "多模态视频生成",
            "端侧高效多模态大模型",
            "通用对话大模型",
            "认知大模型",
        ],
    },
    "L2-02": {
        "layer": "关键技术层",
        "name": "AI开发框架与安全工具链",
        "keywords": [
            "深度学习框架",
            "分布式并行训练框架",
            "编译优化",
            "推理加速",
            "KTransformers",
            "AIOS",
            "代码大模型",
            "代码生成",
            "软件工程开发工具链",
            "安全防火墙",
            "软件供应链安全",
            "深度伪造",
        ],
    },
    "L2-03": {
        "layer": "关键技术层",
        "name": "计算机视觉与多模态交互",
        "keywords": [
            "计算机视觉",
            "机器视觉",
            "生物识别",
            "虹膜",
            "OCR",
            "智能语音",
            "声纹识别",
            "双目立体视觉",
            "字库矢量曲线",
        ],
    },
    "L2-04": {
        "layer": "关键技术层",
        "name": "具身智能与智能机器人",
        "keywords": [
            "具身智能",
            "人形机器人",
            "双足",
            "服务机器人",
            "SLAM",
            "移动机器人",
            "AGV",
            "AMR",
            "无人农机",
        ],
    },
    "L3-01": {
        "layer": "行业应用层",
        "name": "智能网联与自动驾驶",
        "keywords": [
            "自动驾驶",
            "Robotaxi",
            "无人驾驶",
            "城市NOA",
            "高精度地图",
            "车路云",
            "智驾域控制器",
            "矿卡",
            "轨道交通全自动",
        ],
    },
    "L3-02": {
        "layer": "行业应用层",
        "name": "AI+智慧医疗与科学计算",
        "keywords": [
            "医学影像",
            "智慧医疗",
            "医疗大模型",
            "全科AI诊疗",
            "临床辅助",
            "手术机器人",
            "AI for Science",
            "科学计算",
            "生命科学基础大模型",
            "体外诊断",
            "多组学",
        ],
    },
    "L3-03": {
        "layer": "行业应用层",
        "name": "AI+智能制造与工业软件",
        "keywords": [
            "工业互联网",
            "工业AI视觉质检",
            "仿真测试工业软件",
            "CAE",
            "系统仿真建模",
            "知识工程",
            "预测性维护",
            "PHM",
        ],
    },
    "L3-04": {
        "layer": "行业应用层",
        "name": "AI+数字政务、金融与企服",
        "keywords": [
            "智能办公",
            "协同运营",
            "政务舆情",
            "决策大模型",
            "金融风控",
            "智慧司法",
            "法律大模型",
            "合同审查",
            "消费大模型",
            "信息聚合",
            "企服语义写作",
            "智能联络",
            "智慧考评",
        ],
    },
}


def tag_enterprise_chain(
    core_product: str, business_scope: str, review_threshold: float = 0.85, api_key: str = ""
) -> Dict[str, Any]:
    core_product = str(core_product or "")
    business_scope = str(business_scope or "")
    if os.getenv("ENABLE_REMOTE_TAGGING") == "1":
        api_key = api_key or os.getenv("DEEPSEEK_API_KEY", "") or os.getenv("OPENAI_API_KEY", "")

    if api_key:
        try:
            from openai import OpenAI

            client = OpenAI(
                api_key=api_key,
                base_url=os.getenv("OPENAI_BASE_URL")
                or (
                    "https://api.deepseek.com/v1"
                    if api_key == os.getenv("DEEPSEEK_API_KEY")
                    else "https://api.openai.com/v1"
                ),
                timeout=10.0,
            )
            seg_desc = "\n".join([f"- {k} ({v['layer']}/{v['name']})" for k, v in SEGMENT_KEYWORDS.items()])
            prompt = (
                f"你是中国信通院人工智能产业链研究专家，只能在以下12个标准编码中选择：\n{seg_desc}\n"
                f"企业产品与范围：{core_product}；{business_scope}\n"
                '输出JSON: {"primary_code":"L1-01","secondary_code":null,"confidence":0.91,"evidence":"命中原文短语"}'
            )
            resp = client.chat.completions.create(
                model=os.environ.get("LLM_MODEL_NAME", "deepseek-chat"),
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1,
            )
            parsed = json.loads(resp.choices[0].message.content)
            p_code = parsed.get("primary_code", "")
            if p_code in SEGMENT_KEYWORDS:
                s_code = parsed.get("secondary_code")
                if s_code not in SEGMENT_KEYWORDS or s_code == p_code:
                    s_code = None
                conf = round(float(parsed.get("confidence", 0.88)), 2)
                if (
                    not 0 <= conf <= 1
                    or not parsed.get("evidence")
                    or parsed["evidence"] not in (core_product + " " + business_scope)
                ):
                    raise ValueError("证据或评分无效")
                needs_rev = conf < review_threshold
                return {
                    "primary_code": p_code,
                    "primary_layer": SEGMENT_KEYWORDS[p_code]["layer"],
                    "primary_name": SEGMENT_KEYWORDS[p_code]["name"],
                    "secondary_code": s_code,
                    "secondary_layer": SEGMENT_KEYWORDS[s_code]["layer"] if s_code else None,
                    "secondary_name": SEGMENT_KEYWORDS[s_code]["name"] if s_code else None,
                    "confidence": conf,
                    "evidence_snippet": str(parsed.get("evidence", ""))[:90],
                    "needs_review": needs_rev,
                    "review_status": "待人工专家复核" if needs_rev else "AI高置信自动放行",
                }
        except Exception:
            pass

    scored: List[Tuple[str, float, List[str]]] = []
    cp_low, bs_low = core_product.lower(), business_scope.lower()

    for code, meta in SEGMENT_KEYWORDS.items():
        hits = []
        score = 0.0
        for kw in meta["keywords"]:
            kl = kw.lower()
            if kl in cp_low:
                score += 2.4
                hits.append(kw)
            elif kl in bs_low:
                score += 1.3
                hits.append(kw)
        if score > 0:
            scored.append((code, score, hits))

    scored.sort(key=lambda x: x[1], reverse=True)
    if not scored:
        p_code, s_code = "L3-04", None
        conf = 0.74
        ev = f"未命中强专指词，暂归通用企服应用并转入人工专家复核（摘要：{core_product[:20]}）"
    else:
        p_code, top_score, top_hits = scored[0]
        s_code = None
        if len(scored) >= 2 and scored[1][1] >= top_score * 0.25:
            s_code = scored[1][0]
            ratio = scored[1][1] / (top_score + 1e-6)
            conf = round(max(0.75, 0.86 - 0.14 * ratio), 2)
            ev = f"主命中[{','.join(top_hits[:3])}]归[{SEGMENT_KEYWORDS[p_code]['name']}]；同时跨界命中[{','.join(scored[1][2][:2])}]"
        else:
            conf = round(min(0.97, 0.87 + 0.02 * min(top_score, 5.0)), 2)
            ev = f"主导产品直接命中[{', '.join(top_hits[:3])}] → 锚定[{SEGMENT_KEYWORDS[p_code]['name']}]"

    # A sensor reference can describe either a component or the complete robot.
    if p_code == "L1-02" and "机器人" in core_product:
        conf = min(conf, 0.84)
        ev = "机器人与感知硬件同时出现，请核对整机或部件。" + ev

    needs_rev = conf < review_threshold
    return {
        "primary_code": p_code,
        "primary_layer": SEGMENT_KEYWORDS[p_code]["layer"],
        "primary_name": SEGMENT_KEYWORDS[p_code]["name"],
        "secondary_code": s_code,
        "secondary_layer": SEGMENT_KEYWORDS[s_code]["layer"] if s_code else None,
        "secondary_name": SEGMENT_KEYWORDS[s_code]["name"] if s_code else None,
        "confidence": conf,
        "evidence_snippet": ev,
        "needs_review": needs_rev,
        "review_status": "待人工专家复核" if needs_rev else "AI高置信自动放行",
    }
