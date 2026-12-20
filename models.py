import time
from collections import deque


class Comment:
    def __init__(self, comment_id: str, author: str, text: str,
                 timestamp: float = None, replies: list = None):
        self.comment_id = comment_id
        self.author = author
        self.text = text
        self.timestamp = timestamp if timestamp is not None else time.time()
        self.replies = replies if replies is not None else []


class Post:
    def __init__(self, post_id: str, author: str, content: str, image_path: str = "",
                 timestamp: float = None, likes: set = None, comments: list = None):
        self.post_id = post_id
        self.author = author
        self.content = content
        self.image_path = image_path
        self.timestamp = timestamp if timestamp is not None else time.time()
        self.likes = likes if likes is not None else set()
        self.comments = comments if comments is not None else []


class Notification:
    def __init__(self, message: str, timestamp: float = None):
        self.message = message
        self.timestamp = timestamp if timestamp is not None else time.time()


class DirectMessage:
    def __init__(self, sender: str, receiver: str, text: str, timestamp: float = None):
        self.sender = sender
        self.receiver = receiver
        self.text = text
        self.timestamp = timestamp if timestamp is not None else time.time()


class User:
    def __init__(self, username: str, password_hash: str, salt: str,
                 name: str, programme: str, year: int, bio: str, skills: list[str],
                 avatar_path: str = "", endorsements: dict = None):
        self.username = username
        self.password_hash = password_hash
        self.salt = salt
        self.name = name
        self.programme = programme
        self.year = year
        self.bio = bio
        self.skills = skills
        self.avatar_path = avatar_path
        # Hash Map of Hash Sets: skill -> set of endorsers (O(1) lookup)
        self.endorsements = endorsements if endorsements is not None else {s: set() for s in skills}
        for s in skills:
            self.endorsements.setdefault(s, set())
        # Chronological list of user's own posts (oldest -> newest)
        self.posts: list[Post] = []
        # Bounded FIFO queues for notifications and recent profile viewers
        self.notifications: deque[Notification] = deque(maxlen=30)
        self.recent_viewers: deque[str] = deque(maxlen=10)