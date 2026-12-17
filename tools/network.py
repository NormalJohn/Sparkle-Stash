"""Bounded retries for read-only upstream requests."""
import subprocess
import time
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def retry(operation):
    for attempt in range(3):
        try:
            return operation()
        except HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504}:
                raise
            if attempt == 2:
                raise
        except (URLError, ConnectionError, TimeoutError, IncompleteRead,
                subprocess.TimeoutExpired, subprocess.CalledProcessError):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def download(url):
    def read():
        with urlopen(url, timeout=30) as response:
            data = response.read()
        if not data:
            raise ConnectionError(f"Empty response from {url}")
        return data
    return retry(read)


def resolve(repo, ref):
    command = ["git", "ls-remote", "--exit-code", f"https://github.com/{repo}.git", f"refs/heads/{ref}"]
    result = retry(lambda: subprocess.check_output(command, text=True, timeout=30))
    return result.split()[0]
