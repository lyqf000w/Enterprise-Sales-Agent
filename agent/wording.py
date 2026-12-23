"""Render one selected action. Never select a second action here."""


def render(plan, result):
    state = plan["state"]
    p = state.get("profile", {})
    need = state.get("need", {})
    item = state.get("item", "这个产品")
    name = p.get("name", "")
    title = (
        (name + "，" if name.startswith("小") or name.isascii() else name[0] + "老师，")
        if name
        else ""
    )
    pieces = []
    if plan["answer"]:
        pieces.append(plan["answer"])
    if plan["quote"]:
        pieces.append(
            "我暂时无法确认具体价格，可以先帮您梳理需求，再由负责这项业务的同事核价。"
            if plan["channel"] != "lite"
            else "演示资料不含报价，请向业务负责人核实。"
        )
    if plan["wechat"]:
        pieces.append("这里无法直接添加微信。")
    if result == "collect":
        labels = {
            "company": "公司全称",
            "name": "您的称呼",
            "phone": "联系电话（手机号或座机，海外企业请同时提供常用邮箱）",
            "email": "常用邮箱",
        }
        missing = plan["missing"]
        if len(missing) == 1:
            pieces.append("还请补充一下" + labels[missing[0]] + "。")
        else:
            pieces.append(
                "方便留下以下信息吗？\n"
                + "\n".join(f"{i}. {labels[k]}" for i, k in enumerate(missing, 1))
            )
    elif result == "ask_use":
        pieces.append(
            {
                "partner": "您更希望联合开发方案，还是做区域分销？",
                "review": "这项业务还需要内部核实。您希望解决什么问题？",
                "cloud": "您准备迁移哪些应用或数据？",
                "platform": "您希望在哪个场景使用知识检索？",
            }.get(state.get("route"), "您主要做模型训练、推理，还是其他任务？")
        )
    elif result == "ask_qty":
        prefix = "已记下您的行业信息。" if need.get("industry") else ""
        pieces.append(prefix + item + "预计需要多少" + state["unit"] + "？")
    elif result == "knowledge":
        pass
    else:
        messages = {
            "privacy": "联系方式只用于演示业务跟进流程。您可以不留资料，继续咨询产品。请勿填写真实信息。",
            "greet": "您好，想了解产品、选型还是采购流程？",
            "which": "您想了解哪款产品或哪类业务？",
            "empty": "请输入一个问题。",
            "scope": "这里专门解答青屿系列的问题，其他业务暂时超出服务范围。",
            "read_only": "这里提供演示产品问答，不收集联系方式，也不办理转接。",
            "compare": "青屿 X4 适合边缘推理，X8 更适合集中训练。您可以分别告诉我每款的需求。",
            "clarify": "您提到了多款产品。为了分开记录，请按产品分别提供需求。",
            "contact": "请通过网页的人工咨询入口联系值班同事（演示邮箱 help@example.invalid）。",
            "support": "请描述故障现象和设备型号，方便定位问题。这里不会自动发起转接。",
            "ack": "好的，需要补充时随时告诉我。",
            "reset": "已清空本次会话，可以开始新的咨询。",
            "decline": "好的，已暂停跟进并清空当前联系表单。您仍可继续咨询。",
            "paused": "跟进已暂停。如需重新登记，请说“恢复跟进”。",
            "restricted": "该型号不在可供范围内，也无法协助从其他渠道获取。",
            "confirm_company": title + "请确认“" + p.get("candidate", "") + "”是公司全称吗？",
            "waiting": "已记下其余资料，等您确认公司名称后再继续。",
            "created": title + "信息收到了。已在演示系统登记需求。",
            "updated": title + "已在演示系统更新需求。",
            "unchanged": "之前已登记这项需求，无需重复提交。",
            "connected": "已模拟建立服务群，交接摘要已附上。",
            "existing_group": "已建立演示服务群，可以在原群继续沟通。",
            "group_failed": "这次未能建立演示服务群，您可以稍后再请求人工协助。",
            "partial": "还有一项未送达。输入“重试”可只补发失败项。",
            "pending": "还有一项未送达，您可以输入“重试”。",
            "pending_change": "这次变更还未保存。请先输入“重试”补发失败项，再发送新的需求。",
            "no_pending": "没有需要补发的记录。",
        }
        pieces.append(messages[result])
    return "\n".join(pieces) or "请告诉我您关心的具体功能。"
