"""How many orders did Boost really add? A difference-in-differences estimate.

    python incrementality.py     prints the results

Idea: Boost launched in 4 cities on 1 June (week 9) and in 5 cities on 27 July (week 17).
In weeks 9 to 16, compare
    advertisers in the early cities, who had Boost,
    with restaurants in the late cities that bought Boost later, who did not have it yet.
Both groups chose to buy Boost, so this is fairer than comparing buyers with non-buyers.

effect = (early: weeks 9-16 minus weeks 1-8) - (late: weeks 9-16 minus weeks 1-8)
"""
from itertools import combinations

import numpy as np
import pandas as pd

from db import engine, sql

PRE = list(range(1, 9))     # before any launch
POST = list(range(9, 17))   # early cities have Boost, late cities do not
FULL = list(range(12, 17))  # every early campaign has started
DRAWS = 2000


class Panel:
    """Weekly numbers for every restaurant: one row per restaurant, one column per week."""

    def __init__(self):
        weekly = sql("""
            select r.restaurant_id, r.city, c.launch_group, r.ran_boost, d.week_no,
                   coalesce(o.orders, 0) as orders, coalesce(o.gmv, 0)::float as gmv,
                   coalesce(o.credited_orders, 0) as credited_orders,
                   coalesce(o.credited_gmv, 0)::float as credited_gmv,
                   coalesce(k.spend, 0)::float as spend
            from mart.dim_restaurant r
            join mart.dim_city c on c.city = r.city
            cross join (select distinct week_no from mart.dim_date) d
            left join (
                select restaurant_id, week_no, count(*) as orders, sum(items_value_inr) as gmv,
                       count(*) filter (where after_boost_click) as credited_orders,
                       sum(items_value_inr) filter (where after_boost_click) as credited_gmv
                from mart.fct_orders where is_delivered group by 1, 2
            ) o on o.restaurant_id = r.restaurant_id and o.week_no = d.week_no
            left join (
                select restaurant_id, week_no, sum(cost_inr) as spend from mart.fct_clicks group by 1, 2
            ) k on k.restaurant_id = r.restaurant_id and k.week_no = d.week_no
        """)
        for column in ("orders", "gmv", "credited_orders", "credited_gmv", "spend"):
            setattr(self, column, weekly.pivot(index="restaurant_id", columns="week_no", values=column).sort_index())
        info = weekly.drop_duplicates("restaurant_id").set_index("restaurant_id").sort_index()
        self.city = info["city"].to_numpy()
        early, boost = (info["launch_group"] == "early").to_numpy(), info["ran_boost"].to_numpy()
        self.groups = {
            "early advertisers": np.where(early & boost)[0],
            "late advertisers": np.where(~early & boost)[0],
            "early non-advertisers": np.where(early & ~boost)[0],
            "late non-advertisers": np.where(~early & ~boost)[0],
        }

    def change(self, table, after=POST, before=PRE):
        """Average weekly change for each restaurant."""
        return (table[after].mean(axis=1) - table[before].mean(axis=1)).to_numpy()


def interval(estimate, *groups):
    """95% range: repeat the estimate on random re-samples of the restaurants."""
    rng = np.random.default_rng(0)
    draws = [estimate(*(rng.choice(g, len(g)) for g in groups)) for _ in range(DRAWS)]
    return np.percentile(draws, [2.5, 97.5])


def difference(values):
    return lambda treated, control: values[treated].mean() - values[control].mean()


def results(panel=None):
    p = panel or Panel()
    early, late = p.groups["early advertisers"], p.groups["late advertisers"]
    early_other, late_other = p.groups["early non-advertisers"], p.groups["late non-advertisers"]
    rows = []

    def add(name, estimate, groups, unit, note):
        low, high = interval(estimate, *groups)
        rows.append((name, estimate(*groups), low, high, unit, note))

    # Main results
    orders = p.change(p.orders)
    spend = p.spend[POST].sum(axis=1).to_numpy()
    aov = p.gmv.to_numpy()[early].sum() / p.orders.to_numpy()[early].sum()
    extra_orders = lambda t, c: difference(orders)(t, c) * len(POST) * len(early)
    credited = p.credited_orders[POST].to_numpy()

    def incremental_roas(t, c):
        return difference(orders)(t, c) * len(POST) * aov / spend[t].mean()

    add("incremental_roas", incremental_roas, (early, late), "x",
        "Extra orders times average order value, divided by ad spend. Early cities, weeks 9 to 16.")
    add("naive_roas_same_period", lambda t: p.credited_gmv[POST].to_numpy()[t].sum() / spend[t].sum(), (early,), "x",
        "Every order within 24 hours after a click counts. Same restaurants and weeks as incremental_roas.")
    add("incremental_orders", extra_orders, (early, late), "orders", "Total extra orders. Early cities, weeks 9 to 16.")
    add("incremental_share_of_credited_orders",
        lambda t, c: 100 * difference(orders)(t, c) * len(POST) / credited[t].sum(axis=1).mean(), (early, late), "%",
        "Extra orders as a share of the orders that sales credits to Boost.")
    add("extra_orders_per_restaurant_week", difference(p.change(p.orders, FULL)), (early, late), "orders",
        "Weeks 12 to 16, when every early campaign was running.")
    add("ad_cost_per_extra_order", lambda t, c: spend[t].mean() / (difference(orders)(t, c) * len(POST)), (early, late),
        "INR", "Ad spend divided by extra orders.")
    # Checks
    gmv = p.change(p.gmv)
    add("check_incremental_roas_from_gmv",
        lambda t, c: difference(gmv)(t, c) * len(POST) / spend[t].mean(), (early, late), "x",
        "Same method on GMV instead of orders. Noisier, because order values vary.")
    add("check_fake_launch_in_week_5", difference(p.change(p.orders, [5, 6, 7, 8], [1, 2, 3, 4])), (early, late),
        "orders", "Before any launch. Should be close to 0.")
    slope = p.orders[PRE].to_numpy() @ (np.arange(8) - 3.5) / 42
    add("check_trend_gap_before_launch", difference(slope), (early, late), "orders per week",
        "Difference in weekly growth before launch. Should be close to 0.")
    add("check_other_restaurants", difference(p.change(p.orders, FULL)), (early_other, late_other), "orders",
        "Restaurants without Boost. Below 0 would mean Boost took orders from them.")
    add("check_control_non_advertisers", difference(p.change(p.orders, FULL)), (early, early_other), "orders",
        "Less fair control group: advertisers were already growing faster. Overstates the effect.")
    add("check_second_launch", difference(p.change(p.orders, [22, 23, 24, 25, 26], [13, 14, 15, 16])), (late, early),
        "orders", "Late cities after 27 July, compared with early advertisers.")
    return pd.DataFrame(rows, columns=["metric", "value", "ci_low", "ci_high", "unit", "note"]).set_index("metric")


