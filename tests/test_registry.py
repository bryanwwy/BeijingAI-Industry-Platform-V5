import unittest
from services.evidence import match_registration


class Registry(unittest.TestCase):
    header = ["序号", "企业名称", "统一社会信用代码", "注册区域"]
    row = ["732", "北京清思智能科技有限公司", "91110108MAD5RTTH5R", "海淀区"]

    def setUp(self):
        self.proposal = dict(enterprise_name=self.row[1], credit_code=self.row[2], district=self.row[3])

    def test_valid(self):
        self.assertEqual(match_registration(self.proposal, self.header, self.row), 732)

    def test_not_registered_district(self):
        with self.assertRaises(ValueError):
            match_registration(self.proposal, self.header[:3] + ["所属区"], self.row)

    def test_other_identity(self):
        for field, replacement in [
            ("enterprise_name", "清思智能"),
            ("enterprise_name", "北京清思智能科技有限公司分公司"),
            ("district", "朝阳区"),
            ("credit_code", "91110108MACMEYTJ8Y"),
            ("credit_code", self.row[2][:-1] + "0"),
        ]:
            with self.subTest(field=field, value=replacement), self.assertRaises(ValueError):
                match_registration(dict(self.proposal, **{field: replacement}), self.header, self.row)
