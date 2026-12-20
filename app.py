import os
import time
import streamlit as st
from datetime import datetime
from database import load_network, save_network, UPLOAD_DIR, AVATAR_DIR

st.set_page_config(page_title="ChanakyaLink | Campus Engineering Network", page_icon="🔗", layout="wide")

if "engine" not in st.session_state:
    st.session_state.engine = load_network()
if "current_user" not in st.session_state:
    st.session_state.current_user = None

engine = st.session_state.engine


def persist():
    save_network(engine)


def render_avatar(user_obj, width: int = 75):
    if user_obj.avatar_path and os.path.exists(user_obj.avatar_path):
        st.image(user_obj.avatar_path, width=width)
    else:
        fallback = f"https://api.dicebear.com/7.x/initials/svg?seed={user_obj.name.replace(' ', '%20')}&backgroundColor=0a66c2"
        st.image(fallback, width=width)


def format_degree(deg: int) -> str:
    if deg == 1:
        return "1st Degree (Direct Connection)"
    if deg == 2:
        return "2nd Degree (2 Hops)"
    if deg == 3:
        return "3rd Degree (3 Hops)"
    return f"{deg}th Degree ({deg} Hops)"


# =====================================================================
# VIEW 1: ACCOUNTS (SIGN UP / LOG IN)
# =====================================================================
if not st.session_state.current_user:
    st.title("🔗 ChanakyaLink")
    st.subheader("Chanakya University Student Engineering & Project Network")
    st.caption("Powered by In-Memory Adjacency Lists, Bidirectional BFS, Katz Centrality, Fuzzy Tries, Max-Heaps & SHA-256 Auth")

    col_demo, col_auth = st.columns([1.15, 1])
    with col_demo:
        st.info(
            "### Preloaded Campus Accounts (Password: `pass123`)\n"
            "- **sanjana** — B.Tech CSAI, Year 2\n"
            "- **arjun** — B.Tech CSAI, Year 2\n"
            "- **kavya** — B.Tech EVE, Year 3\n"
            "- **rohan** — B.Tech EECS, Year 2\n"
            "- **ananya** — B.Tech CSAI, Year 4\n"
            "- **dev** — B.Tech EVE, Year 2"
        )

    with col_auth:
        t_login, t_signup = st.tabs(["Log In", "Sign Up"])

        with t_login:
            with st.form("login_form"):
                u_in = st.text_input("Username")
                p_in = st.text_input("Password", type="password")
                if st.form_submit_button("Log In", use_container_width=True):
                    if engine.log_in(u_in, p_in):
                        st.session_state.current_user = u_in.strip().lower()
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")

        with t_signup:
            with st.form("signup_form"):
                nu = st.text_input("Unique Username")
                npw = st.text_input("Password", type="password")
                nn = st.text_input("Full Name")
                nprog = st.selectbox("Programme", ["B.Tech CSAI", "B.Tech EVE", "B.Tech EECS", "Other"])
                nyr = st.selectbox("Year", [1, 2, 3, 4], index=1)
                nbio = st.text_area("Short Bio")
                nskills = st.text_input("Skills (comma-separated, e.g., Python, Verilog, MATLAB)")
                navatar = st.file_uploader("Profile Picture (Optional)", type=["png", "jpg", "jpeg"])
                if st.form_submit_button("Create Account", use_container_width=True):
                    avatar_file = ""
                    if navatar and nu.strip():
                        avatar_file = os.path.join(AVATAR_DIR, f"{nu.strip().lower()}_{int(time.time())}_{navatar.name}")
                        with open(avatar_file, "wb") as f:
                            f.write(navatar.getbuffer())
                    sk_list = [s.strip() for s in nskills.split(",") if s.strip()]
                    ok, msg = engine.sign_up(nu, npw, nn, nprog, nyr, nbio, sk_list, avatar_file)
                    if ok:
                        persist()
                        st.success(msg + " Switch to Log In tab.")
                    else:
                        st.error(msg)

