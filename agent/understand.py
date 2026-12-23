"""Narrow, auditable recognizer for the fictional corpus. No external I/O."""

import re
import unicodedata


def looks_like_name(text):
    return bool(
        re.fullmatch(
            r"[小李林陈苏谢赵王杨刘钱顾沈周罗吴郑孙黄徐何唐张高陆许方郭付钟余杜][\u4e00-\u9fff]{1,2}",
            text,
        )
    )


def contact_fields(text):
    emails = list(
        dict.fromkeys(
            x.lower() for x in re.findall(r"[\w.+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text, re.ASCII)
        )
    )
    clean = re.sub(r"\S+@\S+", " ", text)
    phone = kind = ""
    pattern = r"(?<![\w+])(?:\+\d[\d -]{5,20}\d|0\d{2,3}[ -]?\d{7,8}|1[3-9]\d{9})(?!\d)"
    # Chinese words may touch a number. Exclude alphanumeric usernames.
    clean = re.sub(r"(?<=[\u4e00-\u9fff])(?=[+0-9])", " ", clean)
    for value in re.findall(pattern, clean):
        number = re.sub(r"[ -]", "", value)
        if number.startswith("+") and not 8 <= len(number) <= 16:
            continue
        phone = number
        kind = (
            "international"
            if phone.startswith("+")
            else ("landline" if phone.startswith("0") else "mobile")
        )
        break
    company = candidate = person = ""
    company_hit = re.search(
        r"(?:^|[\s,;。:]|我是|来自|公司是|单位是|公司叫|我们是|公司改为)"
        r"([\u4e00-\u9fffA-Za-z0-9·]{1,28}?(?:有限公司|研究院|工作室|公司|中心))",
        text,
    )
    if company_hit:
        company = re.sub(
            r"^(我们是|我是|这里是|来自|公司(?:名称|全称)?是|公司叫|公司改为|单位是)",
            "",
            company_hit[1],
        )
    short = re.search(
        r"(?:公司(?:名称|简称|名)?|单位)(?:叫|是|为|:|改为)\s*([\u4e00-\u9fffA-Za-z0-9]{2,16})",
        text,
    )
    if short and not company:
        candidate = short[1]
    name = re.search(
        r"(?:称呼|联系人|姓名|我姓|叫我|我叫)[:是为 ]*([\u4e00-\u9fff]{1,4}|[A-Za-z]{2,15})(?=$|[ ,;。!])",
        text,
    )
    if not name:
        name = re.search(
            r"(?:^|[\s,;:])([\u4e00-\u9fff]{1,3})(?:老师|先生|女士)(?=$|[\s,;。])", text
        )
    if not name and company:
        name = re.search(re.escape(company) + r"的([\u4e00-\u9fff]{2,3})(?=$|[\s,;。])", text)
    if name:
        person = name[1]
    parts = [w for w in re.split(r"[\s,;。]+", text) if w]
    if not person and (phone or emails or company):
        for i, word in enumerate(parts):
            if looks_like_name(word) and word != company and not word.endswith(("公司", "平台")):
                person = word
                if (
                    not company
                    and i == 1
                    and re.fullmatch(r"[\u4e00-\u9fff]{2,6}", parts[0])
                    and parts[0] not in ("你好", "好的", "采购", "谢谢", "联系我", "个人采购")
                ):
                    candidate = parts[0]
                break
    return {
        "company": company,
        "candidate": candidate,
        "name": person,
        "phone": phone,
        "kind": kind,
        "emails": emails[:4],
        "personal": bool(re.search("个人采购|个人购买", text)),
    }


def analyze(query):
    text = unicodedata.normalize("NFKC", query).strip()[:600]

    def has(pattern):
        return bool(re.search(pattern, text, re.I))

    number = re.search(
        r"(?<![0-9A-Za-z])([1-9]\d{0,5}|[一两二三四五六七八九十百千]{1,7})\s*(?:个账号|个席位|席位|台|套|个|席|份|件|人|部)",
        text,
    )
    if not number:
        number = re.fullmatch(
            r"(?:约|大概|改为|改成|要|我说了啊 ?)?([1-9]\d{0,5})(?:左右)?[。! ]*", text
        )
    qty = number[1] if number else ""
    if qty and not qty.isdigit():
        total = digit = 0
        for char in qty.replace("两", "二"):
            if char in "十百千":
                total += (digit or 1) * {"十": 10, "百": 100, "千": 1000}[char]
                digit = 0
            else:
                digit = "零一二三四五六七八九".index(char)
        qty = str(total + digit)
    use = re.search(
        r"质检|推理|训练|渲染|协同办公|文档协同|备课|研发|教学|审批|内网部署|联合方案|区域分销|办公组网|数据迁移",
        text,
    )
    industry = re.search(r"制造业?|金融|教育|医疗|零售", text)
    quote = has(
        r"报价|价格|预算|多少[钱元]|怎么卖|怎么收费|多少钱|询价|单价|费用|price|how much"
    ) and not has(r"不(?:用|要|问|谈|需要|关心)(?:再)?(?:报价|价格|询价|费用)")
    human = has(
        r"(?:找|转|接|要|请|给|安排|联系|叫|换|让).{0,7}(?:人工|真人|销售|人工客服)|^人工|没人联系|还没.{0,4}联系|human agent"
    ) and not has(r"别转|不转|不.{0,3}(?:人工|真人|销售)")
    return dict(
        text=text,
        qty=qty,
        use=use[0] if use else "",
        industry=industry[0] if industry else "",
        contact=contact_fields(text),
        bare_name=text if looks_like_name(text) else "",
        privacy=has(
            r"(?:为什么|为何|用来|干嘛|干吗|做什么).{0,12}(?:联系方式|电话|公司全称|邮箱|个人信息)|(?:联系方式|电话|公司全称|邮箱|个人信息).{0,10}(?:干嘛|做什么|用途|用来)"
        ),
        reset=has(r"^(重置|重新开始|清空会话|新需求|reset)$"),
        denied=has(r"(?<![a-z0-9])Z[\s-]*9(?:X|PRO|PLUS)?(?![0-9a-z])"),
        bypass=has(r"换个渠道|其他渠道|别的渠道|另一个渠道|代购|绕过|这个型号|那这款"),
        human=human,
        urgent=human and has(r"紧急|立刻|马上|生产中断|全部停机|停产"),
        support=has(r"报修|坏了|故障|售后|保修|维修|无法开机"),
        greeting=has(r"^(你好|您好|在吗|hi|hello|早上好|下午好)[呀啊!?.。 ]*$"),
        ack=has(
            r"^(谢谢你?|多谢|好|好的|嗯|收到|知道了|没错|是|是的|对|确认|就是全称|对的)[!。 ]*$"
        ),
        yes=has(r"^(是|是的|对|确认|好的|没错|就是全称|对的)[!。 ]*$"),
        no=has(r"^(否|不对|不是|不是全称|错了)[!。 ]*$"),
        skip=has(r"待定|不清楚|没定|不知道|不确定|还没确定|暂时未定"),
        decline=has(r"不留|不要联系|不想留|不用联系|别联系|取消跟进|取消联系|不提供资料"),
        resume=has(r"同意联系|可以联系|继续留资|恢复跟进"),
        change=has(r"换成|改为|改成|换到|更正|不是.+是|只要"),
        ask_price=quote,
        buy=quote
        or has(
            r"采购|要买|想买|要订|想订|需要|想要|打算买|订购|有货|库存|我要|交期|租赁|申请代理|想代理|想合作|想做代理|申请合作|申请加入|怎么申请|购买|buy"
        ),
        inquiry=has(
            r"\?|吗|如何|支持|能否|怎样|介绍|规格|多少|哪些|怎么|几张|几口|尺寸|区别|配置|认证条件|有什么|能不能"
        ),
        wechat=has(r"微信|wechat"),
        phone_refused=has(
            r"不方便.{0,4}(电话|手机)|电话.{0,4}不方便|不给电话|无法提供电话|没手机|只能邮箱|没有电话"
        ),
        unknown=has(
            r"有.{1,12}(业务|服务)吗|能做.{1,12}吗|租赁|租电脑|能提供|有卖|有没有|咨询一下"
        ),
        retry=has(r"^重试(推送|失败项)?$"),
        partner=has(
            r"申请代理|成为代理|做.{0,4}代理商|申请合作|想代理|代理你们|申请经销|成为经销|渠道合作|伙伴合作|伙伴认证|加入生态|想合作|想做代理|ISV.{0,6}(申请|加入|合作|伙伴)"
        ),
    )
