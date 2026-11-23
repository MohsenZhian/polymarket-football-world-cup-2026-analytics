#!/usr/bin/env python3
"""Rebuild README figures F1–F12 from aggregate sample CSVs.

Usage: python scripts/plot_readme_figures.py
Requires Python 3.10+ and matplotlib (tested with 3.11.2).
Only writes the twelve fXX_*.png files under reports/figures/.
Design canvas: 1600 x 900; exported at 2x (3200 x 1800).
CSV files are authoritative. Preflight checks reject material differences
from brief v4.1 and the owner's clarifications before writing any figures.
The database schema remains the existing Mermaid diagram; no image is generated.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter, PercentFormatter

BLUE = "#2E5CFF"
NAVY = "#0b2a8a"
GREEN = "#1c8c5a"
CORAL = "#e5484d"
AMBER = "#d97706"
GREY = "#c7d0e0"
INK = "#14253d"
MUTED = "#536275"
GRID = "#e8edf3"
ROOT = Path(__file__).resolve().parents[1]
CAP = "Regular new wallets, entry Jun 11 to Jul 19, 2026; came back = trade outside World Cup markets Aug 19 to Oct 17."


def configure():
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        font_manager.fontManager.addfont(str(ROOT / "scripts/fonts" / name))
    family = "DejaVu Sans"
    plt.rcParams.update({
        "font.family": family, "font.size": 14.4, "text.color": INK,
        "text.parse_math": False,  # Dollar amounts are literal, not math delimiters.
        "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.edgecolor": GREY, "axes.spines.top": False, "axes.spines.right": False,
        "axes.titleweight": "bold", "axes.labelsize": 14.4,
        "xtick.labelsize": 14.4, "ytick.labelsize": 14.4,
        "figure.facecolor": "white", "axes.facecolor": "white",
        "savefig.facecolor": "white", "axes.unicode_minus": False,
    })
    return family


def read(data, name):
    with (data / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def number(value, places=1):
    return str(Decimal(str(value)).quantize(Decimal(10) ** -places, rounding=ROUND_HALF_UP))


def date(s):
    return datetime.strptime(s, "%Y-%m-%d")


def check(actual, expected, location, tolerance=0):
    if abs(float(actual) - float(expected)) > tolerance + 1e-9:
        raise ValueError(f"Data discrepancy: {location}: CSV={actual}, expected={expected}, tolerance={tolerance}")


def preflight(data):
    """Validate source populations, figure rows, and displayed rounded values."""
    a = read(data, "marts/mart_acq_daily.csv")
    check(sum(int(r["new_wallets"]) for r in a), 146655, "mart_acq_daily.csv total")
    for d, n in [("2026-05-18", 614), ("2026-06-11", 5536), ("2026-07-19", 6647)]:
        check(next(r["new_wallets"] for r in a if r["date_ny"] == d), n, f"mart_acq_daily.csv date_ny={d}")
    check(sum(int(r["new_wallets"]) for r in a if "2026-06-11" <= r["date_ny"] <= "2026-07-19"), 125952, "mart_acq_daily.csv tournament")
    a = read(data, "v2/two_by_two.csv")
    for r in a:
        expected = {("False", "0"): 89395, ("False", "1"): 6818, ("True", "0"): 23148, ("True", "1"): 6190}
        check(r["n"], expected[(r["c7"], r["R"])], f"two_by_two.csv {r['c7']}/{r['R']}")
    for day, (r, n, returned) in enumerate(zip(read(data, "v2/fw_days_cal_exact.csv"), [56799,20981,13149,10550,8154,7207,8711], [2527,1810,1584,1517,1436,1588,2546], strict=True), 1):
        check(r["n"], n, f"fw_days_cal_exact.csv day={r['n_days']}")
        check(r["n_days"], day, "fw_days_cal_exact.csv day order")
        check(r["returned"], returned, f"fw_days_cal_exact.csv day={day} returned")
        check(r["ret"], 100 * returned / n, f"fw_days_cal_exact.csv day={day} ret", .0005)
    expected = {"group":(48350,26.3,10.8), "round_of_32":(15158,20.6,9.7), "round_of_16":(9912,24.4,11.2), "quarter_final":(10230,26.5,9.6), "semi_final":(6474,20.5,10.8), "third_place":(1813,21.3,11.6), "final":(5369,15.3,10.2), "tournament_team":(25031,20.1,9.6), "tournament_player":(2395,22.8,10.7), "special":(751,28.2,13.3), "tournament_other":(68,20.6,10.3)}
    for r in read(data, "v2/stage.csv"):
        n, c, ret = expected[r["stage"]]
        check(r["n"], n, f"stage.csv {r['stage']} n")
        for col, value in [("c7", c), ("R", ret)]:
            check(100 * float(r[col]), value, f"stage.csv {r['stage']} {col}", .05)
    a = read(data, "v2/conv_curve_headline.csv")
    check(len(a), 30, "conv_curve_headline.csv days 1-30")
    if sorted(int(r["day"]) for r in a) != list(range(1, 31)):
        raise ValueError("conv_curve_headline.csv must contain each day 1-30 exactly once")
    for r in a:
        check(r["population"], 125551, f"conv_curve_headline.csv day={r['day']} population")
        check(r["rate"], int(r["converted"])/int(r["population"]), f"conv_curve_headline.csv day={r['day']} rate", 1e-12)
        if int(r["day"]) in (1,7,30):
            check(100*float(r["rate"]), {1:14.89,7:23.37,30:30.14}[int(r["day"])], f"conv_curve_headline.csv day={r['day']}", .005)
        if int(r["day"]) == 7:
            check(r["converted"],29338,"conv_curve_headline.csv day=7 converted")
    for r, n, vals in zip(read(data, "overview/cohort_months.csv"), [18403,23898,20145,23281,20851,18973], [(10.4,8.6,7),(11.9,9.4,7.5),(10.3,7.1,6.3),(13.1,7.6,6),(12.3,7.4,5.6),(17.4,8.6,6.2)], strict=True):
        check(r["n"], n, f"cohort_months.csv {r['wk']} n")
        for k, v in zip(("m1","m2","m3"), vals):
            check(100*float(r[k]), v, f"cohort_months.csv {r['wk']} {k}", .05)
    a = read(data, "v2/dest_before_return.csv")
    check(sum(int(r["n"]) for r in a), 40066, "dest_before_return.csv total")
    for r in a:
        check(float(r["pct"]), int(r["n"])/40066, f"dest_before_return.csv {r['dest']} pct", 1e-10)
        if r["dest"] in ("crypto","updown_15m","updown_other"):
            check(int(r["n"])*float(r["r"]), {"crypto":398,"updown_15m":111,"updown_other":131}[r["dest"]], f"dest_before_return.csv {r['dest']} returned", 1e-6)
    for r in read(data, "v2/quality.csv"):
        n, ret = {"0":(461,32.3),"1":(13970,14.3),"2-3":(9570,21.6),"4+":(5337,37.0)}[r["qt"]]
        check(r["w"], n, f"quality.csv qt={r['qt']} w")
        check(100*float(r["R"]), ret, f"quality.csv qt={r['qt']} R", .05)
    weekly = {}
    for r in read(data, "overview/combo_weekly_tenure.csv"):
        weekly[r["week"]] = weekly.get(r["week"], 0) + float(r["w"])
    check(max(weekly.values()), 29520, "combo_weekly_tenure.csv peak")
    check(weekly["2026-06-29"], 29520, "combo_weekly_tenure.csv Jun 29")
    post = [v for k,v in weekly.items() if "2026-07-20" <= k <= "2026-10-12"]
    check(len(post), 13, "combo_weekly_tenure.csv post-final weeks")
    check(sum(post)/len(post), 4153, "combo_weekly_tenure.csv post-final mean", .5)
    for r in read(data, "v2/combo_clean.csv"):
        if r["grp"] in ("combo_before_final","no_combo"):
            n, ret = {"combo_before_final":(14943,19.6),"no_combo":(109819,8.6)}[r["grp"]]
            check(r["n"], n, f"combo_clean.csv {r['grp']} n")
            check(100*float(r["R"]), ret, f"combo_clean.csv {r['grp']} R", .05)
    a = read(data, "overview/bases_total.csv")[0]
    family = {r["family"]: r for r in read(data, "overview/bases_family.csv")}
    families = ("tournament_team", "match", "special", "tournament_player", "tournament_other")
    for key in ("notional", "buyer_spend"):
        grouped_total = sum(float(family[name][key]) for name in families)
        # Allow at most $1,000 of aggregation rounding, well below display precision.
        check(grouped_total, a[key], f"bases_family.csv grouped {key} vs bases_total.csv", 1e3)
    for k,v in [("notional",10.4),("buyer_spend",5.8)]:
        check(float(a[k])/1e9, v, f"bases_total.csv {k}", .05)
    for r, vals in zip(read(data,"v2/sensitivity.csv"), [(23.4,10.4,74),(23.3,10.3,76),(23.4,10.4,70),(23.4,10.4,66),(23.3,10.3,75),(23.4,10.4,71),(23.3,10.3,74),(23.4,10.4,74),(23.2,10.3,74)], strict=True):
        for k,v in zip(("c7_new","r_new","mm_share"), vals):
            check(100*float(r[k]), v, f"sensitivity.csv {r['days']}/{r['d1']}/{r['big']}/{r['hf']} {k}", .5 if k=="mm_share" else .05)
    for r,v in zip(read(data,"v2/auc_calendar.csv"), [.487,.491,.635,.672,.683,.703], strict=True):
        check(r["auc"],v,f"auc_calendar.csv {r['f']}",.0005)
        check(r["n"],125551,f"auc_calendar.csv {r['f']} n")
        check(r["pos"],13008,f"auc_calendar.csv {r['f']} pos")


def canvas(code, title, caption, source, subtitle=None):
    fig = plt.figure(figsize=(16, 9), dpi=100)
    fig.text(.035, .953, f"{code}  /  AFTER THE WORLD CUP'S FINAL WHISTLE", fontsize=13, color=MUTED, va="top")
    fig.text(.035, .90, title, fontsize=24, fontweight="bold", va="top", linespacing=1.22)
    if subtitle:
        fig.text(.035, .792, subtitle, fontsize=14.4, color=MUTED, va="top")
    # Caption and source are retained at the call sites for README integration,
    # but deliberately excluded from the rendered image.
    return fig


def axis(fig, rect=(.09,.25,.86,.49), grid="y"):
    ax = fig.add_axes(rect)
    ax.set_axisbelow(True)
    ax.grid(axis=grid, color=GRID, linewidth=1)
    ax.tick_params(length=0, pad=10)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color(GREY)
    return ax


def save(fig, out, name):
    # Pin every text artist to a bundled file, including generated tick labels.
    # A system installation with the same family name cannot override the face.
    for obj in fig.findobj(matplotlib.text.Text):
        props = obj.get_fontproperties().copy()
        weight = font_manager.weight_dict.get(str(props.get_weight()), props.get_weight())
        bold = float(weight) >= 600
        props.set_file(str(ROOT / "scripts/fonts" / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")))
        obj.set_fontproperties(props)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    # Guard against clipped or undersized text; actual overlap is visually reviewed.
    for obj in fig.findobj(matplotlib.text.Text):
        if not obj.get_visible() or not obj.get_text():
            continue
        if obj.get_fontsize() < 12.96:
            raise ValueError(f"Text below 18 design px: {name}: {obj.get_text()}")
        box = obj.get_window_extent(renderer)
        if box.x0 < 0 or box.y0 < 0 or box.x1 > 1601 or box.y1 > 901:
            raise ValueError(f"Clipped text: {name}: {obj.get_text()} {box}")
    fig.savefig(out/name, dpi=200, metadata={"Software":"plot_readme_figures.py / matplotlib", "Description":"README figure brief v4.1; source: aggregate CSVs in data/sample/"})
    plt.close(fig)
    print(name)


def f1(data, out):
    rows = read(data,"marts/mart_acq_daily.csv")
    total = sum(int(r["new_wallets"]) for r in rows)
    tournament = sum(int(r["new_wallets"]) for r in rows if "2026-06-11" <= r["date_ny"] <= "2026-07-19")
    rows = [r for r in rows if "2026-05-01" <= r["date_ny"] <= "2026-07-25"]
    fig = canvas("F1",f"{tournament/total:.0%} of {total:,} new wallets were acquired in the 39 tournament days",
                 "New wallets = first recorded Polymarket trade in a World Cup market; all wallet types. Dates are in US Eastern Time (ET).","marts/mart_acq_daily.csv")
    ax = axis(fig, (.09,.20,.86,.55))
    x,y = [date(r["date_ny"]) for r in rows],[int(r["new_wallets"]) for r in rows]
    ax.axvspan(date("2026-06-11"),date("2026-07-19"),color=GREEN,alpha=.06)
    ax.fill_between(x,y,color=BLUE,alpha=.10)
    ax.plot(x,y,color=BLUE,lw=2.5)
    ax.set(xlim=(x[0],x[-1]), ylim=(0,8500), ylabel="New wallets per day")
    ax.set_yticks([0,2000,4000,6000,8000]); ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:,.0f}"))
    ax.set_xticks([date(d) for d in ["2026-05-01","2026-05-18","2026-06-11","2026-07-01","2026-07-19"]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    ax.text(date("2026-06-29"),8050,"tournament (39 days)",ha="center",color=GREEN,fontsize=14.4)
    for d, label, tx, ty in [("2026-05-18","Brazil squad named","2026-05-17",3000),("2026-06-11","Opening match","2026-06-03",7200),("2026-07-19","Final","2026-07-17",7200)]:
        v=next(int(r["new_wallets"]) for r in rows if r["date_ny"]==d)
        ax.scatter(date(d),v,s=50,color=NAVY,zorder=4)
        ax.annotate(f"{label}\n{v:,}",xy=(date(d),v),xytext=(date(tx),ty),ha="center",fontweight="bold",fontsize=14.4,arrowprops={"arrowstyle":"-","color":MUTED,"lw":1.2},bbox={"facecolor":"white","edgecolor":"none","pad":5})
    save(fig,out,"f01_new_wallets_daily.png")


def f2(data,out):
    rows=read(data,"v2/two_by_two.csv"); total=sum(int(r["n"]) for r in rows)
    groups=[("True","1","Tried and came back",GREEN),("False","1","Came back without trying",BLUE),("True","0","Tried, did not come back",AMBER),("False","0","Neither",GREY)]
    counts=[next(int(r["n"]) for r in rows if r["c7"]==c and r["R"]==ret) for c,ret,_,_ in groups]
    # Brief's approved illustrative allocation, not largest-remainder rounding.
    # Exact CSV counts remain in the legend; preserve headline marginals:
    # 23 tried (5 + 18), 10 returned (5 + 5), and 100 squares overall.
    cells=[5,5,18,72]
    fig=canvas("F2","Of 100 new wallets, 23 tried another market and 10 came back",
               "125,551 regular new wallets; tried = trade outside World Cup markets within 168 hours; came back = Aug 19 to Oct 17.\nIllustrative allocation to 100 squares; exact wallet counts appear in the legend.","v2/two_by_two.csv")
    ax=fig.add_axes((.07,.20,.42,.56)); ax.set(xlim=(0,10),ylim=(0,10),aspect="equal"); ax.axis("off")
    index=0
    for count,(_,_,_,color) in zip(cells,groups):
        for _ in range(count):
            x=index%10;y=9-index//10
            ax.add_patch(FancyBboxPatch((x+.07,y+.07),.86,.86,boxstyle="round,pad=0,rounding_size=.16",facecolor=color,edgecolor="none"));index+=1
    for i,((_,_,label,color),count,n) in enumerate(zip(groups,cells,counts)):
        y=.70-i*.139
        fig.text(.54,y,str(count),fontsize=30,fontweight="bold",color=MUTED if color==GREY else color)
        fig.text(.605,y+.012,label,fontsize=16,fontweight="bold")
        fig.text(.605,y-.027,f"n = {n:,} wallets",fontsize=14.4,color=MUTED)
    save(fig,out,"f02_tried_and_came_back.png")


def f3(data,out):
    rows=read(data,"v2/fw_days_cal_exact.csv"); std=read(data,"v2/fw_std_cal.csv")
    fig=canvas("F3","First 7 days of each wallet: 1 active day, 4.4% came back; 7 active days, 29.2%",CAP,"v2/fw_days_cal_exact.csv + v2/fw_std_cal.csv")
    values=[100 * int(r["returned"]) / int(r["n"]) for r in rows]
    ax=axis(fig,(.09,.30,.86,.44));ax.bar(range(7),values,color=[GREY]*3+[NAVY]*4,width=.62)
    ax.set(ylim=(0,34),ylabel="Came back");ax.yaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    ax.set_xticks(range(7),[f"{r['n_days']} {'day' if i==0 else 'days'}\nn = {int(r['n']):,}" for i,r in enumerate(rows)])
    for i,v in enumerate(values): ax.text(i,v+.8,f"{number(v)}%",ha="center",fontweight="bold")
    fig.text(.09,.19,"Active days = any trading in the first 7 calendar days; navy highlights 4+ days.",fontsize=13,color=MUTED)
    vals=[100*float(r["std"]) for r in std]
    fig.text(.09,.15,f"Adjusted for entry week and entry market: {number(vals[0])}% (1 day), {number(vals[1])}% (2 to 3 days), {number(vals[2])}% (4+ days) = {number(vals[2]/vals[0])}×.",fontsize=13,color=NAVY)
    save(fig,out,"f03_first_week_active_days.png")


def f4(data,out):
    lookup={r["stage"]:r for r in read(data,"v2/stage.csv")}
    order=[("group","Group stage"),("round_of_32","Round of 32"),("round_of_16","Round of 16"),("quarter_final","Quarterfinals"),("semi_final","Semifinals"),("third_place","Third place"),("final","Final"),("tournament_team","Team markets (whole tournament)"),("tournament_player","Player awards"),("special","Specials")]
    fig=canvas("F4","Entry point changed how many tried other markets,\nnot how many came back",CAP+"\nOther (n = 68) is omitted; entry point = first World Cup market traded.","v2/stage.csv")
    ax=axis(fig,(.37,.22,.57,.51),grid="x")
    ax.axhspan(5.55,6.45,color=GREEN,alpha=.08)
    for i,(key,label) in enumerate(order):
        r=lookup[key];a,b=100*float(r["R"]),100*float(r["c7"])
        ax.plot([a,b],[i,i],color=GREY,lw=3)
        ax.scatter([a,b],[i,i],c=[NAVY,AMBER],s=85,zorder=3)
        ax.text(a-.7,i,f"{number(a)}%",ha="right",va="center",fontweight="bold",color=NAVY)
        ax.text(b+.7,i,f"{number(b)}%",ha="left",va="center",fontweight="bold",color=AMBER)
    ax.set(xlim=(0,32),ylim=(9.6,-.6));ax.set_xticks([0,10,20,30],['0%','10%','20%','30%'])
    ax.set_yticks(range(10),[f"{label}   n = {int(lookup[key]['n']):,}" for key,label in order])
    fig.text(.53,.76,"● Came back",color=NAVY,fontsize=14.4,fontweight="bold")
    fig.text(.72,.76,"● Tried in 7 days",color=AMBER,fontsize=14.4,fontweight="bold")
    save(fig,out,"f04_entry_stage.png")


def f5(data,out):
    rows=sorted(read(data,"v2/conv_curve_headline.csv"),key=lambda r:int(r["day"]))
    x=[int(r["day"]) for r in rows];y=[100*float(r["rate"]) for r in rows]
    fig=canvas("F5","Most wallets that tried another market did so in the first days; we use 7 days",
               "Regular new wallets, first World Cup trade Jun 11 to Jul 19, 2026 (n = 125,551).\nTried = a first trade outside World Cup markets within d × 24 hours.","v2/conv_curve_headline.csv")
    ax=axis(fig);ax.fill_between(x,y,color=BLUE,alpha=.07);ax.plot(x,y,lw=3,color=BLUE)
    ax.axvline(7,color=NAVY,ls=(0,(4,4)),lw=1.5);ax.scatter([7,30],[y[6],y[-1]],s=70,color=NAVY,zorder=3)
    ax.text(7.7,y[6]-3.8,f"Day 7 · {number(y[6])}%",color=NAVY,fontweight="bold")
    ax.text(29.7,y[-1]+1.8,f"Day 30 · {number(y[-1])}%",ha="right",color=NAVY,fontweight="bold")
    ax.set(xlim=(1,31),ylim=(0,36),xlabel="Days since first World Cup trade",ylabel="Tried another market (cumulative)")
    ax.set_xticks([1,3,7,14,21,30]);ax.yaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    save(fig,out,"f05_activation_curve.png")


def f6(data,out):
    rows=read(data,"overview/cohort_months.csv")
    fig=canvas("F6","Month 1 still carries the event; from month 2 cohorts look alike",
               CAP+"\nCell = share trading outside World Cup markets in that month; entry weeks start Monday.","overview/cohort_months.csv",
               "Return starts Aug 19: month 1 mixes event spillover with later return.")
    ax=fig.add_axes((.32,.18,.62,.51))
    values=[[100*float(r[k]) for k in ("m1","m2","m3")] for r in rows]
    cmap=LinearSegmentedColormap.from_list("navy_scale",["#f0f4ff","#b0c3ff",NAVY])
    ax.imshow(values,cmap=cmap,vmin=5,vmax=18,aspect="auto")
    for i,row in enumerate(values):
        for j,v in enumerate(row):ax.text(j,i,f"{number(v)}%",ha="center",va="center",fontsize=18,fontweight="bold",color="white" if v>=15 else INK)
    ax.set_yticks(range(6),[f"{date(r['wk']):%b %-d}   n = {int(r['n']):,}" for r in rows])
    ax.set_xticks(range(3),["Month 1\nJul 20 to Aug 18","Month 2\nAug 19 to Sep 17","Month 3\nSep 18 to Oct 17"])
    ax.xaxis.tick_top();ax.tick_params(length=0,pad=14)
    for spine in ax.spines.values():spine.set_visible(False)
    for i in range(1,6):ax.axhline(i-.5,color="white",lw=5)
    for j in [.5,1.5]:ax.axvline(j,color="white",lw=5)
    fig.text(.065,.703,"Entry week · wallets",fontsize=14.4,fontweight="bold")
    save(fig,out,"f06_entry_cohorts.png")


def f7(data,out):
    rows=read(data,"v2/dest_before_return.csv");total=sum(int(r["n"]) for r in rows)
    merged = {"crypto_all": [0, 0], "everything_else": [0, 0]}
    named = {"sports", "esports", "geopolitics", "politics", "economy_finance"}
    for r in rows:
        key = ("crypto_all" if r["dest"] in {"updown_5m", "crypto", "updown_15m", "updown_other"}
               else r["dest"] if r["dest"] in named else "everything_else")
        counts = merged.setdefault(key, [0, 0])
        counts[0] += int(r["n"])
        counts[1] += round(int(r["n"]) * float(r["r"]))
    groups = [(k, *merged[k]) for k in ["crypto_all", "sports", "esports", "geopolitics", "politics", "economy_finance", "everything_else"]]
    check(sum(n for _, n, _ in groups), total, "F7 grouped population")
    check(merged["crypto_all"][0], 17318, "F7 Crypto n")
    check(merged["crypto_all"][1], 3021, "F7 Crypto returned")
    check(merged["everything_else"][0], 2952, "F7 Everything else n")
    check(100*merged["everything_else"][1]/2952, 27.6, "F7 Everything else return", .05)
    labels={"crypto_all":"Crypto","sports":"Other sports","esports":"Esports","everything_else":"Everything else","geopolitics":"Geopolitics","politics":"Politics","economy_finance":"Economy & finance"}
    fig=canvas("F7","Crypto was the largest first destination; sports and economy and finance\nwere linked to about twice the return rate",
               "40,066 regular new wallets tried another market before Aug 19; all crypto categories are combined.\nGroups cover 100% of wallets; came back = trade outside World Cup markets Aug 19 to Oct 17.","v2/dest_before_return.csv")
    ax=axis(fig,(.31,.25,.48,.49),grid="x")
    vals=[n/total*100 for _,n,_ in groups];ax.barh(range(7),vals,height=.55,color=[CORAL]+[BLUE]*6)
    ax.set(xlim=(0,51),ylim=(6.6,-.65),xlabel="Share of first other markets")
    ax.set_xticks([0,10,20,30,40],['0%','10%','20%','30%','40%'])
    ax.set_yticks(range(7),[f"{labels[k]}   n = {n:,}" for k,n,_ in groups])
    for i,((k,n,ret),v) in enumerate(zip(groups,vals)):
        ax.text(v+.7,i,f"{number(v)}%",va="center",fontweight="bold")
        ax.text(1.12,i,f"{number(ret/n*100)}%",transform=ax.get_yaxis_transform(),va="center",ha="center",fontweight="bold",color=CORAL if i==0 else NAVY)
    fig.text(.848,.757,"Came back",ha="center",fontsize=14.4,fontweight="bold")
    save(fig,out,"f07_first_other_market.png")


def f8(data,out):
    rows=[r for r in read(data,"v2/quality.csv") if r["qt"]!="0"]
    ref=[r for r in read(data,"v2/two_by_two.csv") if r["c7"]=="False"]
    nref=sum(int(r["n"]) for r in ref);retref=sum(int(r["n"]) for r in ref if r["R"]=="1")/nref*100
    fig=canvas("F8","Wallets that traded other markets on more days came back more often",
               "461 wallets that tried another market (1.6%) did so only on day 8 of their window of 168 hours and are not shown.\nCame back = trade outside World Cup markets Aug 19 to Oct 17; first 7 days = 7 US Eastern calendar days.","v2/quality.csv + v2/two_by_two.csv",
               "First three bars: from 29,338 wallets that tried another market within 168 hours (461 omitted).\nA day = a US Eastern date (ET) with a trade outside World Cup markets, in the first 7 calendar days.")
    vals=[100*float(r["R"]) for r in rows]+[retref]
    ax=axis(fig,(.09,.28,.86,.40)); positions=[0,1,2,3.6]
    ax.bar(positions,vals,width=.58,color=[BLUE,NAVY,GREEN,GREY])
    ax.axvline(2.8,color=GREY,ls=(0,(4,4)),lw=1.5)
    ax.text(3.6,40,"Reference group",ha="center",fontsize=14.4,color=MUTED,fontweight="bold")
    ax.set(ylim=(0,43),ylabel="Came back");ax.yaxis.set_major_formatter(PercentFormatter(100,decimals=0))
    labels=[f"{r['qt'].replace('-', ' to ')} {'day' if r['qt']=='1' else 'days'}\nn = {int(r['w']):,}" for r in rows]+[f"Never tried in 7 days\nn = {nref:,}"]
    ax.set_xticks(positions,labels)
    for i,v in zip(positions,vals):ax.text(i,v+1.2,f"{number(v)}%",ha="center",fontweight="bold",fontsize=18)
    fig.text(.09,.145,"Days trading in other markets during each wallet's first 7 days",fontsize=14.4,color=MUTED)
    save(fig,out,"f08_activation_quality.png")


def f9(data,out):
    rows=[r for r in read(data,"overview/combo_weekly_tenure.csv") if "2026-06-08"<=r["week"]<="2026-10-12"]
    weeks=sorted({r["week"] for r in rows});x=[date(w) for w in weeks]
    series={t:[sum(float(r["w"]) for r in rows if r["week"]==w and r["tenure"]==t) for w in weeks] for t in ("existing","new")}
    totals=[a+b for a,b in zip(series["existing"],series["new"])];peak=max(totals)
    post=[v for w,v in zip(weeks,totals) if w>="2026-07-20"];mean=sum(post)/len(post)
    fig=canvas("F9","Combos launched with the World Cup and kept ~4,000 wallets a week",
               "A combo puts 2 to 10 picks from different markets into one bet that pays only if every pick is right;\noffered on sports and esports markets. Weeks start Monday (US Eastern Time); Oct 12 to 17 is partial (6 days).\nSide panel: regular new wallets; came back = trade outside World Cup markets Aug 19 to Oct 17; the group that used combos only after the final is omitted.","overview/combo_weekly_tenure.csv + v2/combo_clean.csv")
    ax=axis(fig,(.08,.27,.57,.44));bottom=[0]*len(x)
    for t,color,label in [("existing",NAVY,"Existing wallets"),("new",BLUE,"New wallets")]:
        bars=ax.bar(x,series[t],bottom=bottom,width=5.4,color=color,label=label)
        bars[-1].set_alpha(.35);bottom=series[t]
    ax.set(ylim=(0,38500),xlim=(date("2026-06-04"),date("2026-10-19")),ylabel="Wallets per week")
    ax.set_yticks([0,10000,20000,30000]);ax.yaxis.set_major_formatter(FuncFormatter(lambda v,p:f"{v:,.0f}"))
    ax.set_xticks([date(d) for d in ["2026-06-08","2026-07-06","2026-08-03","2026-08-31","2026-10-12"]]);ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    ax.axvline(date("2026-07-19"),color=MUTED,ls=(0,(4,4)),lw=1.5)
    ax.text(date("2026-07-22"),33500,"Final · Jul 19",fontsize=13,color=MUTED)
    ax.text(date("2026-06-29"),peak+1700,f"Peak · {peak:,.0f}",ha="center",fontweight="bold",fontsize=14.4)
    ax.annotate("Launch · Jun 10",xy=(date("2026-06-10"),9604),xytext=(date("2026-06-06"),24000),fontsize=13,arrowprops={"arrowstyle":"-","color":MUTED})
    ax.hlines(mean,date("2026-07-20"),date("2026-10-12"),color=GREEN,ls=(0,(4,3)),lw=2)
    ax.text(date("2026-08-05"),14500,f"~{round(mean/10)*10:,} / week\n{mean/peak:.1%} of peak",color=GREEN,fontweight="bold",linespacing=1.4)
    ax.annotate("Partial week",xy=(x[-1],totals[-1]),xytext=(date("2026-10-17"),8500),ha="right",fontsize=13,color=MUTED,arrowprops={"arrowstyle":"-","color":MUTED})
    fig.text(.085,.76,"● Existing wallets",color=NAVY,fontsize=14.4,fontweight="bold")
    fig.text(.27,.76,"● New wallets",color=BLUE,fontsize=14.4,fontweight="bold")
    side=axis(fig,(.73,.35,.22,.31),grid="y")
    cmp={r["grp"]:r for r in read(data,"v2/combo_clean.csv")}
    keys=["combo_before_final","no_combo"];v=[100*float(cmp[k]["R"]) for k in keys]
    side.bar([0,1],v,color=[GREEN,GREY],width=.54);side.set(ylim=(0,25));side.set_yticks([0,10,20],['0%','10%','20%'])
    side.set_xticks([0,1],[f"Used before\nJul 20\nn = {int(cmp[keys[0]]['n']):,}",f"No combo\n\nn = {int(cmp[keys[1]]['n']):,}"])
    for i,val in enumerate(v):side.text(i,val+1,f"{number(val)}%",ha="center",fontweight="bold",fontsize=17)
    fig.text(.73,.72,"Came back",fontsize=18,fontweight="bold")
    save(fig,out,"f09_combo_weekly.png")


def f10(data, out):
    rows = {r['family']: r for r in read(data, 'overview/bases_family.csv')}
    grp = [('Tournament team markets', ['tournament_team'], AMBER),
           ('Single match markets', ['match'], NAVY),
           ('Other', ['special', 'tournament_player', 'tournament_other'], GREY)]
    val = {k: [sum(float(rows[f][k]) for f in fams) / 1e9 for _, fams, _ in grp] for k in ('notional', 'buyer_spend')}
    tot = {k: sum(v) for k, v in val.items()}
    fig = canvas('F10', 'Volume is not money',
                   'World Cup markets; official volume counts each traded share at its $1 payout. Money paid = dollars paid for shares.',
                   'overview/bases_family.csv',
                   'Shares in low probability outcomes cost cents but count as $1 in official volume.\n'
                   'Most of the gap is in tournament team markets, such as "Which team will win the World Cup?"')
    ax = axis(fig, (.26, .17, .67, .43), grid='x')
    for i, key in enumerate(('notional', 'buyer_spend')):
        left = 0
        for (name, _, col), v in zip(grp, val[key]):
            ax.barh(i, v, left=left, color=col, height=.45, edgecolor='white', linewidth=2)
            if v > 1.2:
                ax.text(left + v / 2, i, f'${number(v)}B', ha='center', va='center', fontsize=16, fontweight='bold',
                        color='white' if col != GREY else INK)
            left += v
        ax.text(left + .25, i, f'${number(tot[key])}B', va='center', fontsize=24, fontweight='bold')
    # small segments on the money bar: one label under the bar
    t, o = val['buyer_spend'][0], val['buyer_spend'][2]
    ax.text(3.3, 1.52, f'team ${number(t)}B · other ${number(o)}B',
            fontsize=14.4, color=MUTED, ha='center', va='center')
    ax.set(xlim=(0, 12), ylim=(1.75, -.65), xlabel='Billions of dollars')
    ax.set_xticks([0, 2, 4, 6, 8, 10], ['$0B', '$2B', '$4B', '$6B', '$8B', '$10B'])
    ax.set_yticks([0, 1], ['Official volume', 'Money actually paid'])
    x = .26
    for name, _, col in grp:
        fig.patches.append(FancyBboxPatch((x, .673), .016, .026, boxstyle='square,pad=0', color=col, transform=fig.transFigure, figure=fig))
        fig.text(x + .022, .686, name, fontsize=14.4, va='center', color=INK)
        x += .03 + len(name) * .0088
    save(fig, out, 'f10_volume_vs_money.png')

def f11(data,out):
    rows=read(data,"v2/sensitivity.csv")
    fig=canvas("F11","Nine threshold choices: the return rate barely moves (10.3% to 10.4%)",
               "First row = thresholds used in the analysis; each metric has its own axis. MM = market maker.\nTried = trade outside World Cup markets within 168 hours; came back = Aug 19 to Oct 17; MM share = market makers' share of money paid.","v2/sensitivity.csv")
    labels=fig.add_axes((.035,.21,.48,.51));labels.set(xlim=(0,1),ylim=(8.5,-.5));labels.axis("off")
    labels.axhspan(-.5,.5,color=GREEN,alpha=.08)
    for i,r in enumerate(rows):
        label=f"≥{r['days']} paid days & ≥${int(r['d1']):,}, or ≥${int(r['big']):,} · bots ≥{int(r['hf']):,}/day"
        labels.text(.015,i,label,va="center",fontsize=14.4,fontweight="bold" if i==0 else "normal",color=NAVY if i==0 else INK)
    fig.text(.042,.755,"Wallet type thresholds",fontsize=14.4,fontweight="bold")
    for left,key,title,limits,ticks,dec in [(.54,"c7_new","Tried",(22.9,24.2),[23,24],1),(.69,"r_new","Came back",(10.1,10.9),[10.2,10.8],1),(.84,"mm_share","MM share",(64,84),[65,80],0)]:
        ax=axis(fig,(left,.21,.115,.51),grid="x");ax.set(xlim=limits,ylim=(8.5,-.5));ax.set_yticks([])
        ax.set_xticks(ticks,[f"{v}%" for v in ticks]);ax.axhspan(-.5,.5,color=GREEN,alpha=.08)
        for i,r in enumerate(rows):
            v=100*float(r[key]);color=GREEN if i==0 else NAVY
            ax.scatter(v,i,s=65,color=color,zorder=3)
            ax.annotate(f"{number(v,dec)}%",(v,i),xytext=(9,0),textcoords="offset points",va="center",fontsize=14.4,fontweight="bold",color=color)
        fig.text(left,.755,title,fontsize=14.4,fontweight="bold")
    save(fig,out,"f11_threshold_sensitivity.png")


def f12(data,out):
    rows=read(data,"v2/auc_calendar.csv")
    labels={"first_bet_usd":"First bet size","first_bet_price":"First bet price","tried_other_7d":"Tried another market in 7 days","markets_week1":"World Cup markets traded in the first 7 days","trades_week1":"Trades in the first 7 days","active_days_week1":"Active days in the first 7 days"}
    fig=canvas("F12","First bet size and price show almost no signal; the first 7 days do",
               "Single signal AUC for coming back (trade outside World Cup markets Aug 19 to Oct 17); 125,551 regular new wallets.\n13,008 came back; first 7 days = 7 calendar days from the first trade; raw AUC below 0.5 = slightly reversed relationship.","v2/auc_calendar.csv")
    ax=axis(fig,(.39,.25,.54,.48),grid="x")
    for i,r in enumerate(rows):
        v=float(r["auc"]);color=GREY if i<2 else BLUE if i==2 else GREEN
        ax.barh(i,v-.5,left=.5,height=.52,color=color)
        ax.text(v-.007 if v<.5 else v+.007,i,f"{number(v,3)}",ha="right" if v<.5 else "left",va="center",fontweight="bold",color=MUTED if i<2 else color)
    ax.axvline(.5,color=MUTED,lw=1.5,ls=(0,(4,4)))
    ax.set(xlim=(.45,.75),ylim=(5.7,-.7),xlabel="Raw AUC, each signal on its own")
    ax.set_xticks([.45,.5,.55,.6,.65,.7,.75]);ax.set_yticks(range(6),[labels[r["f"]] for r in rows])
    ax.text(.5,-.95,"0.5 = no signal",ha="center",fontsize=14.4,color=MUTED)
    save(fig,out,"f12_single_signal_auc.png")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,default=ROOT/"data/sample")
    parser.add_argument("--output-dir",type=Path,default=ROOT/"reports/figures")
    parser.add_argument("--check-only",action="store_true",help="Validate CSVs without rendering or writing files")
    args=parser.parse_args()
    preflight(args.data_dir)
    print("Data validation passed.")
    if args.check_only:return
    print(f"Font: {configure()}")
    args.output_dir.mkdir(parents=True,exist_ok=True)
    for draw in (f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12):draw(args.data_dir,args.output_dir)


if __name__=="__main__":
    main()
