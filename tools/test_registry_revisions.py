import unittest
from email.message import Message
from unittest.mock import patch
import registry_revisions as r


class RevisionTests(unittest.TestCase):
    def test_exact_suffix_and_version(self):
        tags = {"2.9.2-wolfi-v3", "2.9.2-wolfi-v11", "2.9.2-v99",
                "2.9.20-wolfi-v99", "2.9.2-wolfi-v100-sbom", "latest"}
        self.assertEqual(r.highest_revision(tags, "2.9.2", "wolfi"), 11)
        self.assertEqual(r.highest_revision(tags, "2.9.2", ""), 99)
        self.assertEqual(r.highest_revision(tags, "2.9.3", "wolfi"), 0)

    def test_empty_target_does_not_reset(self):
        with patch.object(r, "hub_tags", side_effect=[{"2.9.2-wolfi-v3"}, set()]), \
             patch.object(r, "ghcr_tags", return_value={"2.9.2-wolfi-v5"}):
            data = r.inventory("bifrost-mcp")
        self.assertEqual(max(r.highest_revision(tags, "2.9.2", "wolfi")
                             for tags in data.values()) + 1, 6)

    def test_hub_pagination(self):
        path = "/v2/namespaces/forgequill/repositories"
        with patch.object(r, "get_json", side_effect=[
            ({"count": 2, "results": [{"name": "one"}], "next": path + "?page=2"}, {}),
            ({"count": 2, "results": [{"name": "two"}], "next": None}, {})
        ]):
            self.assertEqual(len(r.hub_pages(path)), 2)

    def test_incomplete_hub_inventory_rejected(self):
        with patch.object(r, "get_json", return_value=(
            {"count": 2, "results": [{"name": "one"}], "next": None}, {}
        )):
            with self.assertRaises(ValueError):
                r.hub_pages("/v2/namespaces/forgequill/repositories")

    def test_absent_hub_target(self):
        with patch.object(r, "hub_pages", return_value=[]):
            self.assertEqual(r.hub_tags("forgequill", "bifrost-mcp"), set())

    def test_listed_repo_failure_not_empty(self):
        with patch.object(r, "hub_pages", side_effect=[
            [{"name": "bifrost-mcp", "is_private": False}], OSError("lookup failed")
        ]):
            with self.assertRaises(OSError):
                r.hub_tags("forgequill", "bifrost-mcp")

    def test_private_repo_not_accepted(self):
        with patch.object(r, "hub_pages", return_value=[
            {"name": "bifrost-mcp", "is_private": True}
        ]):
            with self.assertRaises(ValueError):
                r.hub_tags("forgequill", "bifrost-mcp")

    def test_external_pagination_rejected(self):
        with self.assertRaises(ValueError):
            r.safe_next(r.GHCR, "/v2/a/tags/list", r.GHCR + "/v2/a/tags/list",
                        "https://example.org/v2/a/tags/list", set())

    def test_ghcr_pagination(self):
        headers = Message()
        headers["Link"] = '</v2/forgequill/bifrost-mcp/tags/list?n=100&last=a>; rel="next"'
        with patch.object(r, "get_json", side_effect=[
            ({"token": "mock"}, Message()),
            ({"name": "forgequill/bifrost-mcp", "tags": ["a"]}, headers),
            ({"name": "forgequill/bifrost-mcp", "tags": ["b"]}, Message())
        ]):
            self.assertEqual(r.ghcr_tags("bifrost-mcp"), {"a", "b"})

    def test_auth_error_propagates(self):
        with patch.object(r, "hub_tags", side_effect=OSError("HTTP 429")):
            with self.assertRaises(OSError):
                r.inventory("bifrost-mcp")

    def test_ghcr_failure_propagates(self):
        with patch.object(r, "hub_tags", return_value=set()), \
             patch.object(r, "ghcr_tags", side_effect=OSError("HTTP 403")):
            with self.assertRaises(OSError):
                r.inventory("bifrost-mcp")

    def test_missing_pat_fails(self):
        with patch.dict("os.environ", {"FORGEQUILL_HUB_PAT": ""}):
            with self.assertRaises(ValueError):
                r.target_headers()

    def test_candidate_collision_fails(self):
        with patch.object(r, "inventory", return_value={
            "legacy-hub": {"2.9.2-wolfi-v4"}, "target-hub": set(), "ghcr": set()
        }), patch("sys.argv", ["registry_revisions.py", "bifrost-mcp",
                               "2.9.2", "wolfi", "--candidate", "3"]):
            with self.assertRaises(SystemExit):
                r.main()


if __name__ == "__main__":
    unittest.main()
