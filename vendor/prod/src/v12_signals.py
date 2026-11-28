"""
v1.2 策略信号模块：多周期 RS 相对动量（零侵入 · 信号注入）
============================================================
v1.2 相对 v1.0 的唯一策略改动：RS 选股从单周期 mom12 升级为多周期加权：
    rs_score = 0.5 * mom12 + 0.3 * mom6 + 0.2 * mom3
学术依据：多周期动量聚合（Moskowitz-Ooi-Pedersen / factor_study F1）在样本外
比单周期更稳健；本工程 factor_study.py 实测 F1 在实盘口径 WF 跑赢 v1.0 5/6 折
（WF 均值 Sharpe 1.141 vs 1.003）。

零侵入实现：只改写 sig 的 rs_mom 数组，其余（择时/黄金/债券/熔断）完全复用 engine。
与 execution.guard_signals（溢价过滤）叠加：先多周期注入，再溢价屏蔽 regime。

【v1.2 不含波动率目标】：实盘口径已含 QDII 溢价过滤，其在样本外已起降风险作用；
v12_prod.py 实测叠加波动率目标会把收益砍 5.8pp、WF 仅赢 2/6 折，属重复降仓，故剔除。

全区间 2007-2026 实盘口径：CAGR 12.06% / MDD -17.78% / Sharpe 0.882 / Calmar 0.678
（v1.0 = 12.02% / -17.78% / 0.867 / 0.676）。
"""
from __future__ import annotations
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine as E

W12, W6, W3 = 0.5, 0.3, 0.2


def multi_rs_signals(p, prem_arr=None, prem_thr=0.02, premium_on=True):
    """生成 v1.2 信号：多周期RS + 可选溢价过滤。返回值可直接传 E.run(signals=)。"""
    sig = E.compute_signals(p)
    sig2 = dict(sig)
    for a in ("spx", "ixic"):
        m12 = E._mom(E.PX[a], 12)
        m6 = E._mom(E.PX[a], 6)
        m3 = E._mom(E.PX[a], 3)
        sig2[a] = dict(sig[a])
        sig2[a]["rs_mom"] = W12 * m12 + W6 * m6 + W3 * m3
    if premium_on and prem_arr is not None:
        reg = np.array(sig2["_regime"], dtype=float, copy=True)
        reg[prem_arr > prem_thr] = 0.0
        sig2["_regime"] = reg
    return sig2


if __name__ == "__main__":
    import execution as X
    s, e = E.month_index("2007-11"), E.month_index("2026-11")
    p = X.live_params(True)
    prem, _ = X.premium_series()
    sig = multi_rs_signals(p, prem)
    with X.cost_context(15):
        r = E.run(s, e, p, signals=sig, collect=True)
    m = E.metrics(r["equity"], r["exposure"], r["turnover"])
    print(f"v1.2 信号自检 实盘: CAGR {m['cagr']*100:.2f}% MDD {m['mdd']*100:.2f}% "
          f"Sharpe {m['sharpe']:.3f} Calmar {m['calmar']:.3f} COST恢复={E.COST==0.0005}")