def segments(panel):
    """Incremental ROAS for groups of advertisers. The ranges are wide, so treat these as ideas to test."""
    p, orders = panel, panel.change(panel.orders)
    spend = p.spend[POST].sum(axis=1).to_numpy()
    before = p.orders[PRE].mean(axis=1)
    bid = sql("select restaurant_id, cpc_bid_inr::float as bid from mart.dim_campaign").set_index("restaurant_id")["bid"]
    bid = bid.reindex(p.orders.index)
    buyers = bid.notna()
    size = pd.qcut(before[buyers], 3, labels=["Small", "Medium", "Large"]).reindex(before.index)
    price = pd.Series(np.where(bid <= bid.median(), "Lower bid", "Higher bid"), index=bid.index).where(buyers)
    rows = []
    for column in (size, price):
        for name in [v for v in ("Small", "Medium", "Large", "Lower bid", "Higher bid") if (column == v).any()]:
            inside = (column == name).to_numpy()
            early, late = ([i for i in p.groups[g] if inside[i]] for g in ("early advertisers", "late advertisers"))
            aov = p.gmv.to_numpy()[early].sum() / p.orders.to_numpy()[early].sum()
            roas = lambda t, c: difference(orders)(t, c) * len(POST) * aov / spend[t].mean()
            low, high = interval(roas, early, late)
            typical = before[inside] if column is size else bid[inside]
            rows.append((name, roas(early, late), low, high, typical.min(), typical.max(), len(early), len(late)))
    return pd.DataFrame(rows, columns=["segment", "incremental_roas", "ci_low", "ci_high", "from", "to", "early", "late"])


def by_week(panel):
    """Gap between early and late advertisers each week, minus the average gap before launch."""
    early, late = panel.groups["early advertisers"], panel.groups["late advertisers"]
    out = []
    for week in PRE + POST:
        values = panel.change(panel.orders, [week])
        low, high = interval(difference(values), early, late)
        out.append((week, difference(values)(early, late), low, high))
    return pd.DataFrame(out, columns=["week_no", "effect", "ci_low", "ci_high"])


def city_test(panel):
    """Change per city, and how often a random choice of 4 'early' cities would show an effect this big."""
    values, advertisers = panel.change(panel.orders, FULL), np.concatenate(
        [panel.groups["early advertisers"], panel.groups["late advertisers"]])
    cities = pd.DataFrame({"city": panel.city[advertisers], "change": values[advertisers]})
    real = set(panel.city[panel.groups["early advertisers"]])

    def effect(chosen):
        picked = cities["city"].isin(chosen)
        return cities.loc[picked, "change"].mean() - cities.loc[~picked, "change"].mean()

    all_effects = [effect(c) for c in combinations(sorted(cities["city"].unique()), len(real))]
    table = cities.groupby("city")["change"].mean().to_frame("extra_orders_per_week")
    table["launch_group"] = ["early" if c in real else "late" for c in table.index]
    chance = np.mean(np.array(all_effects) >= effect(real) - 1e-9)
    return table.sort_values("extra_orders_per_week", ascending=False), chance


def save(panel=None):
    """Stores the results as tables, so that the dashboards and the AI analyst can read them."""
    p = panel or Panel()
    with engine.begin() as conn:
        results(p).reset_index().to_sql("boost_incrementality", conn, schema="mart", if_exists="replace", index=False)
        by_week(p).to_sql("boost_effect_by_week", conn, schema="mart", if_exists="replace", index=False)


if __name__ == "__main__":
    panel = Panel()
    pd.set_option("display.width", 200)
    print(results(panel)[["value", "ci_low", "ci_high", "unit"]].round(2).to_string())
    print("\n", segments(panel).round(2).to_string(index=False))
    table, chance = city_test(panel)
    print("\n", table.round(2).to_string(), f"\nChance of this by luck: {chance:.3f}")