# =====================================================================
# VIEW 2: LOGGED-IN CHANAKYALINK DASHBOARD
# =====================================================================
else:
    me = st.session_state.current_user
    profile = engine.users[me]

    with st.sidebar:
        render_avatar(profile, width=90)
        st.title(profile.name)
        st.caption(f"@{me} · {profile.programme} · Year {profile.year}")
        st.write(profile.bio)

        st.markdown("**Skills & Endorsements:**")
        for sk in profile.skills:
            cnt = len(profile.endorsements.get(sk, set()))
            st.caption(f"• **{sk}** ({cnt} endorsement{'s' if cnt != 1 else ''})")

        c1, c2 = st.columns(2)
        c1.metric("Connections", len(engine.adj_list[me]))
        c2.metric("Profile Views", len(profile.recent_viewers))

        if engine.undo_stack.get(me):
            if st.button("↩️ Undo Last Action (Stack)", use_container_width=True):
                ok, msg = engine.undo_last_action(me)
                if ok:
                    persist()
                    st.toast(msg)
                    st.rerun()

        xray = st.toggle("🔬 Engine X-Ray (Live DSA Telemetry)", value=True)
        if xray and engine.telemetry:
            st.caption("In-Memory Algorithm Telemetry:")
            st.json(engine.telemetry)

        st.divider()
        st.subheader("🔔 Notifications (FIFO Queue)")
        if not profile.notifications:
            st.caption("All caught up!")
        for notif in list(profile.notifications)[:5]:
            t_str = datetime.fromtimestamp(notif.timestamp).strftime("%H:%M")
            st.markdown(f"- *{t_str}*: {notif.message}")

        st.divider()
        if st.button("Log Out", use_container_width=True):
            st.session_state.current_user = None
            st.rerun()

    tab_feed, tab_network, tab_messages, tab_search, tab_graph, tab_mine = st.tabs([
        "📰 Home Feed", "🤝 Connections & Graph", "💬 Messages", "🔍 Search & Profiles", "🕸️ Communities", "👤 My Profile"
    ])

    # --- TAB 1: HOME FEED (K-WAY MAX-HEAP MERGE) ---
    with tab_feed:
        col_main, col_side = st.columns([2.2, 1])
        with col_main:
            with st.expander("✍️ Share a Project or Technical Idea", expanded=True):
                with st.form("post_form", clear_on_submit=True):
                    post_text = st.text_area("Describe your project, lab build, or technical idea...")
                    uploaded_img = st.file_uploader("Attach Diagram or Screenshot (Optional)", type=["png", "jpg", "jpeg"])
                    if st.form_submit_button("Publish Post"):
                        img_path = ""
                        if uploaded_img:
                            img_path = os.path.join(UPLOAD_DIR, f"{me}_{int(time.time())}_{uploaded_img.name}")
                            with open(img_path, "wb") as f:
                                f.write(uploaded_img.getbuffer())
                        ok, msg = engine.create_post(me, post_text, img_path)
                        if ok:
                            persist()
                            st.rerun()
                        else:
                            st.warning(msg)

            st.subheader("Connections Feed (Newest First — K-Way Heap Merge)")
            feed_posts = engine.get_home_feed(me)
            if not feed_posts:
                st.info("No posts in your feed yet. Connect with peers or share an update above.")
            for p in feed_posts:
                auth_u = engine.users[p.author]
                ts = datetime.fromtimestamp(p.timestamp).strftime("%d %b %Y, %I:%M %p")
                with st.container(border=True):
                    h_av, h_txt = st.columns([0.14, 0.86])
                    with h_av:
                        render_avatar(auth_u, width=52)
                    with h_txt:
                        st.markdown(f"**{auth_u.name}** (`@{p.author}`) · *{auth_u.programme} (Year {auth_u.year})* · `{ts}`")
                        st.caption(auth_u.bio)

                    st.write(p.content)
                    if p.image_path and os.path.exists(p.image_path):
                        st.image(p.image_path, use_container_width=True)

                    like_label = f"❤️ {len(p.likes)}" if me in p.likes else f"🤍 {len(p.likes)}"
                    if st.button(like_label, key=f"like_{p.post_id}"):
                        engine.toggle_like(me, p.author, p.post_id)
                        persist()
                        st.rerun()

                    with st.expander(f"💬 Comments ({len(p.comments)})"):
                        for c in p.comments:
                            st.markdown(f"**@{c.author}:** {c.text}")
                            for r in c.replies:
                                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;↳ **@{r.author}:** {r.text}")
                            rep_txt = st.text_input("Reply", key=f"rep_in_{c.comment_id}", label_visibility="collapsed", placeholder=f"Reply to @{c.author}...")
                            if st.button("Reply", key=f"rep_btn_{c.comment_id}") and rep_txt.strip():
                                engine.add_comment(me, p.author, p.post_id, rep_txt, parent_comment_id=c.comment_id)
                                persist()
                                st.rerun()

                        new_c = st.text_input("Comment", key=f"c_in_{p.post_id}", label_visibility="collapsed", placeholder="Write a comment...")
                        if st.button("Comment", key=f"c_btn_{p.post_id}") and new_c.strip():
                            engine.add_comment(me, p.author, p.post_id, new_c)
                            persist()
                            st.rerun()

        with col_side:
            st.subheader("🔥 Trending Posts")
            trending = engine.get_trending_posts(me)
            if not trending:
                st.caption("Like or comment on posts to surface trending discussions.")
            for tp in trending:
                with st.container(border=True):
                    st.markdown(f"**@{tp.author}** · ❤️ {len(tp.likes)} · 💬 {len(tp.comments)}")
                    st.caption(tp.content[:100] + ("..." if len(tp.content) > 100 else ""))

    # --- TAB 2: CONNECTIONS, BIDIRECTIONAL BFS & KATZ / JACCARD ---
    with tab_network:
        left, right = st.columns(2)

        with left:
            st.subheader("📥 Incoming Requests (FIFO Queue)")
            reqs = list(engine.pending_requests[me])
            if not reqs:
                st.caption("No pending requests.")
            for snd in reqs:
                rc1, rc2, rc3 = st.columns([3, 1, 1])
                rc1.write(f"**{engine.users[snd].name}** (`@{snd}`) — {engine.users[snd].programme}")
                if rc2.button("Accept", key=f"ac_{snd}"):
                    engine.accept_request(me, snd)
                    persist()
                    st.rerun()
                if rc3.button("Reject", key=f"rj_{snd}"):
                    engine.reject_request(me, snd)
                    persist()
                    st.rerun()

            outgoing = engine.get_outgoing_requests(me)
            if outgoing:
                st.markdown("**Sent Requests (Awaiting Approval):**")
                for recv in outgoing:
                    oc1, oc2 = st.columns([3, 1])
                    oc1.write(f"@{recv}")
                    if oc2.button("Cancel", key=f"can_out_{recv}"):
                        engine.cancel_request(me, recv)
                        persist()
                        st.rerun()

            st.divider()
            st.subheader("✨ People You May Know (Ranked via Max-Heap)")
            rank_metric = st.radio("Ranking Algorithm:", ["Katz Centrality", "Jaccard Similarity"], horizontal=True)
            recs = engine.get_people_you_may_know(me, metric=rank_metric)
            for item in recs:
                cu = engine.users[item["username"]]
                with st.container(border=True):
                    sc1, sc2 = st.columns([0.2, 0.8])
                    with sc1:
                        render_avatar(cu, width=55)
                    with sc2:
                        bridge_tag = " · 🌉 Cross-Branch" if item["cross_branch"] else ""
                        st.markdown(f"**{cu.name}** (`@{cu.username}`) — {cu.programme}{bridge_tag}")
                        st.caption(
                            f"Score: `{item['score']}` | Mutuals: `{item['mutual_count']}` | "
                            f"2-Hop Paths: `{item['paths_len_2']}` | 3-Hop Paths: `{item['paths_len_3']}`"
                        )
                        if st.button("Send Request", key=f"sug_{cu.username}"):
                            _, msg = engine.send_request(me, cu.username)
                            persist()
                            st.toast(msg)
                            st.rerun()

        with right:
            st.subheader("🧭 Degree & Shortest Chain (Bidirectional BFS)")
            others = sorted([u for u in engine.users if u != me])
            sel_user = st.selectbox(
                "Select any student to inspect connection path:",
                others,
                format_func=lambda u: f"{engine.users[u].name} (@{u}) — {engine.users[u].programme}"
            )
            if sel_user:
                deg, path = engine.get_bidirectional_shortest_chain(me, sel_user)
                mutuals = engine.get_mutual_connections(me, sel_user)
                with st.container(border=True):
                    if deg == -1:
                        st.warning("No connection path exists between you and this student.")
                    else:
                        st.success(f"**Distance:** {format_degree(deg)}")
                        st.write("**Shortest Chain:** " + " ➔ ".join(f"`@{node}`" for node in path))
                    st.write(f"**Mutual Connections ({len(mutuals)}):** " + (", ".join(f"@{m}" for m in mutuals) if mutuals else "None"))

            st.divider()
            st.subheader("👥 Your Connections (Adjacency List)")
            for f in sorted(engine.adj_list[me]):
                fc1, fc2 = st.columns([3, 1])
                fc1.write(f"**{engine.users[f].name}** (`@{f}`) — {engine.users[f].programme}")
                if fc2.button("Remove", key=f"rm_{f}"):
                    engine.remove_connection(me, f)
                    persist()
                    st.rerun()

    # --- TAB 3: DIRECT MESSAGING ---
    with tab_messages:
        st.subheader("💬 Direct Messages (Connected Peers)")
        friends_sorted = sorted(list(engine.adj_list[me]))
        if not friends_sorted:
            st.info("Connect with a student first to start messaging.")
        else:
            partner = st.selectbox("Select connection:", friends_sorted, format_func=lambda u: f"{engine.users[u].name} (@{u})")
            if partner:
                msgs = engine.get_conversation(me, partner)
                with st.container(border=True, height=300):
                    if not msgs:
                        st.caption("No messages yet. Say hello!")
                    for m in msgs:
                        t_s = datetime.fromtimestamp(m.timestamp).strftime("%I:%M %p")
                        who = "You" if m.sender == me else f"@{m.sender}"
                        st.markdown(f"**{who}** *({t_s})*: {m.text}")
                with st.form("dm_form", clear_on_submit=True):
                    dm_txt = st.text_input("Type a message...")
                    if st.form_submit_button("Send") and dm_txt.strip():
                        engine.send_direct_message(me, partner, dm_txt)
                        persist()
                        st.rerun()

    # --- TAB 4: SEARCH (FUZZY TRIE + INVERTED SKILL INDEX) ---
    with tab_search:
        st.subheader("🔍 Search Students by Name/Username (Fuzzy Trie) or Skill (Inverted Index)")
        mode = st.radio("Search Mode:", ["By Name / Username (Prefix + Typo Trie)", "By Technical Skill (O(1) Hash Index)"], horizontal=True)
        q = st.text_input("Type query (e.g., 'sa', 'snaj' typo test, or 'Python' / 'Verilog')...")
        if q:
            if "Trie" in mode:
                matches, match_type = engine.search_users(q)
                st.caption(f"Trie Engine Status: **{match_type}** | Found {len(matches)} student(s)")
            else:
                matches = engine.search_by_skill(q)
                st.caption(f"Inverted Skill Index Lookup | Found {len(matches)} student(s)")

            for u_obj in matches:
                with st.container(border=True):
                    c_av, c_inf = st.columns([0.15, 0.85])
                    with c_av:
                        render_avatar(u_obj, width=65)
                    with c_inf:
                        st.markdown(f"### {u_obj.name} (`@{u_obj.username}`)")
                        st.caption(f"{u_obj.programme} · Year {u_obj.year} | {u_obj.bio}")
                        if u_obj.username != me:
                            engine.record_profile_view(me, u_obj.username)
                            sk_cols = st.columns(max(len(u_obj.skills), 1))
                            for idx, sk in enumerate(u_obj.skills):
                                end_cnt = len(u_obj.endorsements.get(sk, set()))
                                endorsed = me in u_obj.endorsements.get(sk, set())
                                btn_lbl = f"{'✅' if endorsed else '👍'} {sk} ({end_cnt})"
                                if sk_cols[idx].button(btn_lbl, key=f"end_{u_obj.username}_{sk}"):
                                    _, msg = engine.toggle_endorse_skill(me, u_obj.username, sk)
                                    persist()
                                    st.toast(msg)
                                    st.rerun()

                            if u_obj.username in engine.adj_list[me]:
                                st.success("Connected")
                            elif me in engine.pending_requests[u_obj.username]:
                                if st.button("Cancel Request", key=f"can_{u_obj.username}"):
                                    engine.cancel_request(me, u_obj.username)
                                    persist()
                                    st.rerun()
                            elif u_obj.username in engine.pending_requests[me]:
                                if st.button("Accept Request", key=f"acc_srch_{u_obj.username}"):
                                    engine.accept_request(me, u_obj.username)
                                    persist()
                                    st.rerun()
                            else:
                                if st.button("Send Request", key=f"snd_{u_obj.username}"):
                                    _, msg = engine.send_request(me, u_obj.username)
                                    persist()
                                    st.toast(msg)
                                    st.rerun()

    # --- TAB 5: COMMUNITIES & ADJACENCY LIST ---
    with tab_graph:
        st.subheader("🕸️ Campus Graph Topology & Communities")
        col_g1, col_g2 = st.columns(2)
        with col_g1:
            st.markdown("**Connected Components (Detected via BFS)**")
            for idx, members in enumerate(engine.get_campus_communities(), 1):
                st.info(f"**Community #{idx}** ({len(members)} students): " + ", ".join(f"`@{m}`" for m in members))
        with col_g2:
            st.markdown("**Live In-Memory Adjacency List $G(V, E)$**")
            st.json({u: sorted(list(nbrs)) for u, nbrs in engine.adj_list.items()})

    # --- TAB 6: MY PROFILE & POSTS ---
    with tab_mine:
        st.subheader("Profile Settings & Your Posts")
        new_pic = st.file_uploader("Update Profile Picture", type=["png", "jpg", "jpeg"], key="update_pic")
        if new_pic and st.button("Save Profile Picture"):
            pic_path = os.path.join(AVATAR_DIR, f"{me}_{int(time.time())}_{new_pic.name}")
            with open(pic_path, "wb") as f:
                f.write(new_pic.getbuffer())
            engine.update_profile_pic(me, pic_path)
            persist()
            st.success("Profile picture updated!")
            st.rerun()

        st.write("**Recent Profile Viewers (Bounded Deque):** " + (", ".join(f"@{v}" for v in profile.recent_viewers) if profile.recent_viewers else "No views yet."))
        st.divider()
        for p in reversed(profile.posts):
            with st.container(border=True):
                ts = datetime.fromtimestamp(p.timestamp).strftime("%d %b %Y, %I:%M %p")
                st.caption(ts)
                st.write(p.content)
                if p.image_path and os.path.exists(p.image_path):
                    st.image(p.image_path, width=350)
                if st.button("Delete Post", key=f"del_{p.post_id}"):
                    engine.delete_post(me, p.post_id)
                    persist()
                    st.rerun()