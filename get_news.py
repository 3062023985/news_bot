import os
import pandas as pd
import akshare as ak
from datetime import datetime, timedelta

import config
import log

def get_news_2():
    # 获取当前本地时间
    log.log_to_file(info='正在获取新闻')
    current_time = datetime.now()

    # 设置时区差（东八区）
    time_difference = timedelta(hours=8)

    # 转换为美国东部时间
    us_time = current_time + time_difference

    # 定义文件路径
    #file_path = f"{us_time.strftime('%Y-%m-%d ')}news_df.csv"
    file_path =config.PATH_F+ f"{us_time.strftime('%Y-%m-%d ')}news_df.csv"

    # 如果 'news_df.csv' 文件存在，则加载它；否则，创建一个空文件
    if os.path.exists(file_path):
        # 从已保存的 CSV 文件加载新闻数据
        news_df_1 = pd.read_csv(file_path)
    else:
        # 如果文件不存在，则创建一个空的 DataFrame 并保存
        news_df_1 = pd.DataFrame(columns=['标题', '摘要', '发布时间', '链接'])  # 假设列名是 '标题', '摘要', '发布时间', '链接'
        news_df_1.to_csv(file_path, index=False, encoding='utf-8')  # 保存一个空的 CSV 文件
        print(f"{file_path} 文件不存在，已生成空文件。")

    # 获取新的爬取的新闻数据
    try:
        news_df_2 = ak.stock_info_global_em()  # 第二次爬取
    except Exception as e:
        news_df_2=news_df_1
        log.log_to_file(err=f'没有获取到新的新闻{e}')


    # 确保新闻数据包含我们所需的列（假设爬取的数据没有包含这些列）
    # 如果爬取的数据没有列名，我们将手动调整为 '标题', '摘要', '发布时间', '链接' 格式
    # 根据实际数据调整以下代码
    news_df_2.columns = ['标题', '摘要', '发布时间', '链接']  # 替换列名为统一格式

    # 合并 DataFrame，确保新数据在前面，旧数据在后面
    combined_df = pd.concat([news_df_2, news_df_1], ignore_index=True)

    # 去除重复的新闻（假设新闻标题列名是 '标题'），保留后面出现的
    combined_df = combined_df.drop_duplicates(subset=['标题'], keep='last')
    combined_df.reset_index(drop=True, inplace=True)

    # 保存合并后的 DataFrame 到 'news_df.csv'
    combined_df.to_csv(file_path, index=False, encoding='utf-8')

    #print(f"文件更新成功，保存为 '{file_path}'！")
    log.log_to_file(info='成功获取新闻')

if __name__ == "__main__":
    get_news_2()
    """schedule.every(30).minutes.do(get_news_2)
    
    # 进入循环，不断检查并运行定时任务
    while True:
        schedule.run_pending()  # 执行待处理的定时任务
        time.sleep(30)  # 稍等 1"""



