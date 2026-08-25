"""🌱 Idea Garden — minimal Streamlit UI.

A thin window over the Idea Garden Agent. It visualizes the garden, lets you feed an
opportunity, streams the agent's autonomous reasoning, shows the reactivation + Bloom,
and lets the human decide (Accept / Explore / Keep Dormant / Reject).

Run locally:
    streamlit run idea_garden/app.py
"""
from __future__ import annotations

import os
import sys

# Ensure the package is importable when Streamlit runs this file directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st  # noqa: E402

from idea_garden import config  # noqa: E402
from idea_garden.invoke import stream_analysis  # noqa: E402
from idea_garden.storage import get_store  # noqa: E402

LIFECYCLE_EMOJI = {
    "ACTIVE": "🌱",
    "DORMANT": "💤",
    "REACTIVATED": "🌿",
    "GROWING": "🌸",
    "ARCHIVED": "🥀",
}

st.set_page_config(page_title="Idea Garden", page_icon="🌱", layout="wide")


def _demo_opportunity() -> str:
    path = os.path.join(config.DATA_DIR, "demo_opportunity.txt")
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def render_garden():
    store = get_store()
    seeds = sorted(store.list_seeds(), key=lambda s: s["title"])
    cols = st.columns(len(seeds) if seeds else 1)
    for col, seed in zip(cols, seeds):
        with col:
            emoji = LIFECYCLE_EMOJI.get(seed.get("lifecycle_state"), "🌱")
            st.markdown(f"### {emoji} {seed['title']}")
            st.caption(seed.get("lifecycle_state", ""))
            st.write(seed["description"])
            with st.expander("Details"):
                st.write("**Capabilities**")
                for c in seed.get("capabilities", []):
                    st.write(f"- {c}")
                st.write("**Tags:** " + ", ".join(seed.get("tags", [])))


def render_blooms():
    blooms = get_store().list_blooms()
    if not blooms:
        st.info("No Blooms yet. Feed the garden an opportunity to grow one.")
        return
    for bloom in reversed(blooms):
        with st.container(border=True):
            st.markdown(f"## 🌸 {bloom['proposed_concept']}")
            st.write(f"**Opportunity:** {bloom['opportunity']}")
            st.write("**Combines seeds:** " + ", ".join(bloom.get("seed_ids", [])))
            st.write(f"**Why these connect:** {bloom.get('reasoning', '')}")
            st.write(f"**♻️ Reuse:** {bloom.get('reuse_estimate', '')}")
            st.write(f"**🛠 New work:** {bloom.get('new_work', '')}")
            st.write(f"*Status: {bloom.get('status', 'PROPOSED')}*")

            st.markdown("**🤝 Your decision:**")
            c1, c2, c3, c4 = st.columns(4)
            bid = bloom["bloom_id"]
            if c1.button("✅ Accept", key=f"acc-{bid}"):
                _decide_bloom(bloom, "ACCEPTED")
            if c2.button("🔍 Explore", key=f"exp-{bid}"):
                _decide_bloom(bloom, "EXPLORE")
            if c3.button("💤 Keep Dormant", key=f"dorm-{bid}"):
                _decide_bloom(bloom, "KEPT_DORMANT")
            if c4.button("❌ Reject", key=f"rej-{bid}"):
                _decide_bloom(bloom, "REJECTED")


def _decide_bloom(bloom: dict, decision: str):
    """Persist the human decision and, for Accept, mark combined seeds as GROWING."""
    store = get_store()
    bloom["status"] = decision
    # Re-record: LocalStore/DynamoStore both upsert blooms by id via record_bloom on put.
    store.record_bloom(bloom) if False else None  # avoid duplicate; update in place
    _update_bloom_status(store, bloom["bloom_id"], decision)
    if decision == "ACCEPTED":
        for sid in bloom.get("seed_ids", []):
            store.update_seed_lifecycle(
                sid, "GROWING", f"Human accepted Bloom {bloom['bloom_id']}."
            )
    st.success(f"Decision recorded: {decision}")
    st.rerun()


def _update_bloom_status(store, bloom_id: str, status: str):
    """Update a bloom's status in place across either backend."""
    blooms = store.list_blooms()
    for b in blooms:
        if b["bloom_id"] == bloom_id:
            b["status"] = status
            # DynamoStore.record_bloom does put_item (upsert); LocalStore appends, so
            # for local we rewrite the whole list.
            if hasattr(store, "_write"):
                store._write(config.LOCAL_BLOOMS_FILE, blooms)
            else:
                store.record_bloom(b)
            break


# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #
st.title("🌱 Idea Garden")
st.caption(
    "An autonomous agent that remembers your ideas, notices when the world makes an old "
    "one relevant again, and proposes what to grow next. "
    f"Backend: {'DynamoDB' if config.USE_DYNAMODB else 'local'} · "
    f"Agent: {config.AGENT_BACKEND}"
)

with st.sidebar:
    st.header("Controls")
    if st.button("🔄 Reset garden to demo state"):
        store = get_store()
        if hasattr(store, "reset_seeds"):
            store.reset_seeds()
            if hasattr(store, "_write"):
                store._write(config.LOCAL_BLOOMS_FILE, [])
            st.success("Garden reset.")
            st.rerun()
        else:
            st.warning("Reset is only available on the local backend.")

st.subheader("Your Garden")
render_garden()

st.divider()
st.subheader("🌍 Feed an opportunity")
opportunity = st.text_area(
    "Describe a new challenge, problem, or technology:",
    value=_demo_opportunity(),
    height=180,
)

if st.button("🤖 Analyze my Garden", type="primary"):
    st.markdown("#### 🤖 Agent reasoning (live)")
    reasoning_box = st.empty()
    tool_log = st.empty()
    accumulated = []
    tools_used = []
    with st.spinner("The agent is reasoning over your garden..."):
        for ev in stream_analysis(opportunity):
            if ev["type"] == "text":
                accumulated.append(ev["data"])
                reasoning_box.markdown("".join(accumulated))
            elif ev["type"] == "tool":
                tools_used.append(ev["name"])
                tool_log.caption("🔧 tools used: " + " → ".join(tools_used))
    st.success("Analysis complete. The garden has been updated below.")
    st.rerun()

st.divider()
st.subheader("🌸 Proposed Blooms")
render_blooms()
