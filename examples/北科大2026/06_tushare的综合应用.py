# -*- coding: utf-8 -*-
"""
06 — Tushare 的综合应用
=========================

目标：
  1. 通过 Tushare Pro API 获取 A 股多种数据
  2. 演示日线行情、每日指标、财务数据、交易日历等接口
  3. 组合数据做简单的综合分析

前置条件：
  - 已注册 Tushare Pro 并拿到 Token (https://tushare.pro)
  - 推荐 2000+ 积分以覆盖财务数据接口

数据流：
  stock_basic  →  股票基础信息
  daily        →  日线行情
  daily_basic  →  每日指标（换手率、市盈率、市净率）
  fina_indicator → 财务指标（ROE、EPS、毛利率）
  trade_cal    →  交易日历

输出：
  - 综合报告打印到控制台
  - 分析结果可选保存到 CSV
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import requests


# ============================================================
# 配置
# ============================================================

TUSHARE_API_URL = "http://api.tushare.pro"
REQUEST_TIMEOUT = 30  # 秒
RATE_LIMIT_PER_MINUTE = 60  # 2000 积分用户每分钟限制


class TushareClient:
    """轻量 Tushare Pro HTTP 客户端（与项目 _TushareHttpClient 类似）。"""

    def __init__(self, token: str) -> None:
        self._token = token
        self._call_timestamps: list[float] = []  # 用于速率限制

    # ------------------------------------------------------------------
    # 限速
    # ------------------------------------------------------------------
    def _check_rate_limit(self) -> None:
        now = time.time()
        # 清理超过 1 分钟的旧时间戳
        self._call_timestamps = [t for t in self._call_timestamps if now - t < 60]
        if len(self._call_timestamps) >= RATE_LIMIT_PER_MINUTE:
            sleep_time = 60 - (now - self._call_timestamps[0])
            if sleep_time > 0:
                print(f"  [WAIT] 达到速率限制，等待 {sleep_time:.0f} 秒...")
                time.sleep(sleep_time)
        self._call_timestamps.append(time.time())

    # ------------------------------------------------------------------
    # 核心查询
    # ------------------------------------------------------------------
    def query(self, api_name: str, fields: str = "", **kwargs) -> pd.DataFrame:
        """通用查询：返回 pandas DataFrame，字段名取自 Tushare 原始列名。"""
        self._check_rate_limit()

        payload = {
            "api_name": api_name,
            "token": self._token,
            "params": kwargs,
            "fields": fields,
        }

        resp = requests.post(TUSHARE_API_URL, json=payload, timeout=REQUEST_TIMEOUT)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")

        result: dict = resp.json()
        if result.get("code") != 0:
            raise RuntimeError(
                f"Tushare 错误 [{result.get('code')}]: {result.get('msg', '未知错误')}"
            )

        data = result.get("data") or {}
        columns: list[str] = data.get("fields") or []
        items: list[list] = data.get("items") or []
        return pd.DataFrame(items, columns=columns)

    # ------------------------------------------------------------------
    # 便捷方法
    # ------------------------------------------------------------------
    def stock_basic(
        self, exchange: str = "", list_status: str = "L", fields: str = ""
    ) -> pd.DataFrame:
        """股票列表。"""
        return self.query("stock_basic", fields=fields,
                          exchange=exchange, list_status=list_status)

    def daily(
        self,
        ts_code: str = "",
        trade_date: str = "",
        start_date: str = "",
        end_date: str = "",
        fields: str = "",
    ) -> pd.DataFrame:
        """日线行情。"""
        return self.query("daily", fields=fields,
                          ts_code=ts_code, trade_date=trade_date,
                          start_date=start_date, end_date=end_date)

    def daily_basic(
        self,
        ts_code: str = "",
        trade_date: str = "",
        start_date: str = "",
        end_date: str = "",
        fields: str = "",
    ) -> pd.DataFrame:
        """每日指标（换手率、量比、市盈率、市净率等）。"""
        return self.query("daily_basic", fields=fields,
                          ts_code=ts_code, trade_date=trade_date,
                          start_date=start_date, end_date=end_date)

    def fina_indicator(
        self,
        ts_code: str = "",
        start_date: str = "",
        end_date: str = "",
        fields: str = "",
    ) -> pd.DataFrame:
        """财务指标（ROE、EPS、毛利率、净利率等）。"""
        return self.query("fina_indicator", fields=fields,
                          ts_code=ts_code, start_date=start_date,
                          end_date=end_date)

    def trade_cal(
        self, exchange: str = "SSE", start_date: str = "", end_date: str = ""
    ) -> pd.DataFrame:
        """交易日历。"""
        return self.query("trade_cal",
                          exchange=exchange,
                          start_date=start_date,
                          end_date=end_date)

    def index_daily(
        self,
        ts_code: str = "",
        start_date: str = "",
        end_date: str = "",
        fields: str = "",
    ) -> pd.DataFrame:
        """指数日线。"""
        return self.query("index_daily", fields=fields,
                          ts_code=ts_code, start_date=start_date,
                          end_date=end_date)


# ============================================================
# 分析函数
# ============================================================

PCT_KEYS = {"pct_chg", "change_pct", "roe", "gross_profit_margin",
            "net_profit_margin", "turnover_rate", "turnover_rate_f"}


def _fmt(val, col_name: str = "") -> str:
    """格式化数值显示。"""
    if val is None or (isinstance(val, float) and pd.isna(val) or val != val):
        return "—"
    if isinstance(val, float):
        if col_name in PCT_KEYS:
            return f"{val:.2f}%"
        if abs(val) >= 10000:
            return f"{val:,.2f}"
        if abs(val) >= 100:
            return f"{val:.2f}"
        return f"{val:.4f}"
    return str(val)


def analyze_stock(
    client: TushareClient, ts_code: str, stock_name: str
) -> dict:
    """对单只股票执行综合分析，返回汇总字典。"""
    result: dict = {"ts_code": ts_code, "name": stock_name}

    today_str = datetime.now().strftime("%Y%m%d")
    start_1y = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")
    start_4q = (datetime.now() - timedelta(days=400)).strftime("%Y%m%d")

    # ── 1. 日线行情（近 1 年） ──
    df_daily = client.daily(
        ts_code=ts_code,
        start_date=start_1y,
        end_date=today_str,
        fields="ts_code,trade_date,open,high,low,close,pre_close,pct_chg,vol,amount",
    )
    if df_daily.empty:
        print(f"  [WARN]  {stock_name} ({ts_code})：无日线数据")
        return result

    df_daily = df_daily.sort_values("trade_date")
    latest = df_daily.iloc[-1]
    result["latest_close"] = float(latest["close"])
    result["latest_pct_chg"] = float(latest["pct_chg"])
    result["latest_vol"] = float(latest["vol"])
    result["latest_amount"] = float(latest["amount"])

    # 近一年涨跌幅
    first_close = float(df_daily.iloc[0]["close"])
    result["yoy_change"] = (result["latest_close"] - first_close) / first_close * 100

    # 近 60 日最高最低
    df_60d = df_daily.tail(60)
    result["high_60d"] = float(df_60d["high"].max())
    result["low_60d"] = float(df_60d["low"].min())

    # ── 2. 每日指标（最新交易日） ──
    df_basic = client.daily_basic(
        ts_code=ts_code,
        trade_date=latest["trade_date"],
        fields="ts_code,trade_date,turnover_rate,turnover_rate_f,pe,pb,"
               "total_mv,circ_mv",
    )
    if not df_basic.empty:
        row = df_basic.iloc[0]
        result["turnover_rate"] = float(row["turnover_rate"]) \
            if "turnover_rate" in df_basic.columns else None
        result["pe"] = float(row["pe"]) \
            if "pe" in df_basic.columns else None
        result["pb"] = float(row["pb"]) \
            if "pb" in df_basic.columns else None
        result["total_mv"] = float(row["total_mv"]) \
            if "total_mv" in df_basic.columns else None

    # ── 3. 财务指标（最新 4 个季度） ──
    df_fina = client.fina_indicator(
        ts_code=ts_code,
        start_date=start_4q,
        end_date=today_str,
        fields="ts_code,end_date,roe,eps,bps,gross_profit_margin,net_profit_margin,"
               "ocf_to_op_profit,debt_to_assets",
    )
    if not df_fina.empty:
        df_fina = df_fina.sort_values("end_date")
        fina = df_fina.iloc[-1]
        result["roe"] = float(fina["roe"]) if "roe" in df_fina.columns else None
        result["eps"] = float(fina["eps"]) if "eps" in df_fina.columns else None
        result["bps"] = float(fina["bps"]) if "bps" in df_fina.columns else None
        result["gross_margin"] = float(fina["gross_profit_margin"]) \
            if "gross_profit_margin" in df_fina.columns else None

    return result


# ============================================================
# 交易日历演示
# ============================================================

def show_trade_calendar(client: TushareClient, days: int = 30) -> pd.DataFrame:
    """获取并展示最近 N 天的交易日历。"""
    end = datetime.now()
    start = end - timedelta(days=days)
    df = client.trade_cal(
        exchange="SSE",
        start_date=start.strftime("%Y%m%d"),
        end_date=end.strftime("%Y%m%d"),
    )
    if df.empty:
        print("  [WARN]  未被授予交易日历权限（需要基础 120 积分）")
        return pd.DataFrame()

    df = df.sort_values("cal_date", ascending=False).reset_index(drop=True)
    print(f"\n[日历] 近 {days} 天交易日历（SSE）：")
    print(f"   {'日期':<12} {'交易日':>6} {'前一交易日':<12}")
    for _, row in df.head(10).iterrows():
        is_open = "[OK]  交易" if row["is_open"] == 1 else "[ERR]  休市"
        pretrade = str(row.get("pretrade_date", ""))
        print(f"   {row['cal_date']:<12} {is_open:>8}  {pretrade:<12}")
    print(f"   ... 共 {len(df)} 条日历记录")
    return df


# ============================================================
# 指数行情演示
# ============================================================

def show_index_data(client: TushareClient) -> None:
    """获取主要指数行情。"""
    indices = [
        ("000001.SH", "上证指数"),
        ("399001.SZ", "深证成指"),
        ("399006.SZ", "创业板指"),
        ("000688.SH", "科创 50"),
    ]
    today = datetime.now().strftime("%Y%m%d")
    start = (datetime.now() - timedelta(days=5)).strftime("%Y%m%d")

    print("\n📊 主要指数行情（近 5 天）：")
    for code, name in indices:
        df = client.index_daily(
            ts_code=code,
            start_date=start,
            end_date=today,
            fields="ts_code,trade_date,open,high,low,close,pct_chg",
        )
        if df.empty:
            print(f"   {name:<10} ({code}) — 无数据")
            continue
        latest = df.sort_values("trade_date").iloc[-1]
        print(f"   {name:<10} ({code})  "
              f"最新 {float(latest['close']):>8.2f}  "
              f"涨跌 {float(latest['pct_chg']):>6.2f}%")


# ============================================================
# 组合分析报告
# ============================================================

def print_stock_report(result: dict) -> None:
    """打印单只股票综合分析报告。"""
    print(f"\n{'=' * 56}")
    print(f"  {result.get('name', '?')}  ({result.get('ts_code', '?')})")
    print(f"{'=' * 56}")

    # 行情摘要
    close = result.get("latest_close")
    pct = result.get("latest_pct_chg")
    yoy = result.get("yoy_change")
    print(f"  最新收盘价    : {_fmt(close)}  "
          f"(日涨跌 {_fmt(pct, 'pct_chg')}  "
          f"年涨跌 {_fmt(yoy, 'pct_chg')})")
    print(f"  成交量        : {_fmt(result.get('latest_vol'))} 手")
    print(f"  成交额        : {_fmt(result.get('latest_amount'))} 千元")
    print(f"  60日最高/最低 : {_fmt(result.get('high_60d'))} / {_fmt(result.get('low_60d'))}")

    # 估值指标
    print(f"  市盈率 PE     : {_fmt(result.get('pe'))}")
    print(f"  市净率 PB     : {_fmt(result.get('pb'))}")
    print(f"  换手率        : {_fmt(result.get('turnover_rate'), 'turnover_rate')}")
    print(f"  总市值        : {_fmt(result.get('total_mv'))} 万元")

    # 财务指标
    print(f"  ROE          : {_fmt(result.get('roe'), 'roe')}")
    print(f"  EPS          : {_fmt(result.get('eps'))}")
    print(f"  BPS          : {_fmt(result.get('bps'))}")
    print(f"  毛利率        : {_fmt(result.get('gross_margin'), 'gross_profit_margin')}")


# ============================================================
# Token 获取
# ============================================================

def resolve_token() -> Optional[str]:
    """从多个来源按优先级获取 Token。"""
    # 1. 命令行参数
    # 2. 环境变量
    token = os.getenv("TUSHARE_TOKEN", "").strip()
    if token:
        return token
    # 3. 项目配置（如果在本项目环境中运行）
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
        from src.config import get_config
        cfg = get_config()
        if cfg.tushare_token:
            return cfg.tushare_token
    except Exception:
        pass
    return None


# ============================================================
# CLI 主入口
# ============================================================

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Tushare 综合应用演示",
        epilog="示例: python 06_tushare的综合应用.py "
               "--stocks 000001.SZ,600519.SH,300750.SZ",
    )
    parser.add_argument(
        "--token",
        help="Tushare Pro Token（默认: TUSHARE_TOKEN 环境变量 或 项目配置）",
    )
    parser.add_argument(
        "--stocks",
        default="000001.SZ,600519.SH",
        help="要分析的股票代码，逗号分隔（默认: 000001.SZ,600519.SH）",
    )
    parser.add_argument(
        "--save-csv",
        action="store_true",
        help="将分析结果保存到 CSV 文件",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="演示模式（无需 Token，使用模拟数据展示输出格式）",
    )
    return parser


def run_demo(stock_codes: list[str]) -> int:
    """演示模式：使用合成数据展示完整的分析报告格式。"""
    print("[OK]  演示模式（使用模拟数据）\n")

    # ── 模拟日历 ──
    print(f"\n{'─' * 56}")
    print("  [第一部分] 交易日历演示（模拟）")
    print(f"{'─' * 56}")
    print("\n[日历] 近 30 天交易日历（SSE）：")
    print(f"   {'日期':<12} {'交易日':>6} {'前一交易日':<12}")
    for d in ["20260717", "20260716", "20260715", "20260714", "20260713"]:
        print(f"   {d:<12} {'交易':>8}  {'20260712':<12}")
    print(f"   ... 共 22 条日历记录")

    # ── 模拟指数 ──
    print(f"\n{'─' * 56}")
    print("  [第二部分] 指数行情（模拟）")
    print(f"{'─' * 56}")
    indices = [
        ("000001.SH", "上证指数", 3268.55, 0.65),
        ("399001.SZ", "深证成指", 12430.22, 1.12),
        ("399006.SZ", "创业板指", 2186.38, 1.85),
        ("000688.SH", "科创 50", 1025.44, 2.36),
    ]
    for code, name, close, pct in indices:
        print(f"   {name:<10} ({code})  最新 {close:>8.2f}  涨跌 {pct:>6.2f}%")

    # ── 模拟个股 ──
    print(f"\n{'─' * 56}")
    print(f"  [第三部分] 个股综合分析（{len(stock_codes)} 只）")
    print(f"{'─' * 56}")

    demo_profiles = {
        "000001.SZ": ("平安银行", 12.45, -0.32, 8.5, 1.2, 15.2),
        "600519.SH": ("贵州茅台", 1886.50, 0.85, 45.2, 3.8, 35.6),
        "300750.SZ": ("宁德时代", 258.30, 2.15, 32.1, 5.6, 28.3),
    }

    all_results = []
    for ts_code in stock_codes:
        name, close, pct, pe, pb, roe = demo_profiles.get(
            ts_code, (ts_code[:6], 50.0, 0.0, 20.0, 3.0, 10.0),
        )
        mock = {
            "ts_code": ts_code, "name": name,
            "latest_close": close, "latest_pct_chg": pct,
            "latest_vol": 500000, "latest_amount": 6000000,
            "high_60d": round(close * 1.15, 2),
            "low_60d": round(close * 0.85, 2),
            "yoy_change": round((close - 50) / 50 * 100, 2),
            "turnover_rate": 1.5, "pe": pe, "pb": pb,
            "total_mv": 5000000,
            "roe": roe, "eps": round(close / pe, 4) if pe else None,
            "bps": round(close / pb, 2) if pb else None,
            "gross_margin": 45.0,
        }
        all_results.append(mock)
        print_stock_report(mock)

    # ── 多股对比 ──
    if len(all_results) >= 2:
        print(f"\n{'─' * 56}")
        print("  [第四部分] 多股对比")
        print(f"{'─' * 56}")
        for r in all_results:
            print(f"  {r['name']:<8} ({r['ts_code']:<10})  "
                  f"收盘 {_fmt(r['latest_close']):>8}  "
                  f"涨跌 {_fmt(r['latest_pct_chg'], 'pct_chg'):>8}  "
                  f"PE {_fmt(r['pe']):>8}  "
                  f"ROE {_fmt(r['roe'], 'roe')}")

    print(f"\n{'=' * 56}")
    print("  [OK] 演示模式完成 -- 配置 Tushare Token 后可获取真实数据")
    print(f"{'=' * 56}")
    return 0


def main() -> int:
    args = build_parser().parse_args()

    # ── Demo 模式 ──
    if args.demo:
        stock_codes = [s.strip() for s in args.stocks.split(",") if s.strip()]
        return run_demo(stock_codes)

    # ── 获取 Token ──
    token = args.token or resolve_token()
    if not token:
        print("[ERR]  未找到 Tushare Token。")
        print("   请通过 --token 参数、TUSHARE_TOKEN 环境变量或项目 .env 配置。")
        print("   也可使用 --demo 参数运行演示模式（无需 Token）")
        print(f"   申请 Token: https://tushare.pro (注册后获取)")
        return 1
    print(f"[OK]  Tushare Token 已就绪（末 4 位: ...{token[-4:]}）\n")

    # ── 初始化客户端 ──
    client = TushareClient(token)

    # ── 检查 Token 有效性 ──
    try:
        cal = client.trade_cal(
            exchange="SSE",
            start_date="20260701",
            end_date="20260717",
        )
        print(f"[OK]  Tushare API 连通性测试通过（交易日历返回 {len(cal)} 条）")
    except Exception as e:
        print(f"[ERR]  API 连通性测试失败: {e}")
        return 1

    # ════════════════════════════════════════════
    # 第一部分：交易日历
    # ════════════════════════════════════════════
    print(f"\n{'─' * 56}")
    print("  [第一部分] 交易日历演示")
    print(f"{'─' * 56}")
    show_trade_calendar(client, days=30)

    # ════════════════════════════════════════════
    # 第二部分：指数行情
    # ════════════════════════════════════════════
    print(f"\n{'─' * 56}")
    print("  [第二部分] 指数行情")
    print(f"{'─' * 56}")
    show_index_data(client)

    # ════════════════════════════════════════════
    # 第三部分：个股综合分析
    # ════════════════════════════════════════════
    stock_codes = [s.strip() for s in args.stocks.split(",") if s.strip()]

    print(f"\n{'─' * 56}")
    print(f"  [第三部分] 个股综合分析（{len(stock_codes)} 只）")
    print(f"{'─' * 56}")

    # 获取股票名称
    all_results: list[dict] = []
    for ts_code in stock_codes:
        print(f"\n  [>]  正在分析 {ts_code}...")

        # 获取名称
        name = ts_code
        try:
            df_basic = client.stock_basic(
                ts_code=ts_code,
                fields="ts_code,name",
            )
            if not df_basic.empty:
                name = df_basic.iloc[0]["name"]
        except Exception:
            pass

        # 综合分析
        try:
            result = analyze_stock(client, ts_code, name)
            all_results.append(result)
            print_stock_report(result)
        except Exception as e:
            print(f"  [ERR]  分析失败: {e}")
            continue

        # 接口间隔
        time.sleep(0.5)

    # ════════════════════════════════════════════
    # 第四部分：汇总对比
    # ════════════════════════════════════════════
    if len(all_results) >= 2:
        print(f"\n{'─' * 56}")
        print("  [第四部分] 多股对比")
        print(f"{'─' * 56}")
        for r in all_results:
            close = r.get("latest_close")
            pct = r.get("latest_pct_chg")
            pe = r.get("pe")
            roe = r.get("roe")
            print(f"  {r.get('name','?'):<8} ({r.get('ts_code','?'):<10})  "
                  f"收盘 {_fmt(close)}  "
                  f"涨跌 {_fmt(pct, 'pct_chg'):>8}  "
                  f"PE {_fmt(pe):>8}  "
                  f"ROE {_fmt(roe, 'roe')}")

    # ── 保存 CSV ──
    if args.save_csv and all_results:
        df_result = pd.DataFrame(all_results)
        out_path = Path(__file__).resolve().parent / "tushare_analysis_result.csv"
        df_result.to_csv(out_path, index=False, encoding="utf-8-sig")
        print(f"\n💾 分析结果已保存: {out_path}")

    print(f"\n{'=' * 56}")
    print("  [OK]  分析完成")
    print(f"{'=' * 56}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
