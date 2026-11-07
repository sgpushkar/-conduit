import httpx

API = "https://api.github.com"


class GitHubError(Exception):
    def __init__(self, status: int, msg: str):
        self.status, self.msg = status, msg


class GitHub:
    def __init__(self, token: str = ""):
        self.h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "CONDUIT-Engine"}
        if token:
            self.h["Authorization"] = f"Bearer {token}"

