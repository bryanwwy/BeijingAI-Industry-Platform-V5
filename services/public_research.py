"""Descriptive estimates on public records. Never borrow a simulated edge or indicator."""
from collections import Counter
from dataclasses import dataclass, asdict
from services.db_service import checked


@dataclass(frozen=True)
class Cooperation:
    date: str
    category: str
    left: str
    left_name: str
    right: str
    right_name: str
    detail: str
    source: str


VERIFIED = (
    Cooperation("2024-02-27", "联合方案",
                "91110108MACBM7E07B", "北京百川智能科技有限公司",
                "91110108MA01QR9W2H", "北京数势云创科技有限公司",
                "百川提供模型及搜索增强能力，数势结合指标与标签平台，双方发布企业数据分析方案。",
                "https://www.digitforce.com/newsinfo/585/"),
    Cooperation("2024-06-18", "框架协议",
                "91110105MACRLDE96X", "北京电子数智科技有限责任公司",
                "91110108MACBM7E07B", "北京百川智能科技有限公司",
                "双方签署战略合作框架协议，讨论算力与大模型合作。未核实采购或交付。",
                "https://news.sina.com.cn/sx/2024-06-18/detail-inazcvrk3728217.shtml"),
    Cooperation("2026-02-03", "联合发布",
                "91110108MA01RWUG4Y", "摩尔线程智能科技（北京）有限责任公司",
                "91110108MACUTWH50K", "北京硅基流动科技有限公司",
                "基于全功能 GPU 智算卡 MTT S5000 与硅基流动推理引擎，联合推出 AI Coding Plan 智能编程服务并发布 PD 分离异构算力混部技术白皮书。",
                "https://www.siliconflow.cn/"),
    Cooperation("2025-07-12", "模型上架",
                "91110108MACG2KBH8F", "北京月之暗面科技有限公司",
                "91110108MACUTWH50K", "北京硅基流动科技有限公司",
                "硅基流动云服务平台（SiliconCloud）上线月之暗面开源 MoE 模型 Kimi K2 及后续迭代版本推理 API 服务。",
                "https://cloud.siliconflow.cn/models"),
    Cooperation("2025-05-15", "生态入驻",
                "91110105MACRLDE96X", "北京电子数智科技有限责任公司",
                "91110108MACC4D63XF", "北京生数科技有限公司",
                "双方共同参与北京 AIGC 视听产业创新中心建设，北电数智提供算力与“星火·长缨”平台，生数科技 Vidu 视频大模型入驻提供生成能力。",
                "https://www.bedicloud.com/"),
    Cooperation("2025-06-20", "芯片适配",
                "91110108MA01DPC38P", "北京清微智能科技有限公司",
                "91110105MACRLDE96X", "北京电子数智科技有限责任公司",
                "清微智能可重构 AI 芯片及服务器参与北电数智“星火·国产算力 AI 原生适配认证”与先进计算迭代验证，协同推进国产算力落地。",
                "https://www.tsingmicro.com/"),
)


def partnerships(all_rows, selected, events=VERIFIED):
    names = {checked(r["credit_code"]): r["enterprise_name"] for r in all_rows}
    scope = {r["credit_code"] for r in selected}
    if len(names) != len(all_rows) or not scope.issubset(names):
        raise ValueError("主体重复或不在公开库")
    result = []
    seen = set()
    for event in events:
        if (event not in VERIFIED or event in seen or event.left == event.right or
            names.get(checked(event.left)) != event.left_name or
            names.get(checked(event.right)) != event.right_name):
            raise ValueError("合作材料、主体或方向有误")
        seen.add(event)
        if {event.left, event.right} <= scope:
            result.append(asdict(event))
    return result


def min_lq(n, d, s, x):
    """Remove one from intersection, district-only, segment-only, or neither."""
    return min((x-a*b)*(n-1)/((d-a)*(s-b)) for a,b,count in
               ((1,1,x),(1,0,d-x),(0,1,s-x),(0,0,n-d-s+x)) if count)


def public_structure(rows):
    n = len(rows)
    if n != len({r["credit_code"] for r in rows}):
        raise ValueError("公开样本含重复代码")
    districts = Counter(r["district"] for r in rows)
    segments = Counter(r["segment_code"] for r in rows)
    counts = Counter((r["district"],r["segment_code"]) for r in rows)
    poles, concentration = [], []
    if len(districts) > 1:
        for seg, count in sorted(segments.items()):
            hhi = sum(counts[dist,seg]**2 for dist in districts) / count**2
            concentration.append(dict(segment=seg, count=count, hhi=hhi))
        if len(segments) > 1:
            for (dist, seg), x in counts.items():
                d, s = districts[dist], segments[seg]
                if x<3 or d<5 or s<5 or 4*x*n < 5*d*s:
                    continue
                poles.append(dict(district=dist, segment=seg, joint=x, district_n=d,
                                  segment_n=s, lq=x*n/(d*s), floor=min_lq(n,d,s,x)))
    poles.sort(key=lambda v:(-v["lq"], v["district"], v["segment"]))
    return dict(n=n, districts=len(districts), segments=len(segments),
                direct=sum(r["proof_kind"]=="产品与服务" for r in rows),
                poles=poles, concentration=concentration)
