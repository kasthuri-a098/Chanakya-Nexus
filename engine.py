import hashlib
import os
import time
import heapq
from collections import deque
from models import User, Post, Comment, Notification, DirectMessage


# =====================================================================
# 1. FUZZY-TOLERANT TRIE (PREFIX TREE + 1-EDIT TYPO FALLBACK)
# =====================================================================
class TrieNode:
    def __init__(self):
        self.children: dict[str, TrieNode] = {}
        self.usernames: set[str] = set()


class FuzzySearchTrie:
    def __init__(self):
        self.root = TrieNode()

    def insert(self, token: str, username: str) -> None:
        node = self.root
        for ch in token.lower():
            if ch not in node.children:
                node.children[ch] = TrieNode()
            node = node.children[ch]
            node.usernames.add(username)

    def search_prefix(self, prefix: str) -> tuple[list[str], str]:
        """
        1. Exact prefix traversal in O(L) time.
        2. If 0 exact matches and len(prefix) >= 3, runs bounded 1-edit
           Levenshtein DFS traversal to recover from typos.
        """
        clean = prefix.strip().lower()
        if not clean:
            return [], "Empty Query"

        node = self.root
        exact = True
        for ch in clean:
            if ch not in node.children:
                exact = False
                break
            node = node.children[ch]

        if exact and node.usernames:
            return sorted(list(node.usernames)), "Exact Trie Prefix Match O(L)"

        if len(clean) >= 3:
            fuzzy_hits = set()
            self._dfs_fuzzy(self.root, clean, 0, 1, fuzzy_hits)
            if fuzzy_hits:
                return sorted(list(fuzzy_hits)), "Fuzzy Trie Match (1-Edit Typo Recovery)"

        return [], "No Match"

    def _dfs_fuzzy(self, node: TrieNode, query: str, idx: int, edits_left: int, hits: set[str]) -> None:
        if idx == len(query):
            hits.update(node.usernames)
            return

        target_ch = query[idx]
        for ch, child in node.children.items():
            if ch == target_ch:
                self._dfs_fuzzy(child, query, idx + 1, edits_left, hits)
            elif edits_left > 0:
                self._dfs_fuzzy(child, query, idx + 1, edits_left - 1, hits)  # Substitution
                self._dfs_fuzzy(child, query, idx, edits_left - 1, hits)      # Insertion

        if edits_left > 0:
            self._dfs_fuzzy(node, query, idx + 1, edits_left - 1, hits)       # Deletion


