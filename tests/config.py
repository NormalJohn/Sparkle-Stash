"""Check generated Stash data, upstream coverage and native rewrite fixtures."""
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build import CORE, REQUIRED_MODULES, merge, read_module
from validate import validate

upstream, stage = map(Path, sys.argv[1:])
source = upstream / "release/surge/module"
version = (stage / "version").read_text().strip()
assert re.fullmatch("[0-9a-f]{64}", version)
configs = {p.stem: yaml.safe_load(p.read_text()) for p in stage.glob("*.stoverride")}
provenance = json.loads((stage / "upstream.json").read_text())
fallbacks = provenance.get("fallbacks", {})
expected = REQUIRED_MODULES | ({p.stem for p in source.glob("*.sgmodule")} - {"extra"})
assert set(configs) == expected | {"Sparkle-Stash"}
assert configs["Sparkle-Stash"] == merge([configs[name] for name in CORE])
assert set(fallbacks) <= expected
for module, config in configs.items():
    validate(module, config)
    assert "@LOCAL@" not in json.dumps(config)
    http = config.get("http", {})
    providers = config.get("script-providers", {})
    if module in fallbacks:
        assert re.fullmatch("[0-9a-f]{40}", fallbacks[module])
    elif module != "Sparkle-Stash":
        metadata, original = read_module(source / f"{module}.sgmodule")
        if module == "bilibili":
            defaults = dict(item.split(":", 1) for item in metadata["arguments"].split(","))
            specs = config["arguments"]
            assert specs["optimize_cdn"]["default"] is (defaults["优化CDN"] not in {"0", "false", "#"})
            assert specs["cdn_host"]["default"] == defaults["自定义CDN"]
            if "空降助手域名" in defaults:
                assert specs["sponsor_host"]["default"] == defaults["空降助手域名"]
        for section, key in (("Map Local", "mock"), ("Body Rewrite", "body-rewrite"), ("URL Rewrite", "url-rewrite")):
            assert len(original.get(section, [])) == len(http.get(key, [])), (module, section)
        assert len(original.get("Script", [])) == len(http.get("script", [])) + len(config.get("cron", {}).get("script", []))
        assert len(original.get("Rule", [])) == len(config.get("rules", []))
    for provider in providers.values():
        url = provider["url"]
        assert re.fullmatch(r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/(?:[a-f0-9]{40}/.+|published/versions/" + version + r"/scripts/[^/]+)", url)
        if f"/versions/{version}/scripts/" in url:
            assert (stage / "scripts" / url.rsplit("/", 1)[1]).is_file()

assert yaml.safe_load((stage / "rules/Twitter.yaml").read_text())["payload"] == (
    upstream / "release/surge/rule/Twitter.list").read_text().splitlines()
print(f"Validated {len(configs)} overrides, native mocks, rewrite expressions and immutable provider URLs.")
