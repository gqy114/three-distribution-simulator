"""Build research/parameter_evidence.csv from reviewed public sources.

Only numbers actually retrieved from the listed page are recorded. Items that
could not be verified are marked UNVERIFIED and carry no reference value.
This is a research artifact; it does not set production defaults.
"""

import csv
from pathlib import Path

CHECKED = "2026-12-19"
NBS24 = "https://www.stats.gov.cn/sj/zxfb/202502/t20250228_1958817.html"
NBS25 = "https://www.stats.gov.cn/sj/zxfb/202602/t20260228_1962662.html"
NBS23 = "https://www.stats.gov.cn/sj/zxfb/202402/t20240228_1947915.html"
NBS23_INCOME = "https://www.gov.cn/lianbo/bumen/202401/content_6926492.htm"
MCA24Q4 = "https://www.mca.gov.cn/mzsj/tjsj/2024/2024dssjdtjsj.htm"
CENSUS7 = "https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/html/fu03b.pdf"
TAX_TABLE = "https://gtm-cn-uqm3dbhc20k.guangdong.chinatax.gov.cn/gdsw/fssw_nsrxt_kjxz/2025-10/09/content_b02be06c906e46bca00673beb9e7783a.shtml"
DONATION99 = "http://shanghai.chinatax.gov.cn/gate/big5/shanghai.chinatax.gov.cn/zcfw/zcfgk/grsds/202001/t451944.html"
CHARITY_LAW = "https://flk.npc.gov.cn/detail?title=%E4%B8%AD%E5%8D%8E%E4%BA%BA%E6%B0%91%E5%85%B1%E5%92%8C%E5%9B%BD%E6%85%88%E5%96%84%E6%B3%95&id=ff8081818d6a4639018df3f1fc7e122d"
CHARITY_REPORT = "https://www.charityalliance.org.cn/ds/2505ace921.html"
PKU_GIVING = "https://nsd.pku.edu.cn/docs/2025-12/221cbc295f204b6595aaf47c6911764e.pdf"
CHFS_BOOK = "https://mp.weixin.qq.com/s?__biz=MjM5ODA1MTEwNQ==&mid=2650798098&idx=1&sn=60c11043568073f07a066e0f69f59f60"
UBS_GWR = "https://www.ubs.com/global/en/wealth-management/insights/global-wealth-report-clients/_jcr_content/mainpar/toplevelgrid_1624439615/col1/accordion/accordionsplit_copy_1342444065/innergrid/xcol1/textimage_copy.1827299560.file/dGV4dD0vY29udGVudC9kYW0vYXNzZXRzL3dtL2dsb2JhbC93ZWFsdGgtcmVwb3J0L2NoaW5hLWhrLXNhci10YWl3YW4tZW4tZ3dyLWZhY3RzaGVldC5wZGY=/china-hk-sar-taiwan-en-gwr-factsheet.pdf"
KAIFENG23 = "http://221.176.159.209:9001/kfstjjwz/ctjnj/1938413283481948160/kT3xxGWp.pdf"
KAIFENG24 = "http://tjj.kaifeng.gov.cn/kfstjjwz/ctjnj/2010879876465225728/kellPMrN.pdf"
PDS24 = "https://tjj.pds.gov.cn/upload/files/2026/2/%e5%b9%b3%e9%a1%b6%e5%b1%b1%e7%bb%9f%e8%ae%a1%e5%b9%b4%e9%89%b4%e2%80%942025.pdf"
TONGLING23 = "https://tl.gov.cn/tlsrmzf/tjnj/1887709451706490880/DpGP4eEi.pdf"
GOV_FINAL_CONSUMPTION = "http://www.gov.cn/lianbo/bumen/202409/content_6974986.htm"
RUC_PAPER = "http://jjll.ruc.edu.cn/attached/file/20251219/20251219_131714_233.pdf"

ROWS = []