# =====================================================================
# 2. CORE GRAPH & NETWORK ENGINE
# =====================================================================
class ChanakyaLinkEngine:
    def __init__(self):
        # 1. Hash Map: username -> User | O(1) lookup
        self.users: dict[str, User] = {}

        # 2. Undirected Graph G(V, E) via Adjacency Lists: username -> set of neighbors
        self.adj_list: dict[str, set[str]] = {}

        # 3. Directed Pending Edges (FIFO Queue per receiver): receiver -> deque[sender]
        self.pending_requests: dict[str, deque[str]] = {}

        # 4. Fuzzy Prefix Tree for name/username search
        self.trie = FuzzySearchTrie()

        # 5. Inverted Index (Hash Map of Sets): lowercase_skill -> set of usernames
        self.skill_index: dict[str, set[str]] = {}

        # 6. LIFO Undo Stack per user for reversible actions
        self.undo_stack: dict[str, list[tuple]] = {}

        # 7. Direct Messages (Hash Map of FIFO Deques): (u1, u2) -> deque[DirectMessage]
        self.conversations: dict[tuple[str, str], deque[DirectMessage]] = {}

        # 8. Live DSA Execution Telemetry for Engine X-Ray
        self.telemetry: dict[str, dict] = {}

    # ---------------- SECURITY & INDEXING ----------------
    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()

    def _notify(self, target_user: str, message: str) -> None:
        if target_user in self.users:
            self.users[target_user].notifications.appendleft(Notification(message))

    def index_user(self, user: User) -> None:
        self.trie.insert(user.username, user.username)
        for token in user.name.split():
            self.trie.insert(token, user.username)
        for skill in user.skills:
            self.skill_index.setdefault(skill.lower(), set()).add(user.username)

    # ---------------- PART 1: ACCOUNTS & PROFILE ----------------
    def sign_up(self, username: str, password: str, name: str,
                programme: str, year: int, bio: str, skills: list[str],
                avatar_path: str = "") -> tuple[bool, str]:
        username = username.strip().lower()
        if not username or " " in username:
            return False, "Username must be non-empty without spaces."
        if username in self.users:
            return False, "Username is already taken."
        if len(password) < 4:
            return False, "Password must be at least 4 characters."
        if not name.strip():
            return False, "Full name is required."

        salt = os.urandom(16).hex()
        pwd_hash = self._hash_password(password, salt)
        user = User(username, pwd_hash, salt, name.strip(), programme, year, bio.strip(), skills, avatar_path)

        self.users[username] = user
        self.adj_list[username] = set()
        self.pending_requests[username] = deque()
        self.undo_stack[username] = []
        self.index_user(user)
        return True, "Account created successfully."

    def log_in(self, username: str, password: str) -> bool:
        user = self.users.get(username.strip().lower())
        if not user:
            return False
        return self._hash_password(password, user.salt) == user.password_hash

    def update_profile_pic(self, username: str, avatar_path: str) -> None:
        if username in self.users:
            self.users[username].avatar_path = avatar_path

    def record_profile_view(self, viewer: str, target: str) -> None:
        if viewer != target and target in self.users:
            viewers = self.users[target].recent_viewers
            if not viewers or viewers[0] != viewer:
                viewers.appendleft(viewer)

    def toggle_endorse_skill(self, endorser: str, target: str, skill: str) -> tuple[bool, str]:
        if endorser == target:
            return False, "You cannot endorse your own skills."
        if target not in self.adj_list.get(endorser, set()):
            return False, "Connect with this student first to endorse their skills."
        target_user = self.users[target]
        if skill in target_user.endorsements:
            if endorser in target_user.endorsements[skill]:
                target_user.endorsements[skill].remove(endorser)
                return True, f"Removed endorsement for {skill}."
            target_user.endorsements[skill].add(endorser)
            self._notify(target, f"@{endorser} endorsed you for {skill}!")
            return True, f"Endorsed @{target} for {skill}!"
        return False, "Skill not found."

    # ---------------- PART 2: CONNECTIONS & GRAPH ALGORITHMS ----------------
    def send_request(self, sender: str, receiver: str) -> tuple[bool, str]:
        if sender == receiver:
            return False, "Self-loops are not allowed in G(V, E)."
        if receiver not in self.users:
            return False, "User does not exist."
        if receiver in self.adj_list[sender]:
            return False, "Already connected."
        if sender in self.pending_requests[receiver]:
            return False, "Connection request already pending."
        if receiver in self.pending_requests[sender]:
            return self.accept_request(sender, receiver)

        self.pending_requests[receiver].append(sender)
        self._notify(receiver, f"@{sender} sent you a connection request.")
        return True, f"Connection request sent to @{receiver}."

    def accept_request(self, receiver: str, sender: str) -> tuple[bool, str]:
        if sender not in self.pending_requests[receiver]:
            return False, "No pending request from this user."
        self.pending_requests[receiver].remove(sender)
        self.adj_list[receiver].add(sender)
        self.adj_list[sender].add(receiver)
        self._notify(sender, f"@{receiver} accepted your connection request!")
        return True, f"You are now connected with @{sender}."

    def reject_request(self, receiver: str, sender: str) -> tuple[bool, str]:
        if sender in self.pending_requests[receiver]:
            self.pending_requests[receiver].remove(sender)
            return True, f"Rejected request from @{sender}."
        return False, "Request not found."

    def cancel_request(self, sender: str, receiver: str) -> tuple[bool, str]:
        if receiver in self.pending_requests and sender in self.pending_requests[receiver]:
            self.pending_requests[receiver].remove(sender)
            return True, f"Cancelled request to @{receiver}."
        return False, "No outgoing request found."

    def remove_connection(self, user_a: str, user_b: str, record_undo: bool = True) -> tuple[bool, str]:
        if user_b in self.adj_list.get(user_a, set()):
            self.adj_list[user_a].remove(user_b)
            self.adj_list[user_b].remove(user_a)
            if record_undo:
                self.undo_stack[user_a].append(("REMOVE_CONN", user_b))
            return True, f"Removed @{user_b} from connections."
        return False, "Not connected."

    def undo_last_action(self, username: str) -> tuple[bool, str]:
        stack = self.undo_stack.get(username, [])
        if not stack:
            return False, "Nothing to undo."
        action_type, payload = stack.pop()
        if action_type == "REMOVE_CONN" and payload in self.users:
            self.adj_list[username].add(payload)
            self.adj_list[payload].add(username)
            return True, f"Restored connection with @{payload}."
        if action_type == "DELETE_POST":
            self.users[username].posts.append(payload)
            self.users[username].posts.sort(key=lambda p: p.timestamp)
            return True, "Restored deleted post."
        return False, "Could not undo action."

    def get_outgoing_requests(self, sender: str) -> list[str]:
        return [recv for recv, q in self.pending_requests.items() if sender in q]

    def get_mutual_connections(self, user_a: str, user_b: str) -> list[str]:
        if user_a not in self.adj_list or user_b not in self.adj_list:
            return []
        return sorted(list(self.adj_list[user_a] & self.adj_list[user_b]))

    def get_bidirectional_shortest_chain(self, start: str, target: str) -> tuple[int, list[str]]:
        """
        Bidirectional BFS: Expands simultaneously from 'start' and 'target'
        until their frontiers intersect, reducing search complexity from O(b^d) to O(b^(d/2)).
        """
        t0 = time.perf_counter()
        if start == target:
            return 0, [start]
        if start not in self.adj_list or target not in self.adj_list:
            return -1, []

        front_visited = {start: [start]}
        back_visited = {target: [target]}
        front_q = deque([start])
        back_q = deque([target])
        nodes_explored = 2

        while front_q and back_q:
            if len(front_q) <= len(back_q):
                curr = front_q.popleft()
                curr_path = front_visited[curr]
                for nbr in self.adj_list[curr]:
                    nodes_explored += 1
                    if nbr in back_visited:
                        full_path = curr_path + list(reversed(back_visited[nbr]))
                        self.telemetry["bfs"] = {
                            "algorithm": "Bidirectional BFS",
                            "nodes_explored": nodes_explored,
                            "meeting_node": nbr,
                            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
                        }
                        return len(full_path) - 1, full_path
                    if nbr not in front_visited:
                        front_visited[nbr] = curr_path + [nbr]
                        front_q.append(nbr)
            else:
                curr = back_q.popleft()
                curr_path = back_visited[curr]
                for nbr in self.adj_list[curr]:
                    nodes_explored += 1
                    if nbr in front_visited:
                        full_path = front_visited[nbr] + list(reversed(curr_path))
                        self.telemetry["bfs"] = {
                            "algorithm": "Bidirectional BFS",
                            "nodes_explored": nodes_explored,
                            "meeting_node": nbr,
                            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
                        }
                        return len(full_path) - 1, full_path
                    if nbr not in back_visited:
                        back_visited[nbr] = curr_path + [nbr]
                        back_q.append(nbr)

        self.telemetry["bfs"] = {
            "algorithm": "Bidirectional BFS",
            "nodes_explored": nodes_explored,
            "meeting_node": "None (Disconnected)",
            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
        }
        return -1, []

    def get_people_you_may_know(self, username: str, metric: str = "Katz Centrality",
                                beta: float = 0.25, top_k: int = 5) -> list[dict]:
        """
        Ranks unconnected candidates via a Max-Heap using either:
        - Katz Centrality (paths of length 2 & 3 weighted by beta^l + cross-branch bridge bonus)
        - Jaccard Similarity Coefficient |N(u) ∩ N(v)| / |N(u) ∪ N(v)|
        """
        t0 = time.perf_counter()
        my_friends = self.adj_list[username]
        my_prog = self.users[username].programme
        excluded = my_friends | {username} | set(self.pending_requests[username])

        paths_l2: dict[str, int] = {}
        paths_l3: dict[str, int] = {}
        for n1 in my_friends:
            for n2 in self.adj_list[n1]:
                if n2 == username:
                    continue
                if n2 not in my_friends:
                    paths_l2[n2] = paths_l2.get(n2, 0) + 1
                for n3 in self.adj_list[n2]:
                    if n3 != username and n3 != n1 and n3 not in my_friends:
                        paths_l3[n3] = paths_l3.get(n3, 0) + 1

        max_heap = []
        for cand in self.users:
            if cand in excluded or username in self.pending_requests[cand]:
                continue

            cand_friends = self.adj_list[cand]
            mutual_cnt = len(my_friends & cand_friends)
            union_cnt = len(my_friends | cand_friends)
            jaccard = (mutual_cnt / union_cnt) if union_cnt > 0 else 0.0

            l2_c = paths_l2.get(cand, 0)
            l3_c = paths_l3.get(cand, 0)
            is_bridge = self.users[cand].programme != my_prog
            katz = (beta ** 2) * l2_c + (beta ** 3) * l3_c + (0.05 if is_bridge else 0.0)

            score = round(katz if metric == "Katz Centrality" else jaccard, 4)
            heapq.heappush(max_heap, (-score, cand, mutual_cnt, l2_c, l3_c, is_bridge))

        results = []
        while max_heap and len(results) < top_k:
            neg_sc, cand, mut, l2_c, l3_c, bridge = heapq.heappop(max_heap)
            results.append({
                "username": cand,
                "score": -neg_sc,
                "mutual_count": mut,
                "paths_len_2": l2_c,
                "paths_len_3": l3_c,
                "cross_branch": bridge
            })

        self.telemetry["recommendations"] = {
            "metric": metric,
            "candidates_ranked": len(self.users) - len(excluded),
            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
        }
        return results

    def get_campus_communities(self) -> list[list[str]]:
        """Finds Connected Components in G(V, E) via BFS."""
        visited = set()
        communities = []
        for user in self.users:
            if user not in visited:
                comp = []
                q = deque([user])
                visited.add(user)
                while q:
                    curr = q.popleft()
                    comp.append(curr)
                    for nbr in self.adj_list[curr]:
                        if nbr not in visited:
                            visited.add(nbr)
                            q.append(nbr)
                communities.append(sorted(comp))
        return sorted(communities, key=len, reverse=True)

    # ---------------- DIRECT MESSAGING (FIFO DEQUE) ----------------
    def send_direct_message(self, sender: str, receiver: str, text: str) -> tuple[bool, str]:
        if receiver not in self.adj_list.get(sender, set()):
            return False, "You can only message accepted connections."
        if not text.strip():
            return False, "Message cannot be empty."
        key = tuple(sorted((sender, receiver)))
        self.conversations.setdefault(key, deque(maxlen=100)).append(DirectMessage(sender, receiver, text.strip()))
        self._notify(receiver, f"New message from @{sender}.")
        return True, "Sent"

    def get_conversation(self, user_a: str, user_b: str) -> list[DirectMessage]:
        key = tuple(sorted((user_a, user_b)))
        return list(self.conversations.get(key, []))

    # ---------------- PART 3: POSTS & K-WAY HEAP MERGE FEED ----------------
    def create_post(self, username: str, content: str, image_path: str = "") -> tuple[bool, str]:
        if not content.strip():
            return False, "Post content cannot be empty."
        pid = f"{username}_{int(time.time() * 1000)}"
        self.users[username].posts.append(Post(pid, username, content.strip(), image_path))
        return True, "Post published."

    def delete_post(self, username: str, post_id: str) -> bool:
        posts = self.users[username].posts
        for idx, p in enumerate(posts):
            if p.post_id == post_id:
                removed = posts.pop(idx)
                self.undo_stack[username].append(("DELETE_POST", removed))
                return True
        return False

    def toggle_like(self, username: str, author: str, post_id: str) -> None:
        for p in self.users[author].posts:
            if p.post_id == post_id:
                if username in p.likes:
                    p.likes.remove(username)
                else:
                    p.likes.add(username)
                    if username != author:
                        self._notify(author, f"@{username} liked your post.")
                break

    def add_comment(self, commenter: str, author: str, post_id: str,
                    text: str, parent_comment_id: str = None) -> None:
        for p in self.users[author].posts:
            if p.post_id == post_id:
                cid = f"c_{int(time.time() * 1000)}"
                new_c = Comment(cid, commenter, text.strip())
                if parent_comment_id:
                    for c in p.comments:
                        if c.comment_id == parent_comment_id:
                            c.replies.append(new_c)
                            break
                else:
                    p.comments.append(new_c)
                if commenter != author:
                    self._notify(author, f"@{commenter} commented on your post.")
                break

    def get_home_feed(self, username: str, limit: int = 30) -> list[Post]:
        """K-Way Merge of K sorted post lists using a Max-Heap in O(M log K) time."""
        t0 = time.perf_counter()
        sources = list(self.adj_list[username]) + [username]
        heap = []
        heap_ops = 0

        for src in sources:
            u_posts = self.users[src].posts
            if u_posts:
                last_idx = len(u_posts) - 1
                newest = u_posts[last_idx]
                heapq.heappush(heap, (-newest.timestamp, src, last_idx, newest))
                heap_ops += 1

        feed = []
        while heap and len(feed) < limit:
            _, src, idx, post = heapq.heappop(heap)
            heap_ops += 1
            feed.append(post)
            if idx - 1 >= 0:
                prev_post = self.users[src].posts[idx - 1]
                heapq.heappush(heap, (-prev_post.timestamp, src, idx - 1, prev_post))
                heap_ops += 1

        self.telemetry["feed"] = {
            "algorithm": "K-Way Max-Heap Merge O(M log K)",
            "k_streams": len(sources),
            "heap_operations": heap_ops,
            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
        }
        return feed

    def get_trending_posts(self, username: str, top_k: int = 3) -> list[Post]:
        sources = list(self.adj_list[username]) + [username]
        heap = []
        for src in sources:
            for p in self.users[src].posts:
                engagement = len(p.likes) * 2 + len(p.comments) * 3
                if engagement > 0:
                    heapq.heappush(heap, (-engagement, -p.timestamp, p))
        trending = []
        while heap and len(trending) < top_k:
            _, _, post = heapq.heappop(heap)
            trending.append(post)
        return trending

    # ---------------- PART 4: SEARCH (TRIE & INVERTED INDEX) ----------------
    def search_users(self, query: str) -> tuple[list[User], str]:
        t0 = time.perf_counter()
        matched_usernames, mode = self.trie.search_prefix(query)
        self.telemetry["search"] = {
            "algorithm": mode,
            "matches": len(matched_usernames),
            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
        }
        return [self.users[u] for u in matched_usernames], mode

    def search_by_skill(self, skill: str) -> list[User]:
        t0 = time.perf_counter()
        matched = self.skill_index.get(skill.strip().lower(), set())
        self.telemetry["search"] = {
            "algorithm": "Inverted Hash Index Lookup O(1)",
            "matches": len(matched),
            "time_us": round((time.perf_counter() - t0) * 1_000_000, 2)
        }
        return [self.users[u] for u in sorted(matched)]