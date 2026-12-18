"""Safe metadata validation for remote MCP registrations; never launches servers here."""
from urllib.parse import urlparse
from ipaddress import ip_address

class RegistrationError(ValueError):
    pass

def validate_remote_endpoint(endpoint: str, allowed_hosts: set[str] | None = None) -> str:
    parsed = urlparse(endpoint.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise RegistrationError("Remote MCP endpoints must use HTTPS")
    if parsed.username or parsed.password or parsed.fragment:
        raise RegistrationError("Credentials and fragments are not permitted in MCP endpoint URLs")
    host = parsed.hostname.lower().rstrip(".")
    try:
        address = ip_address(host)
    except ValueError:
        address = None
    if address and (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved):
        raise RegistrationError("Private, loopback, link-local and reserved IP endpoints are blocked")
    if allowed_hosts is not None and host not in {h.lower().rstrip(".") for h in allowed_hosts}:
        raise RegistrationError("MCP endpoint host is not on the tenant egress allow-list")
    return endpoint.strip()

def validate_tool_allowlist(discovered_names: list[str], approved_names: list[str]) -> list[str]:
    discovered = set(discovered_names)
    if len(approved_names) != len(set(approved_names)):
        raise RegistrationError("Duplicate tool names are not allowed")
    unknown = set(approved_names) - discovered
    if unknown:
        raise RegistrationError("Allow-list contains tools that were not discovered")
    return sorted(approved_names)
