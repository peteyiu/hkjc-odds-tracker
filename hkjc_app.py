import streamlit as st
import requests
import time
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
from collections import defaultdict
import math

ENDPOINT = "https://info.cld.hkjc.com/graphql/base/"
HEADERS = {
    "Content-Type": "application/json",
    "Origin": "https://bet.hkjc.com",
    "Referer": "https://bet.hkjc.com/",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}
ODDS_QUERY = "query sp4e_racing_pmPool($date:String$venueCode:String$oddsTypes:[OddsType]$raceNo:Int){raceMeetings(date:$date venueCode:$venueCode){pmPools(oddsTypes:$oddsTypes raceNo:$raceNo){id status sellStatus oddsType lastUpdateTime oddsLastUpdateTime guarantee minTicketCost name_en name_ch leg{number races}cWinSelections{composite name_ch name_en starters}oddsNodes{combString oddsValue hotFavourite oddsDropValue bankerOdds{combString oddsValue}}}}}"

def fetch_win_odds(race_date, venue, race_no):
    variables = {"date": race_date, "venueCode": venue, "oddsTypes": ["WIN"], "raceNo": race_no}
    payload = {"operationName": "sp4e_racing_pmPool", "query": ODDS_QUERY, "variables": variables}
    try:
        r = requests.post(ENDPOINT, json=payload, headers=HEADERS, timeout=8)
        data = r.json()
        if "errors" in data or not data.get("data", {}).get("raceMeetings"):
            return None
        pools = data["data"]["raceMeetings"][0].get("pmPools", [])
        for pool in pools:
            if pool.get("oddsType") == "WIN":
                return {node["combString"]: float(node["oddsValue"]) for node in pool.get("oddsNodes", []) if node.get("oddsValue")}
        return None
    except:
        return None

st.set_page_config(page_title="HKJC Odds Tracker", layout="wide")
st.title("HKJC Odds Movement Tracker")

col1, col2, col3 = st.columns(3)
with col1:
    race_date = st.text_input("Race Date (YYYY-MM-DD)", "2026-12-13")
with col2:
    venue = st.selectbox("Venue", ["ST", "HV"])
with col3:
    race_no = st.number_input("Race No.", 1, 12, 1)

interval = st.slider("Interval (seconds)", 2, 10, 3)
rounds = st.slider("Total rounds", 10, 60, 20)

if st.button("Start Tracking & Plot", type="primary"):
    progress = st.progress(0)
    status = st.empty()
    chart_placeholder = st.empty()
    summary_placeholder = st.empty()
    
    history = defaultdict(list)
    timestamps = []
    previous = None
    
    for i in range(rounds):
        odds = fetch_win_odds(race_date, venue, race_no)
        now = datetime.now().strftime("%H:%M:%S")
        timestamps.append(now)
        
        if odds:
            for horse, value in odds.items():
                history[horse].append(value)
            previous = odds
        else:
            if previous:
                for horse, value in previous.items():
                    history[horse].append(value)
        
        if history:
            df = pd.DataFrame(history)
            fig, ax = plt.subplots(figsize=(12, 6))
            
            # 根據最後一次賠率從高到低排序（長馬在前）
            final_odds = {horse: values[-1] for horse, values in history.items() if values}
            sorted_horses = sorted(final_odds.keys(), key=lambda h: final_odds[h], reverse=True)
            
            # 固定顏色
            colors = plt.cm.tab20.colors
            
            for i, horse in enumerate(sorted_horses):
                if horse in df.columns:
                    color = colors[i % len(colors)]
                    ax.plot(range(len(df)), df[horse], 
                            label=f"Horse {horse} ({final_odds[horse]:.1f})", 
                            marker="o", markersize=3, color=color)
            
            ax.set_title(f"{race_date} {venue} Race {race_no} — WIN Odds Movement", fontsize=14, fontweight="bold")
            ax.set_xlabel("Measurement Number (each point = one poll)", fontsize=12)
            ax.set_ylabel("Win Odds", fontsize=12)
            ax.legend(bbox_to_anchor=(1.05, 1), loc="upper left", title="Horses (final odds)")
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            chart_placeholder.pyplot(fig)
            plt.close()
        
        status.text(f"Round {i+1}/{rounds} — {now}")
        progress.progress(min(1.0, (i + 1) / rounds))
        
        if i < rounds - 1:
            time.sleep(interval)
    
    if history and len(timestamps) > 1:
        scores = {}
        for horse, values in history.items():
            if len(values) < 2:
                continue
            probs = [1.0 / v for v in values]
            changes = [probs[j] - probs[j-1] for j in range(1, len(probs))]
            
            start_odds = values[0]
            n = len(changes)
            weighted_sum = 0.0
            weight_total = 0.0
            
            for idx, c in enumerate(changes):
                recency = math.exp((idx - (n - 1)) * 0.3)
                
                if c > 0:  # 落飛
                    base_weight = 1.5 + min(start_odds / 10, 3.0)
                else:      # 回飛
                    base_weight = 3.0
                
                w = base_weight * recency
                weighted_sum += c * w
                weight_total += w
            
            scores[horse] = weighted_sum / weight_total if weight_total > 0 else 0
        
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:5]
        
        with summary_placeholder.container():
            st.subheader("Top 5 by Time-Weighted Probability Score")
            for rank, (horse, score) in enumerate(ranked, 1):
                st.write(f"**{rank}. Horse {horse}** — Score **{score:+.4f}**")
            
            if len(ranked) >= 2:
                st.success(f"Quinella Pick 1: {ranked[0][0]}-{ranked[1][0]}")
                if len(ranked) >= 3:
                    st.success(f"Quinella Pick 2: {ranked[0][0]}-{ranked[2][0]}")

st.caption("Data source: HKJC GraphQL (personal use only)")