def add(**kw):
    base = {
        "id": "", "name_cn": "", "model_value": "", "teacher_recommendation": "",
        "reference_value": "", "unit": "", "survey_year": "", "population": "",
        "source": "", "url": "", "table_or_page": "", "doi": "",
        "applicable": "", "direct_use": "", "transformation": "",
        "evidence_grade": "", "teaching_candidate": "", "open_question": "",
        "checked_at": CHECKED, "status": "SOURCE_VERIFIED",
    }
    base.update(kw)
    ROWS.append(base)

# --- National income and consumption (NBS) ---
add(id="income_mean_2024", name_cn="全国居民人均可支配收入", reference_value="41314",
    unit="元/人/年", survey_year="2024", population="全国居民",
    source="国家统计局《2024年国民经济和社会发展统计公报》", url=NBS24,
    table_or_page="第九节 居民收入消费和社会保障",
    applicable="indirect", direct_use="否：人均值，需按家庭规模换算",
    transformation="×家庭人数；仅作总量核对，不能直接生成逐户分布",
    evidence_grade="A", teaching_candidate="家庭初始收入均值锚点",
    open_question="家庭规模与就业人数分布")
add(id="income_median_2024", name_cn="全国居民人均可支配收入中位数", reference_value="34707",
    unit="元/人/年", survey_year="2024", population="全国居民", source="同上", url=NBS24,
    table_or_page="第九节", applicable="indirect", direct_use="否：需收入分布假设",
    transformation="用于对数正态/分位数拟合的集中趋势参数", evidence_grade="A",
    teaching_candidate="收入分布拟合锚点", open_question="组内分布族")
for label, value in (("低收入组", "9542"), ("中间偏下收入组", "21608"),
                     ("中间收入组", "33925"), ("中间偏上收入组", "53359"),
                     ("高收入组", "98809")):
    add(id="income_quintile_2024_" + label, name_cn="全国居民五等份" + label + "人均可支配收入",
        reference_value=value, unit="元/人/年", survey_year="2024", population="全国居民",
        source="同上", url=NBS24, table_or_page="第九节（五等份分组）",
        applicable="indirect", direct_use="否：老师五档比例不是20%五等份",
        transformation="仅作收入水平与形状校准；不得机械替代老师五档结构",
        evidence_grade="A", teaching_candidate="收入分布分位锚点",
        open_question="五档比例与阈值（老师已给区间）")
add(id="consumption_mean_2024", name_cn="全国居民人均消费支出", reference_value="28227",
    unit="元/人/年", survey_year="2024", population="全国居民",
    source="同上", url=NBS24, table_or_page="第九节", applicable="direct",
    direct_use="可作全国平均消费水平核对", transformation="÷人均可支配收入得平均消费倾向",
    evidence_grade="A", teaching_candidate="消费水平校验", open_question="分收入组消费率")
add(id="apc_national_2024", name_cn="全国居民平均消费倾向（消费/可支配收入）",
    reference_value="0.683", unit="比率", survey_year="2024", population="全国居民",
    source="国家统计局2024公报数据计算", url=NBS24, table_or_page="28227/41314",
    applicable="direct", direct_use="可作总量一致性校验",
    transformation="28227÷41314=0.6832", evidence_grade="A",
    teaching_candidate="分档消费率加权后应接近0.68（按收入份额加权）",
    open_question="模型资源口径不含转移收入，需说明差异")
add(id="income_mean_2025", name_cn="全国居民人均可支配收入", reference_value="43377",
    unit="元/人/年", survey_year="2025", population="全国居民",
    source="国家统计局《2025年国民经济和社会发展统计公报》", url=NBS25,
    table_or_page="第九节", applicable="indirect", direct_use="否：人均值",
    transformation="同2024", evidence_grade="A", teaching_candidate="最新水平校核",
    open_question="统计口径年度可比性")
