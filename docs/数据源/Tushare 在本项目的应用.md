# Tushare 在本项目的应用

本文说明 RuyiDailyStockAnalysis 项目中 Tushare Pro 数据源的实际使用方式。

---

## 1. 总体定位

Tushare 在项目中作为**备用数据源 1** 存在，优先级为 **Priority 2**（仅次于 Priority 1 的免配置数据源，如 AkShare / Efinance）。

| 项目 | 说明 |
|------|------|
| 源文件 | `data_provider/tushare_fetcher.py`（1326 行） |
| 类名 | `TushareFetcher` |
| 优先级 | 默认 2（可通过 `TUSHARE_PRIORITY` 环境变量调整） |
| 依赖 | `requests` + `tenacity`（**不依赖 tushare SDK**） |
| 适用市场 | A 股、港股、ETF |
| 不适用的市场 | 美股（抛出异常，提示使用其它 Fetcher） |

Tushare **不是**项目运行的必需数据源。当 `TUSHARE_TOKEN` 未配置时，系统自动使用 AkShare、Efinance 等免费数据源。

---

## 2. 配置方式

### 环境变量

| 变量 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `TUSHARE_TOKEN` | 否 | — | Tushare Pro 的 API Token |
| `TUSHARE_PRIORITY` | 否 | 2 | 数据源优先级，数字越小越优先 |

### 自动注入实时行情

当 `TUSHARE_TOKEN` 已配置且 `REALTIME_SOURCE_PRIORITY` 未显式设置时，系统自动将 `tushare` 注入到实时行情优先级列首：

```python
# src/config.py (_resolve_realtime_source_priority_with_tushare)
TUSHARE_TOKEN detected, auto-injecting tushare into realtime priority: tushare,efinance,tencent,akshare
```

### 健康检查

启动时检测 `TUSHARE_TOKEN` 是否配置。未配置时给出 `info` 级别提示，不阻断启动。

---

## 3. 架构设计

```
Config (src/config.py)
    └── tushare_token = os.getenv("TUSHARE_TOKEN")
         └── TushareFetcher (data_provider/tushare_fetcher.py)
              ├── _TushareHttpClient (HTTP 直连客户端，无 SDK 依赖)
              │    └── query(api_name, fields, **kwargs) -> pd.DataFrame
              ├── 速率限制（80次/分钟，超限自动休眠）
              ├── 指数退避重试（tenacity, 3次, 2-30s）
              ├── 数据标准化（列名映射、日期格式、单位换算）
              └── DataFetcherManager 统一调度
```

### 内核通信

项目**不依赖** `tushare` Python SDK。使用自行封装的 `_TushareHttpClient` 通过 HTTP POST 直接请求 Tushare Pro API。

```python
class _TushareHttpClient:
    def __init__(self, token, timeout=30, api_url="http://api.tushare.pro"):
        ...

    def query(self, api_name, fields="", **kwargs) -> pd.DataFrame:
        """通用查询方法，api_name 动态分发"""
        req = {"api_name": api_name, "token": self._token,
               "params": kwargs, "fields": fields}
        resp = requests.post(self._api_url, json=req, timeout=self._timeout)
        ...
```

也支持 `api.daily(...)` 式动态属性调用（通过 `__getattr__` 委托到 `query`）。

---

## 4. 使用的 Tushare API 接口

### 主数据路径

| 场景 | Tushare API | 数据源方法 | 说明 |
|------|-------------|-----------|------|
| A 股日线 | `daily()` | `_fetch_raw_data()` | 个股日 K 线数据 |
| ETF 日线 | `fund_daily()` | `_fetch_raw_data()` | ETF 基金日 K 线 |
| 港股日线 | `hk_daily()` | `_fetch_raw_data()` | 港股日 K 线 |
| 交易日历 | `trade_cal()` | `_get_trade_dates()` | 缓存最近 20 个交易日 |
| 股票名称 | `stock_basic()` | `get_stock_name()` | 查询股票中文简称 |
| 实时行情 | `daily()` + 当天日期 | `get_realtime_quote()` | 当日日线即实时行情 |

### 数据标准化流程

Tushare 原始数据经过 `_normalize_data()` 标准化处理：

| Tushare 字段 | 标准字段 | 转换 |
|-------------|---------|------|
| `trade_date` | `date` | YYYYMMDD → datetime |
| `vol` | `volume` | 手 × 100 = 股（仅 A 股/ETF） |
| `amount` | `amount` | 千元 × 1000 = 元（仅 A 股/ETF） |
| — | `code` | 追加股票代码列 |

港股 `hk_daily` 的 vol / amount 保持原量纲，不做单位缩放。

### 速率限制

```python
# 免费 Tushare 配额：80次/分钟
self.rate_limit_per_minute = 80
```

- 每分钟调用计数器
- 超过 80 次时强制休眠到下一分钟
- 异常请求通过 `tenacity` 指数退避重试（3 次，2-30s）

---

## 5. 数据源回退链

```
AkShareFetcher (Priority 1, 免配置)
    → TushareFetcher (Priority 2, 需 Token 自动启用)
        → EfinanceFetcher (Priority 4, 免配置)
            → PytdxFetcher (Priority 5, 免配置)
                → BaostockFetcher (Priority 6, 免配置)
```

当高优先级数据源失败（速率限制、网络错误、数据为空）时，`DataFetcherManager` 自动切换到下一优先级。

---

## 6. 代码参考

| 组件 | 路径 | 关键行号 |
|------|------|----------|
| TushareFetcher 主类 | `data_provider/tushare_fetcher.py:125` | 类定义 |
| HTTP 客户端 | `data_provider/tushare_fetcher.py:75` | `_TushareHttpClient` |
| 日线获取 | `data_provider/tushare_fetcher.py:433` | `_fetch_raw_data()` |
| 数据标准化 | `data_provider/tushare_fetcher.py:517` | `_normalize_data()` |
| 股票名称查询 | `data_provider/tushare_fetcher.py:566` | `get_stock_name()` |
| 实时行情 | `data_provider/tushare_fetcher.py:670` | `get_realtime_quote()` |
| 市场统计 | `data_provider/tushare_fetcher.py:849` | `get_market_stats()` |
| 筹码分布 | `data_provider/tushare_fetcher.py:1120` | `get_chip_distribution()` |
| 交易日历 | `data_provider/tushare_fetcher.py:270` | `_get_trade_dates()` |
| 配置项定义 | `src/config.py:721` | `tushare_token` |
| 自动注入实时行情 | `src/config.py:2646` | `_resolve_realtime_source_priority_with_tushare()` |
| 健康检查 | `src/config.py:2821` | Token 缺失时 info 提示 |
| Fetcher 注册 | `data_provider/__init__.py:37` | `TushareFetcher` 导出 |
| 帮助文档（Web UI） | `apps/dsa-web/src/locales/settingsHelp.ts:1423` | `TUSHARE_TOKEN` 说明 |
| 使用指南 | `docs/full-guide_EN.md:160` | 数据源配置章节 |

---

## 7. 相关脚本

| 脚本 | 路径 | 说明 |
|------|------|------|
| 股票列表同步 | `scripts/fetch_tushare_stock_list.py` | 通过 Tushare API 获取 A 股全市场股票列表 |
| UI 设置帮助 | `apps/dsa-web/src/locales/settingsHelp.ts` | Web 设置页的 TUSHARE_TOKEN 帮助文本 |
