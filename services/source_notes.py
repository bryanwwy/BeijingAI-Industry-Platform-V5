"""Supplementary events are independent of the editable classification and the product tally."""
from services.db_service import checked

# The approved URL belongs to the legal entity, not to its editable tags.
SOURCES = {
    "911101086615677848": ("北京图安世纪科技股份有限公司", "https://www.cisri.com/info/1014/4104.htm"),
    "91110108742611943A": ("北京必可测科技股份有限公司", "https://www.zmzb.com/cms/channel/ywgg5hw/49119.htm"),
    "91110400MAD7G99Q9D": ("北京沐言智语科技有限公司", "https://www.baijing.cn/article/55009"),
}
NOTES = (
    ("911101086615677848", "https://www.cisri.com/info/1014/4104.htm",
     "中国钢研｜技术交流", "安泰科技邀请该公司交流园区视频监控与 AI 预警。参会记录不能证明其承建项目，也不能证明车路协同项目采用了该技术。"),
    ("91110108742611943A", "https://www.zmzb.com/cms/channel/ywgg5hw/49119.htm",
     "中煤招采｜2025-03-11 中标公告", "该公司中标生产云智能监盘系统标段 2（CCTC10243574/02）。公告未说明是否使用所列专家知识库或专利模型。"),
    ("91110400MAD7G99Q9D", "https://www.baijing.cn/article/55009",
     "白鲸出海｜2026-02-10 媒体报道", "报道将 AI 播客助手 ChatPods 归于该公司，并称其已停运。仅作历史产品线索，不能据此认定虚拟角色训练技术已经商业化。"),
)


def source_notes(rows, events=NOTES):
    names = {r["credit_code"]: r["enterprise_name"] for r in rows}
    result = {}
    for code, url, title, detail in events:
        cc = checked(code)
        if cc in result or cc not in names or SOURCES.get(cc) != (names[cc], url):
            raise ValueError("补充材料与企业不匹配或重复")
        result[cc] = dict(title=title, detail=detail, url=url)
    return result