add(id="consumption_mean_2025", name_cn="全国居民人均消费支出", reference_value="29476",
    unit="元/人/年", survey_year="2025", population="全国居民", source="同上", url=NBS25,
    table_or_page="第九节", applicable="direct", direct_use="可作最新水平校核",
    transformation="÷43377=0.6795", evidence_grade="A", teaching_candidate="消费水平校验",
    open_question="-")
for label, value in (("低收入组", "10150"), ("中间偏下收入组", "22702"),
                     ("中间收入组", "35536"), ("中间偏上收入组", "55586"),
                     ("高收入组", "103778")):
    add(id="income_quintile_2025_" + label, name_cn="全国居民五等份" + label + "人均可支配收入",
        reference_value=value, unit="元/人/年", survey_year="2025", population="全国居民",
        source="同上", url=NBS25, table_or_page="第九节（五等份分组）",
        applicable="indirect", direct_use="否：非老师五档", transformation="分位锚点",
        evidence_grade="A", teaching_candidate="收入形状锚点", open_question="-")
add(id="apc_national_2025", name_cn="全国居民平均消费倾向", reference_value="0.680",
    unit="比率", survey_year="2025", population="全国居民", source="同上", url=NBS25,
    table_or_page="29476/43377", applicable="direct", direct_use="总量校验",
    transformation="29476÷43377=0.6795", evidence_grade="A",
    teaching_candidate="加权消费率校核", open_question="-")

# --- Income sources ---
for name, value, share in (("工资性收入", "22053", "56.2%"), ("经营净收入", "6542", "16.7%"),
                           ("财产净收入", "3362", "8.6%"), ("转移净收入", "7261", "18.5%")):
    add(id="income_source_2023_" + name, name_cn="全国居民人均" + name, reference_value=value,
        unit="元/人/年", survey_year="2023", population="全国居民",
        source="国家统计局《2023年居民收入和消费支出情况》", url=NBS23_INCOME,
        table_or_page="按收入来源分（占比" + share + "）", applicable="indirect",
        direct_use="否：模型只含劳动与财产两项",
        transformation="劳动≈工资+经营；财产≈8.6%；转移不在模型收入内，需说明缺口",
        evidence_grade="A", teaching_candidate="劳动/财产收入结构锚点",
        open_question="模型是否加入转移收入")

# --- Consumption components 2023 ---
for name, value, share in (("食品烟酒", "7983", "29.8%"), ("衣着", "1479", "5.5%"),
                           ("居住", "6095", "22.7%"), ("生活用品及服务", "1526", "5.7%"),
                           ("交通通信", "3652", "13.6%"), ("教育文化娱乐", "2904", "10.8%"),
                           ("医疗保健", "2460", "9.2%"), ("其他用品及服务", "697", "2.6%")):
    add(id="consumption_item_2023_" + name, name_cn="全国居民人均" + name + "消费支出",
        reference_value=value, unit="元/人/年", survey_year="2023", population="全国居民",
        source="同上", url=NBS23_INCOME, table_or_page="居民消费支出构成（占比" + share + "）",
        applicable="indirect", direct_use="可用于推导基本消费下限（需定义）",
        transformation="基本消费=食品+衣着+居住+基本医疗（+部分交通）",
        evidence_grade="A", teaching_candidate="最低消费构成参考",
        open_question="哪些项目计入最低消费")

# --- Minimum living standard ---
add(id="mls_urban_2024", name_cn="城市低保平均保障标准", reference_value="798.1",
    unit="元/人·月", survey_year="2024", population="城市低保对象625.1万人",
    source="民政部2024年4季度民政统计数据", url=MCA24Q4,
    table_or_page="社会救助-城市最低生活保障", applicable="indirect",
    direct_use="仅作最低消费的下界参照，不能等同实际最低消费",
    transformation="×12=9577元/人/年；再按家庭人数或等价规模换算",
    evidence_grade="A", teaching_candidate="最低消费下界", open_question="最低消费口径")
