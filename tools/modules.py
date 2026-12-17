"""Isolate module candidates, including scripts, until validation succeeds."""
import json
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import yaml

from network import download, retry
from validate import validate

PROJECT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def published_snapshot(repository):
    # Pin every read to one published commit, even during concurrent updates.
    command = ["git", "ls-remote", "--exit-code", f"https://github.com/{repository}.git", "refs/heads/published"]
    commit = retry(lambda: subprocess.check_output(command, text=True, timeout=30)).split()[0]
    base = f"https://raw.githubusercontent.com/{repository}/"
    manifest = json.loads(download(f"{base}{commit}/upstream.json"))
    return base, commit, manifest


def previous_module(repository, module, scripts):
    base, commit, manifest = published_snapshot(repository)
    config = yaml.safe_load(download(f"{base}{commit}/{module}.stoverride"))
    external = {item[1]: (url, item) for url, item in manifest["external_scripts"].items()}
    for provider in config.get("script-providers", {}).values():
        url = provider["url"]
        stem = url.rsplit("/", 1)[1]
        if url in external:
            original, item = external[url]
            scripts.external[original] = item
            (scripts.candidates / stem).write_bytes(download(url))
        else:
            relative = url.removeprefix(base + "published/")
            if not re.fullmatch(r"versions/[a-f0-9]{64}/scripts/[\w.-]+\.js", relative):
                raise ValueError(f"Unexpected archived script: {url}")
            scripts.local[stem] = download(f"{base}{commit}/{relative}").decode()
            provider["url"] = f"@LOCAL@/{stem}"
    revision = manifest.get("fallbacks", {}).get(module, manifest["upstream"])
    return config, revision


def check_module(module, config, scripts):
    validate(module, config)
    if module in {"bilibili", "youtube", "12306"} and not config.get("script-providers"):
        raise ValueError(f"Missing script providers for {module}")
    if not scripts.local and not scripts.external:
        return
    stage = scripts.candidates.parent
    directory = stage / "scripts"
    directory.mkdir(exist_ok=True)
    for name, source in scripts.local.items():
        (directory / name).write_text(source)
    (stage / f"{module}.stoverride").write_text(yaml.safe_dump(config))
    subprocess.run(["node", str(PROJECT / "tests/runtime.mjs"), str(stage), str(scripts.candidates), module],
                   check=True, timeout=45)


def build_module(path, repository, aggregate, convert):
    module = path.stem
    revision = None
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)

        def isolated(label):
            directory = root / label / "external"
            directory.mkdir(parents=True)
            scripts = type(aggregate)(aggregate.upstream, directory)
            scripts.refs = aggregate.refs
            return scripts

        scripts = isolated("latest")
        try:
            config = convert(path, scripts)
            check_module(module, config, scripts)
        except (AssertionError, ValueError, KeyError, IndexError, OSError, re.error, subprocess.SubprocessError) as error:
            print(f"::warning::{module} failed ({error!r}). Retesting the last published module.", flush=True)
            scripts = isolated("previous")
            config, revision = previous_module(repository, module, scripts)
            check_module(module, config, scripts)

        for name, source in scripts.local.items():
            if aggregate.local.setdefault(name, source) != source:
                raise ValueError(f"Conflicting local scripts: {name}")
        for url, item in scripts.external.items():
            if tuple(aggregate.external.setdefault(url, item)) != tuple(item):
                raise ValueError(f"Conflicting script versions: {url}")
        for file in scripts.candidates.iterdir():
            destination = aggregate.candidates / file.name
            if destination.exists() and destination.read_bytes() != file.read_bytes():
                raise ValueError(f"Conflicting external scripts: {file.name}")
            shutil.copyfile(file, destination)
    return config, revision
