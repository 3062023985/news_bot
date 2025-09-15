import smtplib
import schedule
import logging
import log
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime, time
import judgment
import get_news
import reget_scoring
import recommend_stock
import os
import reason_recommend_stock
import txt
import re
import json
import akshare as ak
import pandas as pd
import re
import dashscope
from dashscope import Generation
import  config
import bk
import htmll
import htmll2
from datetime import datetime, timedelta
import os, re, json, requests, time, pathlib
import config
import os
import json
from html import escape
import re

import re
from html import escape
import wx2
def render_news_html(df_body_dict, time1, time2, title="高分新闻摘要", summary_html="", remark_excerpt_len=160):
    """把 df_body_dict 渲染成 HTML 字符串：表格含备注摘要，下面附“备注全文”分节。"""
    style = """
    <style>
      body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',Arial,sans-serif;line-height:1.7;}
      .wrap{max-width:900px;margin:0 auto;padding:16px 12px;}
      h1{font-size:20px;margin:0 0 12px;}
      .meta{color:#666;margin-bottom:16px;}
      table{border-collapse:collapse;width:100%;font-size:14px;}
      th,td{border:1px solid #e5e7eb;padding:8px;vertical-align:top;}
      th{background:#f8fafc;text-align:left;white-space:nowrap;}
      .score{font-weight:600;}
      .badge{display:inline-block;padding:2px 6px;border-radius:6px;border:1px solid #d1d5db;font-size:12px;margin-right:6px;margin-bottom:4px;}
      .link a{word-break:break-all;text-decoration:none;}
      .footer{color:#777;margin-top:18px;font-size:12px;}
      .section{margin-top:18px;}

      /* 新：让综合推荐更易读 */
      .summary .remark p{margin:6px 0 8px;}
      .summary .remark ul{margin:6px 0 8px 1.2em; padding:0;}
      .summary .remark li{margin:2px 0 4px; line-height:1.7;}
      .summary h2{margin-bottom:6px;}
      /* 如需两栏排版，解除下一行注释即可 */
      /* .summary .remark{column-count:2; column-gap:24px;} */

      .remarks-full .remark{white-space:pre-wrap;border:1px solid #eee;background:#fafafa;padding:10px;border-radius:8px;}
      .remarks-full h3{margin:12px 0 6px;font-size:16px;}
      .muted{color:#6b7280;}
    </style>
    """

    def _badges(rec_val):
        if isinstance(rec_val, list):
            tags = []
            for item in rec_val:
                sym = escape(str(item.get("symbol","")))
                name = escape(str(item.get("name","")))
                if sym or name:
                    tags.append(f"<span class='badge'>{sym}{':' if sym and name else ''}{name}</span>")
            return " ".join(tags) if tags else "无推荐"
        return escape(str(rec_val)) if rec_val else "无推荐"

    def _excerpt(txt, limit):
        if not txt:
            return ""
        s = re.sub(r"\s+", " ", str(txt)).strip()
        return s if len(s) <= limit else s[:limit] + "…"

    # ✨ 新：把 summary 拆成段落或要点列表
    def _render_summary(summary_text, para_len=160):
        if not summary_text:
            return ""

        s = str(summary_text).replace("\r\n", "\n").replace("\r", "\n").strip()

        # 1) 若是“清单式”文本（- 、• 、数字序号开头）→ 转成 <ul>
        lines = [ln.strip() for ln in s.split("\n") if ln.strip()]
        bullet_like = sum(
            1 for ln in lines
            if ln.startswith(("-", "•", "·", "*", "—", "–"))
               or re.match(r"^\d+[.)、]\s*", ln)
        ) >= 2
        if bullet_like:
            lis = []
            for ln in lines:
                ln = re.sub(r"^\d+[.)、]\s*", "", ln)           # 去掉“1. ”“1) ”“1、”
                ln = re.sub(r"^[-•·*—–]\s*", "", ln)            # 去掉前导符号
                lis.append(f"<li>{escape(ln)}</li>")
            return "<div class='section summary'><h2>综合推荐</h2><div class='remark'><ul>" + "".join(lis) + "</ul></div></div>"

        # 2) 普通长段落 → 按句子拼为多个 <p>，避免一大坨
        #   中文句号/叹号/问号 + 英文 .!? 进行切分
        sentences = [seg.strip() for seg in re.split(r'(?<=[。！？!?])\s+', s) if seg.strip()]
        paras, buf = [], ""
        for sen in sentences:
            # 控制每段长度，避免超长
            if len(buf) + len(sen) <= para_len:
                buf += sen
            else:
                if buf:
                    paras.append(buf)
                buf = sen
        if buf:
            paras.append(buf)

        html_paras = "".join(f"<p>{escape(p)}</p>" for p in paras)
        return "<div class='section summary'><h2>综合推荐</h2><div class='remark'>" + html_paras + "</div></div>"

    # 表格行（备注显示摘要）
    rows = []
    for i, rec in enumerate(df_body_dict, start=1):
        score     = escape(str(rec.get("分数","")))
        pub       = escape(str(rec.get("发布时间","")))
        title_txt = escape(str(rec.get("标题","")))
        link      = escape(str(rec.get("链接","")))
        rec_html  = _badges(rec.get("推荐"))
        #remark_excerpt = escape(_excerpt(rec.get("备注",""), remark_excerpt_len))

        rows.append(f"""
        <tr style="font-size:10px; line-height:1.4;">
          <td>{i}</td>
          <td class="score">{score}</td>
          <td>{pub}</td>
          <td>{title_txt}</td>
          <td>{rec_html}</td>
          <td>{link}</a></td>
          
        </tr>
        """)
    # <td>{remark_excerpt if remark_excerpt else '<span class="muted">（无）</span>'}</td>
    #<td class="link"><a href="{link}" target="_blank" rel="noreferrer">打开原文</a></td>
    # ✅ 改这里：把原来的 summary_block 替换成分段后的版本
    summary_block = _render_summary(summary_html)

    # 备注全文区
    remark_blocks = []
    for i, rec in enumerate(df_body_dict, start=1):
        full = str(rec.get("备注","")).rstrip()
        if full:
            remark_blocks.append(
                f"<h3>新闻 {i} 备注（全文）</h3><div class='remark'>{escape(full)}</div>"
            )
    remarks_full_section = (
        f"<div class='section remarks-full'><h2>备注全文</h2>{''.join(remark_blocks)}</div>"
        if remark_blocks else ""
    )

    return f"""<!doctype html>
<html><head><meta charset="utf-8">{style}</head>
<body>
  <div class="wrap">
    <h1>{escape(title)}</h1>
    <div class="meta">{escape(str(time1))} — {escape(str(time2))}</div>

    <table>
      <thead>
        <tr style="font-size:10px; line-height:1.3;">
         <th>#</th><th>分数</th><th>时间</th><th>标题</th><th>推荐</th><th>链接</th></tr>
      </thead>
      <tbody>
        {''.join(rows)}
      </tbody>
    </table>

    {summary_block}
    {remarks_full_section}

    <div class="footer">自动生成 · 如有格式差异，可能是邮箱客户端渲染所致</div>
  </div>
</body></html>"""

