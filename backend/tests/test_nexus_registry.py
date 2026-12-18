import unittest
from nexus_core.mcp_registry import RegistrationError, validate_remote_endpoint, validate_tool_allowlist

class RegistryTests(unittest.TestCase):
    def test_https_endpoint_allowed(self):
        self.assertEqual(validate_remote_endpoint("https://mcp.customer.example/sse"), "https://mcp.customer.example/sse")
    def test_http_endpoint_rejected(self):
        with self.assertRaises(RegistrationError):
            validate_remote_endpoint("http://mcp.customer.example/sse")
    def test_private_ip_rejected(self):
        with self.assertRaises(RegistrationError):
            validate_remote_endpoint("https://127.0.0.1/mcp")
    def test_host_allowlist_enforced(self):
        with self.assertRaises(RegistrationError):
            validate_remote_endpoint("https://evil.example/mcp", {"trusted.example"})
    def test_allowlist_must_be_discovered(self):
        with self.assertRaises(RegistrationError):
            validate_tool_allowlist(["list_pods"], ["delete_namespace"])

if __name__ == "__main__":
    unittest.main()
