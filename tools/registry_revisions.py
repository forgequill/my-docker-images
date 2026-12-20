"""Read-only revision inventory for the ForgeQuill registry cutover.

Only public image repositories are supported. An inaccessible inventory is
never treated as an empty one. New GHCR package names require separate
onboarding (existing packages and new upstream versions work normally).
"""
import argparse
import json
import os
import re
import sys
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

HUB = "https://hub.docker.com"
GHCR = "https://ghcr.io"
LEGACY = "rcamarda390"
TARGET = "forgequill"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get_json(url, headers=None, body=None):
    # No redirects: never forward a registry bearer token to another origin.
    req = Request(url, data=body, headers={"Accept": "application/json", **(headers or {})})
    with build_opener(NoRedirect()).open(req, timeout=30) as response:
        if response.status != 200:
            raise ValueError(f"Unexpected HTTP status {response.status}")
        return json.load(response), response.headers


def safe_next(origin, path, current, link, seen):
    nxt = urljoin(current, link)
    expected, parsed = urlsplit(origin), urlsplit(nxt)
    if (parsed.scheme, parsed.netloc, parsed.path) != (
        expected.scheme, expected.netloc, path
    ) or parsed.fragment or nxt in seen:
        raise ValueError("Invalid or repeated registry pagination URL")
    return nxt


def hub_pages(path, headers=None):
    url = HUB + path + "?page_size=100"
    seen, items, count = set(), [], None
    while url:
        seen.add(url)
        data, _ = get_json(url, headers)
        results = data["results"]
        if not isinstance(results, list) or type(data["count"]) is not int:
            raise ValueError("Invalid Docker Hub list response")
        if count is None:
            count = data["count"]
        if count != data["count"]:
            raise ValueError("Docker Hub list changed during pagination")
        items.extend(results)
        link = data["next"]
        if link is not None and not isinstance(link, str):
            raise ValueError("Invalid Docker Hub next link")
        url = safe_next(HUB, path, url, link, seen) if link else None
    names = [item["name"] for item in items]
    if len(items) != count or len(set(names)) != count:
        raise ValueError("Incomplete Docker Hub inventory")
    return items


def hub_tags(namespace, image, headers=None):
    # Successful full namespace inventory establishes absence for public repos.
    # A tag endpoint 404 for a listed repository is a failure, not empty history.
    repos = hub_pages(f"/v2/namespaces/{namespace}/repositories", headers)
    matching = [repo for repo in repos if repo["name"] == image]
    if not matching:
        return set()
    if matching[0].get("is_private") is not False:
        raise ValueError("Non-public Docker Hub repository; manual review required")
    return {tag["name"] for tag in hub_pages(
        f"/v2/namespaces/{namespace}/repositories/{image}/tags", headers
    )}


def ghcr_tags(image):
    name = f"{TARGET}/{image}"
    token_url = GHCR + "/token?" + urlencode({
        "service": "ghcr.io", "scope": f"repository:{name}:pull"
    })
    token_data, _ = get_json(token_url)
    token = token_data.get("token") or token_data.get("access_token")
    if not isinstance(token, str) or not token:
        raise ValueError("GHCR did not supply a read token")
    path = f"/v2/{name}/tags/list"
    url, seen, tags = GHCR + path + "?n=100", set(), set()
    while url:
        seen.add(url)
        data, headers = get_json(url, {"Authorization": f"Bearer {token}"})
        values = data["tags"]
        if data["name"] != name or not isinstance(values, list) or not all(
            isinstance(tag, str) for tag in values
        ):
            raise ValueError("Invalid GHCR tag inventory")
        if len(set(values)) != len(values) or tags.intersection(values):
            raise ValueError("Overlapping GHCR tag pages")
        tags.update(values)
        links = headers.get_all("Link", [])
        if not links:
            url = None
        else:
            # OCI distribution pagination uses one next link.
            match = re.fullmatch(r'\s*<([^>]+)>\s*;\s*rel="?next"?\s*', ", ".join(links))
            if not match:
                raise ValueError("Unexpected GHCR pagination link")
            url = safe_next(GHCR, path, url, match.group(1), seen)
    return tags


def target_headers():
    pat = os.environ.get("FORGEQUILL_HUB_PAT")
    if not pat:
        raise ValueError("FORGEQUILL_HUB_PAT is missing")
    data, _ = get_json(HUB + "/v2/auth/token",
                       {"Content-Type": "application/json"},
                       json.dumps({"identifier": TARGET, "secret": pat}).encode())
    token = data.get("access_token")
    if not isinstance(token, str) or not token:
        raise ValueError("Docker Hub did not supply an access token")
    return {"Authorization": f"Bearer {token}"}


def inventory(image, authenticate_target=False):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", image):
        raise ValueError("Invalid image name")
    return {
        "legacy-hub": hub_tags(LEGACY, image),
        "target-hub": hub_tags(TARGET, image, target_headers() if authenticate_target else None),
        "ghcr": ghcr_tags(image),
    }


def highest_revision(tags, version, suffix):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", version):
        raise ValueError("Invalid upstream version")
    if not re.fullmatch(r"[a-z0-9]*", suffix):
        raise ValueError("Invalid suffix")
    prefix = version + ("-" + suffix if suffix else "") + "-v"
    pattern = re.compile(re.escape(prefix) + r"([0-9]+)")
    revisions = [int(m[1]) for tag in tags if (m := pattern.fullmatch(tag))]
    return max(revisions, default=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("version")
    parser.add_argument("suffix")
    parser.add_argument("--candidate", type=int)
    parser.add_argument("--require-existing", action="store_true")
    parser.add_argument("--authenticate-target", action="store_true")
    args = parser.parse_args()
    try:
        histories = inventory(args.image, args.authenticate_target)
        maxima = {name: highest_revision(tags, args.version, args.suffix)
                  for name, tags in histories.items()}
        print(f"Registry revision maxima: {maxima}", file=sys.stderr)
        maximum = max(maxima.values())
        if args.require_existing and not maxima["ghcr"]:
            raise ValueError("Expected known published revision is absent")
        if args.candidate is not None and args.candidate <= maximum:
            raise ValueError(f"Candidate v{args.candidate} is not newer than v{maximum}")
        print(maximum + 1)
    except Exception as exc:
        # Exceptions never contain secret headers or response bodies.
        sys.exit(f"Registry revision check failed: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