dashscope.api_key = config.API_KEY


def get_related_stocks(title, summary):
    prompt = f"""
    你是一位资深的短期投资分析师，专注于阿尔法策略，擅长通过新闻事件分析A股、港股和美股股票的短期波动机会。你的任务是根据以下新闻内容，分析哪些**A股、港股、美股**上市公司股票最有可能因这条新闻在**短期内（几天到几周内）**产生显著的股价波动。请根据新闻内容，选出**1到5个**最有可能受影响的股票代码，并简明地给出选择这些股票的原因。

    新闻标题：{title}  
    新闻摘要：{summary}

    请注意：
    - **你必须返回相关的股票代码列表**，例如 ["600111",  "00011.HK", "AAPL"]，并且**这些股票代码必须与新闻内容直接相关**。你不能返回不相关的股票。
    - 每个股票代码与新闻内容紧密相关，特别是从短期内的市场反应角度，分析其上涨潜力。
    - **如果新闻没有明确提到相关股票或行业，或者无法确定具体受影响的个股，必须确保返回至少一个相关股票代码**，而不是返回空列表。确保返回的每个股票代码都是有根据的，并且尽量确保分析不依赖于新闻的模糊性。

    ### 短期投资分析要点：
    1. **事件驱动因素**：评估新闻中提到的公司事件（如业绩预告、财报超预期、重大合作、并购重组等），这些事件通常会在短期内显著影响相关公司股价。请重点关注能够触发短期资金流入的事件，尤其是那些可能引发市场情绪变化的具体消息。
    2. **政策与行业趋势**：新闻中涉及的政策变动、行业法规、市场热点或利好消息。短期内，行业或政策变化可能迅速吸引资金流入某些特定板块或公司，推动其股价上行。请考虑政策或市场趋势的即时反应。
    3. **市场情绪与资金流动**：根据新闻内容分析，投资者情绪或市场心理变化可能会在短期内对某些股票产生影响。请判断新闻是否引发了投资者的乐观情绪或恐慌情绪，进而推测资金流向。
    4. **技术面与股价动能**：结合技术面分析，判断股票是否存在突破关键技术位的潜力，或是已经出现了显著的资金大规模流入，推动股价向上突破。分析技术指标如K线图、成交量、相对强弱指数（RSI）等，评估是否具备短期上涨动能。
    5. **潜在市场异动**：考虑到短期交易的特性，新闻中可能涉及的市场异动、突发事件或特定情境（例如突如其来的竞标、监管公告、并购或战略调整等）对个股的影响。识别那些可能因事件影响而在短期内出现强烈股价波动的公司。

    ### 特别说明：
    - 你的分析必须专注于**短期内可能大幅上涨的A股、港股、美股股票**，即那些因特定新闻事件而可能出现显著异动的个股。
    - 基于**阿尔法策略**的分析需要将资金流向、技术面、市场情绪等因素结合，精确识别出最有可能在短期内实现超额收益的公司。
    - **你必须确保每个返回的股票代码都与新闻内容直接相关**，并且**不能返回不相关的股票**，即使是短期内可能上涨的其他股票也不应列入。
    - **如果新闻没有足够的细节或背景信息来确定受影响的股票代码，返回至少一个相关的股票代码**，而不能返回空列表。你可以推测市场反应或者提供有潜力的股票代码，确保返回的代码有实际的理由支持。

    **最终要求：**
    - 返回**1到5个相关股票的股票代码**（格式：["600111", "00011.HK", "AAPL"]）注意我是说格式长这样，不是让你输出这个4个股票。这些股票代码必须直接与新闻内容相关，符合上述分析要点。
    - 每个股票的选择必须有明确的理由，尤其是与短期股价波动的具体新闻事件相关的分析。
    - **输出格式仅为股票代码列表**，请勿添加任何解释或附加内容，无论怎么样都必须至少返回一个代码，而且是正确的代码。**这些股票代码必须与新闻内容直接相关**。你不能返回不相关的股票。

    根据新闻内容，提供最具短期上涨潜力的股票代码列表，帮助投资者通过短期波动获得阿尔法收益。
    """

    try:
        response = Generation.call(
            model='qwen-plus',
            prompt=prompt,
            temperature=0.1
        )

        # 检查响应是否成功
        if response is None or not hasattr(response, 'output'):
            print("❌ API 响应为空或无效")
            log.log_to_file(err="❌ API 响应为空或无效")
            return []

        content = response.output.text.strip()
        print(f"🔹 API 原始响应: {content}")  # 调试用

        # 如果响应是 JSON 数组，直接解析
        if content.startswith('['):
            try:
                codes = json.loads(content)
                if isinstance(codes, list):
                    # 过滤出合法的6位A股代码、港股代码和美股代码
                    valid_codes = [
                        str(code).zfill(6) if re.match(r'(00|30|60|68)\d{4}', str(code)) else str(code).upper()
                        for code in codes
                        if re.match(r'(00|30|60|68)\d{4}', str(code))  # A股
                        or re.match(r'^\d{4,5}\.HK$', str(code))  # 港股（包含.HK后缀）
                        or re.match(r'^[A-Z]{1,5}$', str(code))  # 美股
                    ]
                    return valid_codes[:5]
            except json.JSONDecodeError:
                pass  # 继续用正则提取

        # 如果不是 JSON，用正则提取股票代码
        raw_codes = re.findall(r'\b\d{6}\b', content) + re.findall(r'\b\d{4,5}\.HK\b', content) + re.findall(r'\b[A-Z]{1,5}\b', content)
        valid_codes = [
            code for code in raw_codes
            if re.match(r'(00|30|60|68)\d{4}', code)  # A股
            or re.match(r'^\d{4,5}\.HK$', code)  # 港股（包含.HK后缀）
            or re.match(r'^[A-Z]{1,5}$', code)  # 美股
        ]
        return list(dict.fromkeys(valid_codes))[:5]  # 去重 + 限5个

    except Exception as e:
        print(f"❌ API 调用失败: {e}")
        log.log_to_file(f"❌ API 调用失败: {e}")
        return []


