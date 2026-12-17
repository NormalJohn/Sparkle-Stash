"""Validate individual Stash modules before combining them."""
import base64
import json
import re
import subprocess


def validate(module, config):
    http = config.get("http", {})
    providers = config.get("script-providers", {})
    specs = config.get("arguments", {})
    assert all(spec["description"].strip() for spec in specs.values()), module
    text = json.dumps(config, ensure_ascii=False)
    assert "{{{" not in text
    assert set(re.findall(r"\$\{args\.([A-Za-z_0-9]+)(?:\|json)?}", text)) == set(specs)
    for entry in http.get("script", []) + config.get("cron", {}).get("script", []):
        assert entry["name"] in providers
        if "match" in entry:
            re.compile(entry["match"])
            assert entry["type"] in {"request", "response"}
            if "protobuf" in entry["name"] or "youtube" in entry["name"]:
                assert entry["binary-mode"] and entry["require-body"]
        if "argument" in entry:
            def replace(match):
                spec = specs[match[1]]
                return json.dumps(spec["default"], ensure_ascii=False)
            json.loads(re.sub(r"\$\{args\.([A-Za-z_0-9]+)\|json}", replace, entry["argument"]))
    for mock in http.get("mock", []):
        re.compile(mock["match"])
        if "base64" in mock:
            body = base64.b64decode(mock["base64"], validate=True)
            assert body[0] == 0 and int.from_bytes(body[1:5], "big") == len(body) - 5
        else:
            json.loads(mock["text"])
    for rule in http.get("body-rewrite", []):
        pattern, kind, expression = rule.split(" ", 2)
        re.compile(pattern)
        assert kind == "response-jq"
        subprocess.run(["jq", "-n", "if false then (" + expression + ") else null end"], check=True, capture_output=True)

    if module == "block-ad":
        expression = http["body-rewrite"][0].split(" ", 2)[2]
        output = subprocess.check_output(["jq", "-c", expression],
                                         input=b'{"data":{"app6_bootStrapAd":1,"keep":2}}')
        assert json.loads(output) == {"data": {"keep": 2}}

    if module in {"bilibili", "Sparkle-Stash"}:
        validate_bilibili(specs, http)


def validate_bilibili(specs, http):
    sponsor_policy = specs["sponsor_policy"]
    assert sponsor_policy["default"] == "DIRECT"
    assert all(term in sponsor_policy["description"] for term in ("DIRECT", "策略组"))
    assert "sponsor_block" in specs
    airborne, = [entry for entry in http["script"] if "DmSegMobile" in entry["match"]]
    assert '"enabled":${args.sponsor_block|json}' in airborne["argument"]
    if "sponsor_host" in specs:
        assert '"bsbHost":${args.sponsor_host|json}' in airborne["argument"]
        assert '"bsbPolicy":${args.sponsor_policy|json}' in airborne["argument"]
    assert isinstance(specs["optimize_cdn"]["default"], bool)
    assert specs["cdn_host"]["default"]
    cdn_scripts = {entry["name"] for entry in http["script"]
                   if '"optimizeCdn":${args.optimize_cdn|json}' in entry.get("argument", "")
                   and '"cdnHost":${args.cdn_host|json}' in entry["argument"]}
    assert {"sparkle.bilibili.protobuf.request.js", "sparkle.bilibili.json.js",
            "sparkle.bilibili.protobuf.response.js"} <= cdn_scripts