add(id="mls_rural_2024", name_cn="农村低保平均保障标准", reference_value="593.9",
    unit="元/人·月", survey_year="2024", population="农村低保对象3361.5万人",
    source="同上", url=MCA24Q4, table_or_page="社会救助-农村最低生活保障",
    applicable="indirect", direct_use="仅下界参照", transformation="×12=7127元/人/年",
    evidence_grade="A", teaching_candidate="最低消费下界", open_question="城乡差异处理")

# --- Household size ---
add(id="household_size_2020", name_cn="平均家庭户规模", reference_value="2.62",
    unit="人/户", survey_year="2020", population="全国家庭户",
    source="第七次全国人口普查公报（第二号）", url=CENSUS7, table_or_page="三、户别人口",
    applicable="direct", direct_use="可作家庭人数分布均值锚点",
    transformation="模型人数1-4；建议均值≈2.6，分布偏小家庭",
    evidence_grade="A", teaching_candidate="家庭人数分布锚点", open_question="人数分布")

# --- Wealth ---
add(id="wealth_mean_chfs_2023", name_cn="家庭户均总资产（CHFS）",
    reference_value="", unit="", survey_year="", population="",
    source="《中国家庭金融研究（2023）》（西南财经大学出版社，ISBN 978-7-5504-7310-2）公开介绍提到户均总资产118.2万元，本轮未取得可公开核对的官方页面",
    url="", table_or_page="", applicable="no", direct_use="否：待向CHFS核对",
    transformation="如采用，仅作总资产均值锚点", evidence_grade="E",
    teaching_candidate="暂用UBS人均财富量级对照",
    open_question="家庭总资产/净资产中位数、住房占比、负债分布",
    status="UNVERIFIED")
add(id="wealth_mean_ubs_2023", name_cn="成年人人均财富均值（UBS）", reference_value="79747",
    unit="美元/成人", survey_year="2023", population="中国大陆成年人",
    source="UBS Global Wealth Report 2024 – Mainland China factsheet", url=UBS_GWR,
    table_or_page="Key findings / wealth pyramid 2023",
    applicable="indirect", direct_use="否：按成人、美元，需换算",
    transformation="×汇率≈7.1；×成人人数；仅作量级对照",
    evidence_grade="B", teaching_candidate="财富量级对照",
    open_question="家庭口径与汇率年份")
add(id="wealth_median_ubs_2023", name_cn="成年人人均财富中位数（UBS）", reference_value="27464",
    unit="美元/成人", survey_year="2023", population="中国大陆成年人",
    source="同上", url=UBS_GWR, table_or_page="Key findings",
    applicable="indirect", direct_use="否：按成人，需换算",
    transformation="×汇率；与均值比≈2.9，用于分布尾部假设",
    evidence_grade="B", teaching_candidate="财富分布偏度锚点",
    open_question="家庭净资产中位数")

# --- Tax law ---
add(id="basic_deduction_60000", name_cn="综合所得基本减除费用", reference_value="60000",
    unit="元/人/年", survey_year="2019起", population="居民个人（按纳税人）",
    source="个人所得税税率表（综合所得）注1（广东省税务局）", url=TAX_TABLE,
    table_or_page="税率表一 注1", applicable="direct",
    direct_use="是，但模型是家庭Agent，需决定按户还是按人",
    transformation="文件按户使用需说明教学简化；按人需就业人数",
    evidence_grade="A", status="SOURCE_VERIFIED",
    teaching_candidate="按户60000（教学简化，需老师确认）",
    open_question="按户/按人；多就业者家庭")
