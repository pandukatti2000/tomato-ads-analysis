"""Makes the 2-page readout for executives: app/web/readout.pdf

    python readout/build.py

The numbers come from the database. Microsoft Edge or Chrome turns the page into a PDF.
"""
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import incrementality as inc  # noqa: E402
from db import sql  # noqa: E402

OUTPUT = ROOT / "app" / "web" / "readout.pdf"
BLUE, ORANGE, INK, GREY, LINE = "#257de0", "#f47230", "#191919", "#666666", "#e7e7e7"
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 9, "svg.fonttype": "none", "axes.edgecolor": "#c2c2c2",
                     "text.color": INK, "axes.labelcolor": GREY, "xtick.color": GREY, "ytick.color": GREY})


def chart(width, height, draw):
    fig, ax = plt.subplots(figsize=(width, height))
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
    draw(ax)
    out = io.StringIO()
    fig.savefig(out, format="svg", bbox_inches="tight", transparent=True)
    plt.close(fig)
    return out.getvalue()[out.getvalue().index("<svg"):]


def effect_chart(weekly):
    def draw(ax):
        ax.grid(axis="y", color=LINE)
        ax.fill_between(weekly["week_no"], weekly["ci_low"], weekly["ci_high"], color=BLUE, alpha=.12, linewidth=0)
        ax.plot(weekly["week_no"], weekly["effect"], color=BLUE, linewidth=2)
        ax.axvline(8.5, color=GREY, linestyle=(0, (6, 4)), linewidth=1.2)
        ax.text(8.65, 3.6, "Boost launches", color=GREY)
        ax.set_xticks(range(1, 17))
        ax.set_xlabel("Week")
    return chart(7, 2.1, draw)


def segment_chart(segments):
    def draw(ax):
        rows = segments.iloc[::-1]
        labels = {"Small": "Small restaurants (under 20 orders a week)", "Medium": "Medium (20 to 34 orders)",
                  "Large": "Large (over 34 orders)", "Lower bid": "Bids up to ₹10.51 per click",
                  "Higher bid": "Bids above ₹10.51 per click"}
        for y, row in enumerate(rows.itertuples()):
            ax.plot([row.ci_low, row.ci_high], [y, y], color=BLUE, alpha=.35, linewidth=3, solid_capstyle="round")
            ax.plot(row.incremental_roas, y, "o", color=BLUE, markersize=8)
            ax.text(1.42, y, f"{row.incremental_roas:.2f}x", va="center")
        ax.set_yticks(range(len(rows)), [labels[s] for s in rows["segment"]], color=INK)
        ax.axvline(0, color="#c2c2c2", linewidth=1)
        ax.plot([1, 1], [-.5, len(rows) - .5], color=GREY, linestyle=(0, (6, 4)), linewidth=1.2)
        ax.text(1, len(rows) - .35, "₹1 back per ₹1 spent", color=GREY, ha="center")
        ax.set_ylim(-.5, len(rows))
        ax.set_xlabel("Incremental ROAS, with 95% range")
    return chart(5.2, 2.0, draw)


def failed_chart(daily):
    def draw(ax):
        ax.grid(axis="y", color=LINE)
        ax.set_axisbelow(True)
        ax.bar(range(len(daily)), daily["failed"], color=BLUE, width=.7)
        ax.set_xticks(range(0, len(daily), 3), [f"{d.day} {d:%b}" for d in daily["day"]][::3])
        ax.annotate("7.4.0 released", (7, daily["failed"][7]), (3.1, 90), color=GREY, arrowprops={"arrowstyle": "-", "color": GREY})
        ax.annotate("7.4.1 fixes it", (13, daily["failed"][13]), (13.4, 60), color=GREY, arrowprops={"arrowstyle": "-", "color": GREY})
    return chart(7, 1.55, draw)


