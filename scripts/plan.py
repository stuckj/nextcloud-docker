"""Decide which fpm images need rebuilding.

Mirrors the fpm tags the official image publishes (from a nextcloud/docker checkout) and
compares each one's inputs with the `nextcloud-docker.inputs` label on the image we last
pushed. Inputs are: the upstream directory's git tree, the PHP base image's amd64 digest,
this repo's Dockerfile and build.sh, and the tag list.

Usage: plan.py <upstream-checkout> <image-repo> <force: true|false>
Writes `matrix` and `count` to $GITHUB_OUTPUT when set, else prints them.
"""
import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

VARIANT = "fpm"
INDEX = "application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json"


def git(cwd, *args):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


class Registry:
    def __init__(self, api, token_url, basic_auth=None):
        self.api, self.token_url, self.basic_auth = api, token_url, basic_auth

    def _token(self, repo):
        headers = {}
        if self.basic_auth:
            headers["Authorization"] = "Basic " + base64.b64encode(self.basic_auth.encode()).decode()
        return fetch_json(f"{self.token_url}&scope=repository:{repo}:pull", headers)["token"]

    def get(self, repo, path, accept):
        """Returns the parsed JSON, or None if the repo or reference does not exist."""
        try:
            token = self._token(repo)
            return fetch_json(f"{self.api}/v2/{repo}/{path}", {"Authorization": f"Bearer {token}", "Accept": accept})
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                return None
            raise


def amd64_digest(registry, repo, ref):
    index = registry.get(repo, f"manifests/{ref}", INDEX)
    if index is None:
        raise SystemExit(f"base image {repo}:{ref} not found")
    return next(m["digest"] for m in index["manifests"]
                if m.get("platform", {}).get("architecture") == "amd64"
                and m.get("platform", {}).get("os") == "linux")


def published_inputs(registry, repo, tag):
    manifest = registry.get(repo, f"manifests/{tag}", MANIFEST)
    if manifest is None or "config" not in manifest:
        return None
    config = registry.get(repo, f"blobs/{manifest['config']['digest']}", "*/*")
    return ((config or {}).get("config") or {}).get("Labels", {}).get("nextcloud-docker.inputs")


def upstream_tags(full_ext, latest, stable):
    """The fpm tags generate-stackbrew-library.sh assigns to one version."""
    full = re.search(r"\d+(\.\d+){2}", full_ext).group(0)
    aliases, postfix = [], ""
    if full_ext != full:
        aliases.append(full_ext)
        postfix = "-" + re.search(r"(beta|rc|alpha)", full_ext.lower()).group(1)
    major_minor = full.rsplit(".", 1)[0]
    aliases += [full + postfix, major_minor + postfix, full.split(".")[0] + postfix]
    if full_ext == latest:
        aliases.append("latest")
    if full_ext == stable:
        aliases += ["stable", "production"]
    return [f"{a}-{VARIANT}".replace("latest-", "") for a in aliases]


def main():
    upstream, image_repo, force = sys.argv[1], sys.argv[2], sys.argv[3] == "true"
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    latest = open(os.path.join(upstream, "latest.txt")).read().strip()
    stackbrew = open(os.path.join(upstream, "generate-stackbrew-library.sh")).read()
    stable = re.search(r"^stable_channel='([^']+)'", stackbrew, re.M).group(1)
    ours = dict(zip(["Dockerfile", "build.sh"],
                    git(here, "rev-parse", "HEAD:Dockerfile", "HEAD:build.sh").split()))

    hub = Registry("https://registry-1.docker.io", "https://auth.docker.io/token?service=registry.docker.io")
    ghcr_host, ghcr_repo = image_repo.split("/", 1)
    token = os.environ.get("GITHUB_TOKEN")
    ghcr = Registry(f"https://{ghcr_host}", f"https://{ghcr_host}/token?service={ghcr_host}",
                    f"token:{token}" if token else None)

    majors = sorted((d for d in os.listdir(upstream)
                     if d.isdigit() and os.path.isfile(os.path.join(upstream, d, VARIANT, "Dockerfile"))),
                    key=int)
    include = []
    for major in majors:
        rel = f"{major}/{VARIANT}"
        dockerfile = open(os.path.join(upstream, rel, "Dockerfile")).read()
        full_ext = re.search(r"^ENV NEXTCLOUD_VERSION (\S+)", dockerfile, re.M).group(1)
        base = re.search(r"^FROM (\S+)", dockerfile, re.M).group(1)
        base_repo, base_ref = base.split(":", 1)
        tags = upstream_tags(full_ext, latest, stable)

        inputs = json.dumps({
            "upstream": git(upstream, "rev-parse", f"HEAD:{rel}"),
            "base": f"{base}@{amd64_digest(hub, 'library/' + base_repo, base_ref)}",
            "ours": ours,
            "tags": tags,
        }, sort_keys=True, separators=(",", ":"))
        current = published_inputs(ghcr, ghcr_repo, tags[0])
        changed = current != inputs
        print(f"{rel}: {' '.join(tags)} -> {'build' if force or changed else 'up to date'}", file=sys.stderr)
        if force or changed:
            include.append({"dir": rel, "tags": " ".join(tags), "inputs": inputs})

    outputs = {"matrix": json.dumps({"include": include}), "count": str(len(include))}
    out = os.environ.get("GITHUB_OUTPUT")
    with (open(out, "a") if out else sys.stdout) as f:
        for k, v in outputs.items():
            f.write(f"{k}={v}\n")


if __name__ == "__main__":
    main()