for idx, (upper, rate) in enumerate((("36000", "3%"), ("144000", "10%"), ("300000", "20%"),
                                    ("420000", "25%"), ("660000", "30%"),
                                    ("960000", "35%"), ("超过960000", "45%")), start=1):
    add(id=f"tax_bracket_{idx}", name_cn=f"综合所得第{idx}级（现行）",
        reference_value=upper, unit="元/年（应纳税所得额）", survey_year="2019起",
        population="居民个人", source="同上", url=TAX_TABLE,
        table_or_page=f"税率表一 第{idx}级（税率{rate}）", applicable="reference_only",
        direct_use="否：老师税率5/10/20/30/35与现行3/10/20/25/30/35不同",
        transformation="仅门槛位置可参考；税率必须用老师版本",
        evidence_grade="A", teaching_candidate="门槛3.6/14.4/30/42万（待确认）",
        open_question="是否只借门槛、不借税率")
add(id="donation_deduction_limit_30pct", name_cn="个人公益捐赠税前扣除限额",
    reference_value="30%", unit="应纳税所得额比例", survey_year="2019起",
    population="居民个人", source="财政部 税务总局公告2019年第99号", url=DONATION99,
    table_or_page="第三条（综合/经营/分类所得30%）", applicable="direct",
    direct_use="是，但它是扣除限额，不是捐赠额上限",
    transformation="仅限制可扣除额；超过部分个人不得结转（除全额扣除规定）",
    evidence_grade="A", teaching_candidate="作为可扣除上限开关，默认不额外限制",
    open_question="是否采用30%扣除限额")
add(id="charity_admin_fee_10pct", name_cn="公开募捐资格基金会年度管理费用上限",
    reference_value="10%", unit="当年总支出比例", survey_year="2023修订",
    population="具有公开募捐资格的基金会", source="《中华人民共和国慈善法》第六十一条",
    url=CHARITY_LAW, table_or_page="第六十一条", applicable="reference_only",
    direct_use="否：适用于基金会，不是个人捐赠固定费率",
    transformation="仅作公益账户管理费上限情景；模型默认0管理费更简洁",
    evidence_grade="A", teaching_candidate="0管理费基线，10%敏感性",
    open_question="公益账户是否收费")

# --- Donation statistics ---
add(id="donation_total_2023", name_cn="慈善捐赠总额（社会组织+红十字会）",
    reference_value="1510", unit="亿元", survey_year="2023", population="全国",
    source="《中国慈善捐赠2024》（清华大学公益慈善研究院/易善数据）",
    url=CHARITY_REPORT, table_or_page="2023年度捐赠总额", applicable="indirect",
    direct_use="否：总量不能转成高收入家庭捐赠率",
    transformation="仅作宏观背景；个人捐赠339亿占22.42%",
    evidence_grade="B", teaching_candidate="捐赠规模背景", open_question="高收入家庭捐赠率")
add(id="donation_individual_share_2023", name_cn="个人捐赠占比", reference_value="22.42%",
    unit="占捐赠总额", survey_year="2023", population="全国",
    source="同上", url=CHARITY_REPORT, table_or_page="自然人捐赠339亿元，占22.42%",
    applicable="indirect", direct_use="否：占比不是家庭捐赠率",
    transformation="不能推出5%-10%家庭捐赠率", evidence_grade="B",
    teaching_candidate="5%教学候选（D级假设）", open_question="捐赠率取值")
add(id="donation_participation_2025", name_cn="公众钱款捐赠参与率", reference_value="52.1%",
    unit="受访公众比例", survey_year="2025", population="全国抽样17827份",
    source="北京大学国发院《中国公众捐赠调研报告（2025）》", url=PKU_GIVING,
    table_or_page="2025关键数据-捐赠比例", applicable="indirect",
    direct_use="否：参与率不是捐赠额/收入比",
    transformation="可作为“参与广度”背景，不能当捐赠率", evidence_grade="B",
    teaching_candidate="背景参考", open_question="高收入户参与率与金额分布")
add(id="donation_median_2025", name_cn="人均捐赠金额中位数区间", reference_value="100-499",
    unit="元/人/年", survey_year="2025", population="捐赠公众",
    source="同上", url=PKU_GIVING, table_or_page="2025关键数据-捐赠规模",
    applicable="indirect", direct_use="否：全体公众口径，非高收入户",
    transformation="仅作量级参考", evidence_grade="B", teaching_candidate="背景参考",
    open_question="高收入户捐赠额分布")