def page():
    panel = inc.Panel()
    r = inc.results(panel)
    weekly, segments = inc.by_week(panel), inc.segments(panel).set_index("segment", drop=False)
    roas, naive, share, cost = (r.loc[m] for m in ("incremental_roas", "naive_roas_same_period",
                                                    "incremental_share_of_credited_orders", "ad_cost_per_extra_order"))
    price = sql("""select sum(cost_inr) / count(*) as paid from mart.fct_clicks k
                   join mart.dim_restaurant r using (restaurant_id) join mart.dim_city c using (city)
                   where c.launch_group = 'early' and week_no between 9 and 16""")["paid"].astype(float)[0]
    over = sql("""select count(*) as days, sum(spend - daily_budget_inr) as amount, count(distinct campaign_id) as campaigns
                  from (select campaign_id, click_date, sum(cost_inr) as spend from mart.fct_clicks group by 1, 2) d
                  join mart.dim_campaign using (campaign_id) where spend > daily_budget_inr""").iloc[0]
    daily = sql("""select order_date::timestamp as day, count(*) filter (where status = 'payment_failed') as failed
                   from mart.fct_orders where city = 'Kolkata' and week_no between 20 and 22 group by 1 order by 1""")
    order_value = roas["value"] * cost["value"]
    worth = roas["value"] * price
    rng = lambda x, f: f"{f(x['ci_low'])} to {f(x['ci_high'])}"
    times, percent, rupees = "{:.2f}x".format, "{:.0f}%".format, "₹{:,.0f}".format
    small, medium, lower, higher = (segments.loc[s] for s in ("Small", "Medium", "Lower bid", "Higher bid"))
    seg = lambda s: f"{times(s['incremental_roas'])} (range {rng(s, times)})"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Tomato Boost: what is true and what to change</title><style>
    @page {{ size: A4; margin: 14mm 16mm; }}
    body {{ font: 10.5pt/1.42 "Segoe UI", sans-serif; color: {INK}; margin: 0; }}
    h1 {{ font-size: 20pt; line-height: 1.2; margin: 0 0 4pt; }} h2 {{ font-size: 13pt; margin: 13pt 0 3pt; }}
    p {{ margin: 3pt 0 6pt; }} .sub, .note {{ color: {GREY}; }} .note {{ font-size: 9pt; }}
    .tiles {{ display: flex; gap: 8pt; margin: 9pt 0; }} .tiles div {{ flex: 1; border: 1px solid #d8d8d8; border-radius: 6pt; padding: 7pt 9pt; }}
    .tiles b {{ display: block; font-size: 18pt; line-height: 1.25; font-weight: 600; }} .tiles span {{ font-size: 9pt; color: {GREY}; }}
    svg {{ width: 100%; height: auto; display: block; }} .second {{ break-before: page; }}
    ol {{ margin: 4pt 0; padding-left: 16pt; }} li {{ margin-bottom: 5pt; }} ul {{ margin: 3pt 0; padding-left: 14pt; }}
    </style>
    <h1>Boost works, but it returns {times(roas['value'])}, not 3x</h1>
    <p class="sub">Tomato Ads, 6 April to 4 October 2026. For the leadership team.</p>
    <p>Restaurants get real extra orders from Boost. But most orders that sales credits to Boost would have happened anyway.
    For every ₹1 a restaurant spends, it gets about ₹{roas['value']:.2f} in extra sales. We should stop selling Boost on 3x and change how it is priced.</p>
    <div class="tiles">
      <div><span>ROAS the way sales counts it</span><b>{times(naive['value'])}</b><span>every order within 24 hours after a click</span></div>
      <div><span>Incremental ROAS</span><b>{times(roas['value'])}</b><span>95% range {rng(roas, times)}</span></div>
      <div><span>Credited orders that were extra</span><b>{percent(share['value'])}</b><span>95% range {rng(share, percent)}</span></div>
      <div><span>Ad cost per extra order</span><b>{rupees(cost['value'])}</b><span>the order itself is worth about {rupees(order_value)}</span></div>
    </div>
    <h2>How we know</h2>
    <p>Boost launched in Bengaluru, Hyderabad, Pune and Chennai on 1 June, eight weeks before the other five cities. For those weeks we compared
    advertisers in the early cities with restaurants in the late cities that bought Boost later. Both groups chose Boost, so the main difference is timing.</p>
    <p><b>Extra orders per restaurant per week, early minus late advertisers</b></p>
    {effect_chart(weekly)}
    <ul>
      <li><b>Before launch the groups moved together.</b> A pretend launch in week 5 shows an effect of {r.loc['check_fake_launch_in_week_5', 'value']:.2f} orders, which is close to zero.</li>
      <li><b>All 4 early cities gained more than all 5 late cities.</b> By luck alone, that would happen about 1 time in 126.</li>
      <li><b>The second launch agrees:</b> about {r.loc['check_second_launch', 'value']:.1f} extra orders a week, against {r.loc['extra_orders_per_restaurant_week', 'value']:.1f} in the first.</li>
      <li><b>Other restaurants did not lose orders,</b> so Boost does not seem to just move orders around.</li>
    </ul>
    <h2>What we do not know yet</h2>
    <p>Restaurants chose to buy Boost, so this is an estimate and not a controlled experiment. It covers the first eight weeks in four cities.
    It does not count customers who keep coming back later. It measures sales, not profit, so the real return to a restaurant is lower.</p>

    <h1 class="second">What to change</h1>
    <h2>Pricing</h2>
    <p>A click costs a restaurant ₹{price:.2f} on average and brings about ₹{worth:.2f} in extra sales. At today's results, a restaurant gets its money back in sales only if a click costs about ₹{worth:.0f}.</p>
    <ol>
      <li><b>Test lower click prices.</b> Restaurants with lower bids got {seg(lower)}. Those with higher bids got {seg(higher)}. Paying more did not bring a better result.</li>
      <li><b>Respect daily budgets.</b> {over['campaigns']:.0f} campaigns went over their limit on {over['days']:,.0f} campaign days, by {rupees(over['amount'])} in total. Fix the cap and consider refunds.</li>
    </ol>
    <h2>Targeting</h2>
    <ol start="3">
      <li><b>Focus sales on restaurants with at least 20 orders a week.</b> Medium ones got {seg(medium)}. For small ones we found no clear gain: {seg(small)}. Test before selling to them.</li>
      <li><b>Hold back 10% of new advertisers at random for four weeks.</b> This gives a clean measure every month and settles the open questions here.</li>
      <li><b>Show both numbers to restaurants:</b> orders after a click, and how many were probably extra. The new restaurant dashboard does this.</li>
    </ol>
    {segment_chart(segments)}
    <p class="note">The ranges overlap, so these group differences are ideas to test and not proven facts.</p>
    <h2>A separate problem: Kolkata lost about ₹3.35 lakh in week 21</h2>
    <p>Sales in Kolkata fell 20.9% from 24 to 30 August. The cause was not Boost and not the heavy rain that week. Android version 7.4.0 went live only in Kolkata,
    and 64% of its UPI payments failed. Failures stopped when version 7.4.1 arrived. The national total rose 0.67% that week, which hid the problem.</p>
    <p><b>Failed payments per day in Kolkata</b></p>
    {failed_chart(daily)}
    <p><b>Change:</b> release new versions to a small share of users first, and watch payment failures by city and app version. The alert in our dashboard would have flagged this at the end of day one.</p>
    </html>"""


def build():
    browser = next((b for b in BROWSERS if Path(b).exists()), None) or shutil.which("chromium") or shutil.which("google-chrome")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        source = Path(folder) / "readout.html"
        source.write_text(page(), encoding="utf-8")
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={folder}/profile",
                        f"--print-to-pdf={OUTPUT}", source.as_uri()], check=True, capture_output=True, timeout=60)


if __name__ == "__main__":
    build()
    print("saved", OUTPUT)
