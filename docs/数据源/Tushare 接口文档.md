# Tushare 接口文档

> 本文档基于 Tushare Pro 官方文档整理，覆盖本项目可能用到的核心接口。

---

## 1. 概述

Tushare Pro（挖地兔）是中国金融数据平台，提供股票、基金、期货、债券、外汇、宏观经济等全品类金融数据。通过 RESTful API 返回 JSON 数据，支持 Python 原生调用。

| 项目 | 说明 |
|------|------|
| 官方网站 | [https://tushare.pro](https://tushare.pro) |
| 文档地址 | [https://tushare.pro/document/2](https://tushare.pro/document/2) |
| API 端点 | `http://api.tushare.pro` |
| 请求方式 | HTTP POST，JSON body |
| 数据格式 | JSON（Python 端转 pandas DataFrame） |
| 认证方式 | Token（请求体中的 `token` 字段） |

### 积分与权限

Tushare Pro 引入积分制度，不同接口需要不同的最低积分。基础积分为 120 分，更多积分可获得更高频次和更全数据。

| 权限等级 | 每分钟请求次数 | 典型开通接口 |
|----------|---------------|-------------|
| 120 分 | 50 次/分 | 日线行情、IPO 新股列表 |
| 500 分 | 60 次/分 | 日线 + 基础数据 |
| 2000 分 | 80 次/分 | 财务数据、资金流向、龙虎榜等 |
| 5000 分 | 100 次/分 | 几乎所有接口 + 高频率 |

### 股票代码后缀规范

| 交易所 | 代码 | 后缀 |
|--------|------|------|
| 上海证券交易所 | SSE | `.SH` |
| 深圳证券交易所 | SZSE | `.SZ` |
| 北京证券交易所 | BSE | `.BJ` |
| 香港证券交易所 | HKEX | `.HK` |

---

## 2. 通用调用方式

### Python SDK（官方）

```python
import tushare as ts

pro = ts.pro_api("your_token_here")
df = pro.daily(ts_code="000001.SZ", start_date="20250101", end_date="20250630")
```

### 直接 HTTP 请求

```python
import requests, json

payload = {
    "api_name": "daily",
    "token": "your_token_here",
    "params": {"ts_code": "000001.SZ", "start_date": "20250101", "end_date": "20250630"},
    "fields": "",
}
resp = requests.post("http://api.tushare.pro", json=payload, timeout=30)
data = resp.json()["data"]
columns, items = data["fields"], data["items"]
# 可转为 pandas DataFrame
```

### 本项目内置客户端

项目中已封装 `_TushareHttpClient`，通过 `get_config().tushare_token` 自动加载 Token，支持 `query(api_name, fields, **kwargs)` 方式调用。

---

## 3. 股票数据接口

### 3.1 股票列表（stock_basic）

**最低积分**：120  
**描述**：获取基础信息数据，包括股票代码、名称、上市日期、退市日期等。

**输入参数**：

| 参数 | 类型 | 必选 | 描述 |
|------|------|------|------|
| ts_code | str | N | 股票代码（支持多值逗号分隔） |
| exchange | str | N | 交易所代码（SSE/SZSE/BSE） |
| list_status | str | N | 上市状态：L 上市 D 退市 P 暂停 |
| fields | str | N | 字段列表 |

**输出字段**：

| 字段 | 类型 | 描述 |
|------|------|------|
| ts_code | str | 股票代码 |
| symbol | str | 股票简码 |
| name | str | 股票名称 |
| area | str | 地区 |
| industry | str | 所属行业 |
| market | str | 市场类型 |
| exchange | str | 交易所代码 |
| list_date | str | 上市日期 |
| is_hs | str | 是否沪深港通 |

### 3.2 日线行情（daily）

**最低积分**：120  
**描述**：获取股票日行情数据，包括高开低收、成交量、成交额等。交易日 15:00~17:00 更新。

**输入参数**：

| 参数 | 类型 | 必选 | 描述 |
|------|------|------|------|
| ts_code | str | N | 股票代码（支持多值逗号分隔） |
| trade_date | str | N | 交易日期（YYYYMMDD） |
| start_date | str | N | 开始日期 |
| end_date | str | N | 结束日期 |

**输出字段**：

| 字段 | 类型 | 描述 |
|------|------|------|
| ts_code | str | 股票代码 |
| trade_date | str | 交易日期 |
| open | float | 开盘价 |
| high | float | 最高价 |
| low | float | 最低价 |
| close | float | 收盘价 |
| pre_close | float | 昨收价（除权价） |
| change | float | 涨跌额 |
| pct_chg | float | 涨跌幅（%） |
| vol | float | 成交量（手） |
| amount | float | 成交额（千元） |
| ah_vol | float | 盘后成交量（手） |
| ah_amount | float | 盘后成交额（千元） |

### 3.3 周线/月线行情（weekly / monthly）

**最低积分**：2000  
**描述**：获取周线/月线行情数据。每周五/每月更新。

**输入参数**：同 daily（ts_code, start_date, end_date, fields）  
**输出字段**：同 daily

### 3.4 复权行情（pro_bar）

**最低积分**：2000（分钟、指数、基金、期货除外）  
**描述**：获取复权行情，支持分钟线、日线、周线、月线，支持前复权/后复权。

**输入参数**：

| 参数 | 类型 | 必选 | 描述 |
|------|------|------|------|
| ts_code | str | Y | 证券代码 |
| start_date | str | N | 开始日期 |
| end_date | str | N | 结束日期 |
| freq | str | N | 频率：1/5/15/30/60分钟，D/W/M |
| asset | str | N | 资产类型：E股票 I指数 C数字货币 FT期货 |
| adj | str | N | 复权类型：qfq前复权 hfq后复权 |
| ma | int | N | 均线周期 |

### 3.5 每日指标（daily_basic）

**最低积分**：2000  
**描述**：获取每日交易所指数据，包括换手率、量比、市盈率、市净率等。

**输出字段**：

| 字段 | 类型 | 描述 |
|------|------|------|
| ts_code | str | 股票代码 |
| trade_date | str | 交易日期 |
| turnover_rate | float | 换手率（%） |
| turnover_rate_f | float | 换手率（自由流通股） |
| volume_ratio | float | 量比 |
| pe | float | 市盈率（动态） |
| pe_ttm | float | 市盈率（TTM） |
| pb | float | 市净率 |
| total_share | float | 总股本（万股） |
| float_share | float | 流通股本（万股） |
| free_share | float | 自由流通股本（万股） |
| total_mv | float | 总市值（万元） |
| circ_mv | float | 流通市值（万元） |

### 3.6 复权因子（adj_factor）

**最低积分**：2000  
**描述**：获取股票复权因子数据。

**输入参数**：ts_code, trade_date, start_date, end_date  
**输出字段**：ts_code, trade_date, adj_factor

### 3.7 停复牌信息（suspend / suspend_d）

**最低积分**：2000  
**描述**：获取每日停复牌信息。

### 3.8 每日涨跌停价格（stk_limit）

**最低积分**：2000  
**描述**：获取股票的每日涨跌停价格，交易日 9 点更新。

**输出字段**：ts_code, trade_date, pre_close, up_limit, down_limit

---

## 4. 指数数据接口

### 4.1 指数列表（index_basic）

**最低积分**：120  
**描述**：获取指数基础信息。

| 参数 | 说明 |
|------|------|
| market | 交易所：SSE/SZSE |
| publisher | 发布方 |

### 4.2 指数日线行情（index_daily）

**最低积分**：120  
**描述**：获取指数日线行情。

**输入参数**：ts_code, trade_date, start_date, end_date  
**输出字段**：ts_code, trade_date, open, high, low, close, pre_close, change, pct_chg, vol, amount

---

## 5. 财务数据接口

### 5.1 利润表（income）

**最低积分**：2000  
**描述**：获取上市公司利润表数据。

**输入参数**：ts_code, start_date, end_date, report_type（报告期类型）, fields  
**主要输出字段**：ts_code, end_date, revenue（营业收入）, operating_profit（营业利润）, net_profit（净利润）等

### 5.2 资产负债表（balancesheet）

**最低积分**：2000  
**描述**：获取上市公司资产负债表数据。

**主要输出字段**：ts_code, end_date, total_assets（总资产）, total_liability（总负债）, total_hldr_eqy_exc_min_int（归属母公司股东权益）等

### 5.3 现金流量表（cashflow）

**最低积分**：2000  
**描述**：获取上市公司现金流量表数据。

**主要输出字段**：ts_code, end_date, net_cash_flows_oper_act（经营活动现金流净额）, net_cash_fin_act（筹资现金流净额）等

### 5.4 业绩预告（forecast）

**最低积分**：2000  
**描述**：获取业绩预告数据。

**主要输出字段**：ts_code, end_date, type（预告类型: pre_inc预增, pre_dec预减, first_loss首亏, loss续亏,扭亏等）, change_pct（预告净利润变动比例）

### 5.5 业绩快报（express）

**最低积分**：2000  
**描述**：获取业绩快报数据。

### 5.6 财务指标（fina_indicator）

**最低积分**：2000  
**描述**：获取财务指标数据，如 ROE、EPS、毛利率等。

**主要输出字段**：ts_code, end_date, roe（净资产收益率）, eps（基本每股收益）, bps（每股净资产）, gross_profit_margin（毛利率）, net_profit_margin（净利率）

### 5.7 分红送股（dividend）

**最低积分**：2000  
**描述**：获取分红送股数据。

### 5.8 主营业务构成（fina_mainbz）

**最低积分**：2000  
**描述**：获取主营业务构成数据。

---

## 6. 市场交易数据接口

### 6.1 个股资金流向（moneyflow）

**最低积分**：2000  
**描述**：获取个股资金流向数据，交易日 19 点更新。

**主要输出字段**：

| 字段 | 描述 |
|------|------|
| buy_sm_vol | 小单买入量（股） |
| sell_sm_vol | 小单卖出量（股） |
| buy_md_vol | 中单买入量（股） |
| sell_md_vol | 中单卖出量（股） |
| buy_lg_vol | 大单买入量（股） |
| sell_lg_vol | 大单卖出量（股） |
| buy_elg_vol | 超大单买入量（股） |
| sell_elg_vol | 超大单卖出量（股） |
| net_mf_vol | 净主动买入额（元） |
| net_mf_amount | 净主动买入额（元） |

### 6.2 融资融券（margin / margin_detail）

**最低积分**：2000  
**描述**：获取融资融券交易汇总和明细数据，每日 9 点更新。

### 6.3 龙虎榜（top_list / top_inst）

**最低积分**：2000  
**描述**：获取龙虎榜每日明细和机构交易明细。

### 6.4 大宗交易（block_trade）

**最低积分**：2000  
**描述**：获取大宗交易数据，每日晚 9 点更新。

### 6.5 股票回购（repurchase）

**最低积分**：2000  
**描述**：获取股票回购数据。

### 6.6 限售股解禁（share_float）

**最低积分**：3000  
**描述**：获取限售股解禁数据。

### 6.7 股权质押（pledge_stat / pledge_detail）

**最低积分**：2000  
**描述**：获取股权质押统计和明细数据。

### 6.8 股东人数（stk_holdernumber）

**最低积分**：2000  
**描述**：获取股东人数变化数据。

### 6.9 股东增减持（stk_holdertrade）

**最低积分**：2000  
**描述**：获取股东增减持数据，交易日 19 点更新。

### 6.10 沪深股通持股（hk_hold）

**最低积分**：2000  
**描述**：获取沪深股通持股明细数据，下个交易日 8 点更新。

---

## 7. 港股数据接口

### 7.1 港股列表（hk_basic）

**最低积分**：2000  
**描述**：获取港股基础信息。

### 7.2 港股日线（hk_daily）

**最低积分**：2000  
**描述**：获取港股日线行情。

---

## 8. 基金数据接口

### 8.1 公募基金列表（fund_basic）

**最低积分**：2000  
**描述**：获取公募基金列表。

### 8.2 公募基金净值（fund_nav）

**最低积分**：2000  
**描述**：获取公募基金净值数据。

### 8.3 基金日线（fund_daily）

**最低积分**：2000  
**描述**：获取场内基金日线行情。

---

## 9. 交易日历接口

### 9.1 交易日历（trade_cal）

**最低积分**：120  
**描述**：获取各大交易所交易日历数据。

**输入参数**：

| 参数 | 类型 | 必选 | 描述 |
|------|------|------|------|
| exchange | str | N | 交易所 SSE/SZSE/CFFEX |
| start_date | str | N | 开始日期 |
| end_date | str | N | 结束日期 |

**输出字段**：

| 字段 | 类型 | 描述 |
|------|------|------|
| exchange | str | 交易所代码 |
| cal_date | str | 日历日期 |
| is_open | int | 是否交易 0=休市 1=交易 |
| pretrade_date | str | 上一个交易日 |

---

## 10. 参考链接

- [Tushare Pro 官网](https://tushare.pro)
- [完整接口文档](https://tushare.pro/document/2)
- [积分获取办法](https://tushare.pro/document/1?doc_id=13)
- [积分频次表](https://tushare.pro/document/1?doc_id=290)
- [在线开通权限](https://tushare.pro/weborder/#/permission)