# --- Local quintile consumption (B/C grade, local representativeness) ---
add(id="consumption_quintile_pds_2024", name_cn="平顶山市全体居民五等份人均消费支出",
    reference_value="17199/19759/23539/33329/37068", unit="元/人/年", survey_year="2024",
    population="平顶山市全体居民（地方统计）",
    source="《平顶山统计年鉴2025》表（居民收支）", url=PDS24, table_or_page="按收入五等份分组",
    applicable="indirect", direct_use="否：地方样本，不能代表全国",
    transformation="用于观察组间APC形状；与当地收入相除得APC",
    evidence_grade="B", teaching_candidate="消费率形状参考",
    open_question="全国分收入组消费支出（统计年鉴未公开该表）")
add(id="consumption_quintile_kf_2024", name_cn="开封市全体居民五等份人均消费支出",
    reference_value="13160/15994/21024/28496/35922", unit="元/人/年", survey_year="2024",
    population="开封市全体居民（地方统计）", source="同上（2024年表）", url=KAIFENG24,
    table_or_page="11-8 全体居民年人均生活消费支出（2024年）",
    applicable="indirect", direct_use="否：地方样本", transformation="APC形状参考",
    evidence_grade="B", teaching_candidate="消费率形状参考", open_question="全国口径")

# --- Final consumption rate (macro) ---
add(id="final_consumption_rate_2023", name_cn="最终消费支出/GDP（最终消费率）",
    reference_value="55.6%", unit="占GDP", survey_year="2023", population="全国",
    source="国家统计局“新中国75年经济社会发展成就系列报告之八”（2023最终消费支出701361亿元）",
    url=GOV_FINAL_CONSUMPTION, table_or_page="消费需求部分",
    applicable="reference_only", direct_use="否：宏观居民消费率≠家庭消费率",
    transformation="不能直接当家庭消费率或APC", evidence_grade="A",
    teaching_candidate="仅背景", open_question="勿混用口径")

# --- Unverified items (explicitly no numbers) ---
add(id="household_debt_distribution", name_cn="家庭负债分布（参与率/负债率）",
    reference_value="", unit="", survey_year="", population="",
    source="CHFS相关报告未能从官方可核对页面取得具体数值",
    url="", table_or_page="", applicable="no", direct_use="否",
    transformation="", evidence_grade="E", teaching_candidate="暂用老师已确认的30%固定资产负债基准",
    open_question="负债参与率/负债率分布", status="UNVERIFIED")
add(id="income_wealth_joint_distribution", name_cn="收入-财富联合分布",
    reference_value="", unit="", survey_year="", population="",
    source="CHFS/CFPS具备联合变量，但本轮未取得可公开核对的汇总表",
    url="", table_or_page="", applicable="no", direct_use="否",
    transformation="", evidence_grade="E",
    teaching_candidate="用分位锚点+秩相关假设合成，明确标注假设",
    open_question="联合分布/相关系数", status="UNVERIFIED")
add(id="high_income_donation_rate", name_cn="高收入家庭捐赠率（捐赠/收入）",
    reference_value="", unit="", survey_year="", population="",
    source="未找到公开官方统计或同行评审估计",
    url="", table_or_page="", applicable="no", direct_use="否",
    transformation="", evidence_grade="E", teaching_candidate="5%-10%仅作教学敏感性",
    open_question="捐赠率取值", status="UNVERIFIED")

FIELDS = list(ROWS[0].keys())
out = Path(__file__).resolve().parents[1] / "research" / "parameter_evidence.csv"
out.parent.mkdir(exist_ok=True)
with out.open("w", encoding="utf-8", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(ROWS)
print("wrote", out, "rows", len(ROWS))