def email():
    num_news =20
    log.log_to_file(info='正在运行email_main')
    print('开始运行eamil')

    current_time = datetime.now()

    time_difference = timedelta(hours=7)
    # 增加8小时
    us_time = current_time + time_difference

    # 配置文件名：基于当前时间生成文件名
    input_csv = config.PATH_F+f"{us_time.strftime('%Y-%m-%d ')}positive_stock_news_with_scores.csv"

    # 读取 CSV 文件
    try:
        df = pd.read_csv(input_csv)


    except FileNotFoundError:
        print('错误')
        log.log_to_file(err=f'读取{input_csv}失败')
        us_time=current_time -timedelta(hours=24)
        input_csv = config.PATH_F+f"{us_time.strftime('%Y-%m-%d ')}positive_stock_news_with_scores.csv"
        df=pd.read_csv(input_csv)

    # 将 '发布时间' 列转换为 datetime 类型
    df['发布时间'] = pd.to_datetime(df['发布时间'])

    today_date = current_time.date()
    from datetime import time
    # 获取今天8点和1点的时间
    today_7am = datetime.combine(today_date, time(7, 0))
    today_1pm = datetime.combine(today_date, time(13, 0))
    today_11am = datetime.combine(today_date, time(11, 0))
    today_5pm = datetime.combine(today_date, time(17, 0))
    now = pd.Timestamp.now()+ pd.Timedelta(hours=8)
    yesterday = now - pd.Timedelta(days=1)



    # 判断当前时间是否在11点到1点之间
    if time(11, 0) <= current_time.time() <= time(13, 0):
        # 筛选出符合时间条件的数据
        df_filtered = df[(df['发布时间'] >= today_7am) & (df['发布时间'] <= today_1pm)]
        time1 =today_7am
        time2 =today_1pm






    # 判断当前时间是否在3点到5点之间
    elif time(15, 0) <= current_time.time() <= time(17, 0):
        # 筛选出符合时间条件的数据
        df_filtered = df[(df['发布时间'] >= today_11am) & (df['发布时间'] <= today_5pm)]
        time1 =today_11am
        time2 =today_5pm

    else:


        # 创建昨日下午4点和今日早上8点的时间戳
        yesterday_4pm = pd.Timestamp(yesterday.year, yesterday.month, yesterday.day, 16, 0, 0)
        today_8am = pd.Timestamp(now.year, now.month, now.day, 8, 0, 0)

        # 筛选出时间在昨天下午4点到今天早上8点之间的数据

        df_filtered = df[(df['发布时间'] >= yesterday_4pm) & (df['发布时间'] <= today_8am)]
        time1 =yesterday_4pm
        time2 =today_8am
    df_filtered = df_filtered.reset_index(drop=True)

    if len(df_filtered) <num_news:
        num_news = len(df_filtered)
    # 提取前10条数据
    df_filtered_top10 = df_filtered.head(num_news)
    if df_filtered_top10.empty:
        us_time = current_time - timedelta(hours=24)
        input_csv =config.PATH_F+ f"{us_time.strftime('%Y-%m-%d ')}positive_stock_news_with_scores.csv"
        df = pd.read_csv(input_csv)
        print('没有筛选')

        df_filtered_top10 = df.head(num_news)
    weekday_number = us_time.weekday()

    if weekday_number == 0 or weekday_number == 6 or len(df_filtered_top10) < num_news:
        df_filtered_top10 = df.head(num_news)

    df_filtered_top10['推荐代码'] = [None] * len(df_filtered_top10)

    for i in range(num_news):
        #获得推荐代码
        try:
            df_filtered_top10['推荐代码'].loc[i]= get_related_stocks(df_filtered_top10['标题'].iloc[i], df_filtered_top10['摘要'].iloc[i])
            print(i)
        except Exception as e:
            print(e)


    df_filtered_top10['推荐'] = [None] * len(df_filtered_top10)
    try:
        for i in range(num_news):
            if df_filtered_top10['推荐代码'][i] != []:
                df_filtered_top10['推荐'][i] = txt.get_stock_names2(df_filtered_top10['推荐代码'][i])
    except Exception as e:
        print(e)
        log.log_to_file(err=f'{e}')



    df_filtered_top10['发布时间']=pd.to_datetime(df_filtered_top10['发布时间'])

    df_filtered_top10['深度分析'] = [None] * len(df_filtered_top10)
    for i in range(num_news):
        if df_filtered_top10['推荐代码'][i] != []:
            try:
                df_filtered_top10.loc[i, '深度分析'] = reason_recommend_stock.select_reason(df_filtered_top10['推荐代码'][i], df_filtered_top10['标题'][i], input_csv).output.text
                print(f'h{i}')
            except Exception as e:
                df_filtered_top10['深度分析'][i]=None

    # 保存 CSV 文件
    df_filtered_top10.to_csv(config.PATH_F+'email_output.csv', index=False, encoding='utf-8')
    current_time = datetime.now()

    time_difference = timedelta(hours=8)
    # 增加8小时
    us_time = current_time + time_difference
    email_output_csv = f"{config.PATH_F}{us_time.strftime('%Y-%m-%d')}_email_output.csv"


    write_header = not os.path.exists(email_output_csv)

    df_filtered_top10.to_csv(
        email_output_csv,
        mode='a',  # 追加写
        header=write_header,  # 首次写入加表头
        index=False,
        encoding='utf-8-sig'
    )

    df_filtered_top10['股市上涨关联度评分'] = df_filtered_top10['股市上涨关联度评分'].apply(lambda x: str(int(x)))

    # 生成字典样式的邮件正文，包含 '发布时间'
    df_body_dict = []
    for i in range(len(df_filtered_top10)):
        record = {
            '分数': df_filtered_top10['股市上涨关联度评分'][i],
            '发布时间': df_filtered_top10['发布时间'][i].strftime('%m-%d-%H:%M'),
            '标题': df_filtered_top10['标题'][i],
            '推荐': df_filtered_top10['推荐'][i] if df_filtered_top10['推荐'][i] else '无推荐',
            '链接': df_filtered_top10['链接'][i],
            '摘要': df_filtered_top10['摘要'][i]
        }
        df_body_dict.append(record)

    # 构建字典样式的邮件正文
    df_body_text = '\n\n'.join([f"{idx + 1}. {str(record)}" for idx, record in enumerate(df_body_dict)])
    df_body_text = ""
    df_body_text += f"-----------------------------\n\n"
    try:
        b=bk.judgmantbk()
        df_body_text += f"{b}"
    except Exception as e:
        log.log_to_file(err=f'{e}')
    for idx, record in enumerate(df_body_dict):
        df_body_text += f"-----------------------------\n"

        df_body_text += f"新闻 {idx + 1}:\n"
        df_body_text += f"  分数: {record['分数']}\n"
        df_body_text += f"  标题: {record['标题']}\n"
        df_body_text += f"  发布时间: {record['发布时间']}\n"
        try:
            a=judgment.juge(record['推荐'],record['标题'],record['摘要'])
            df_body_dict[idx]['备注'] = a

            df_body_text += f"  备注: {a}\n"
        except Exception as e:
            log.log_to_file(err=f'{e}')

        try:
            df_body_text += f"  推荐代码:\n"
            for i in record['推荐']:
                df_body_text += f"    {i['symbol']}:{i['name']}\n"
        except Exception as e:
            df_body_text += f"  推荐: {record['推荐']}\n"
        df_body_text += f"  链接: {record['链接']}\n"
        df_body_text += f"-----------------------------\n\n"


    df_body_text += f"-----------------------------\n\n"


    filename =config.PATH_F+ "email_output.csv"  # 附件文件名
    df_body_text +=f"一下是综合推荐\n"
    try:
        df_body_text +=f"{txt.comprehensive(df_filtered_top10)}"
    except Exception as e:
        print(e)
        log.log_to_file(err=f'{e}')
    # 设置邮箱信息
    sender_email = config.SENDER_EMAIL
    receiver_emails =config.RECEIVER_EMAILS

    # 邮件主题和正文内容
    subject =f"打分最高的{num_news}条新闻"
    body = f"这是{time1}到{time2}打分最高的{num_news}条新闻，更多信息请看附件：\n\n{df_body_text}"


    # 创建邮件
    msg = MIMEMultipart()
    msg['From'] = sender_email
    msg['To'] = ", ".join(receiver_emails)  # 用逗号分隔收件人
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))
    # —— 生成 HTML 内容并保存为文件（文件名用北京时间 us_time） ——
    try:
        # 如果有 txt.comprehensive，就塞到“综合推荐”里；没有就留空
        summary_html = escape(txt.comprehensive(df_filtered_top10)) if 'txt' in globals() else ""
    except Exception as _:
        summary_html = ""

    html_content = render_news_html(
        df_body_dict,
        time1, time2,
        title=f"打分最高的{num_news}条新闻",
        summary_html=summary_html
    )

    # 保存为 HTML 文件（便于留档）
    html_filename = f"{config.PATH_F}{us_time.strftime('%Y-%m-%d_%H%M')}_email_report2.html"

    with open(html_filename, "w", encoding="utf-8") as f:
        f.write(html_content)
    try:
        wx2.wx_main(html_filename )

    except Exception as e:
        log.log_to_file(err=f'{e}')

    # —— 把 HTML 作为“附件”添加到邮件里（保持你的纯文本正文不变） ——
    html_attachment = MIMEText(html_content, "html", "utf-8")
    html_attachment.add_header(
        "Content-Disposition",
        "attachment",
        filename=os.path.basename(html_filename)
    )
    msg.attach(html_attachment)

    # 附件部分

    attachment = open(filename, "rb")  # 以二进制读取附件文件

    # 创建 MIMEBase 对象并添加附件
    part = MIMEBase('application', 'octet-stream')
    part.set_payload(attachment.read())
    encoders.encode_base64(part)  # 对附件进行 base64 编码

    # 设置附件头部
    part.add_header(
        "Content-Disposition",
        f"attachment; filename= {filename}",
    )

    # 将附件添加到邮件中
    msg.attach(part)

    # 关闭附件文件
    attachment.close()

    # 连接 SMTP 服务器并发送邮件
    try:
        with smtplib.SMTP_SSL("smtp.163.com", 465) as server:  # 使用 163 邮箱的 SMTP 服务器
            server.login(sender_email, config.EMAIL_KEY)  # 邮箱登录
            server.sendmail(sender_email, receiver_emails, msg.as_string())  # 发送邮件给多个收件人
            print("邮件发送成功！ | Email sent successfully.")
            log.log_to_file(info="邮件发送成功！ | Email sent successfully.")
    except Exception as e:
        print(f"邮件发送失败: {e} | Email sending failed: {e}")
        log.log_to_file(f"邮件发送失败: {e} | Email sending failed: {e}")

#更新新闻
#schedule.every(5).minutes.do(get_news.get_news_2)

# 进入循环，不断检查并运行定时任务



#schedule.every(5).minutes.do(reget_scoring.reget_scoring)
email()

schedule.every().day.at("07:40").do(htmll2.hh)
schedule.every().day.at("08:00").do(htmll.h)
schedule.every().day.at("07:25").do(reget_scoring.reget_scoring)
schedule.every().day.at("07:40").do(reget_scoring.get_bk)
schedule.every().day.at("07:55").do(email)
schedule.every().day.at("12:20").do(reget_scoring.reget_scoring)
schedule.every().day.at("12:40").do(email)
schedule.every().day.at("15:30").do(reget_scoring.reget_scoring)
schedule.every().day.at("15:50").do(email)

schedule.every().day.at("20:30").do(reget_scoring.reget_scoring)
schedule.every().day.at("21:00").do(email)
schedule.every(60).minutes.do(get_news.get_news_2)

# 进入循环，不断检查并运行定时任务
while True:

    schedule.run_pending()  # 执行待处理的定时任务
    import time
    time.sleep(30)
    import pandas as pd

    # 获取当前时间
    current_time2 = pd.Timestamp.now()

    # 判断是否在1点到1:30之间
    if current_time2.hour == 1 and 0 <= current_time2.minute < 30:
        break