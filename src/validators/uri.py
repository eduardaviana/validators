"""URI."""

# Read: https://stackoverflow.com/questions/176264
# https://www.rfc-editor.org/rfc/rfc3986#section-3

# standard
import re
from urllib.parse import urlsplit

# local
from .email import email
from .hostname import hostname
from .url import url
from .utils import validator

_URL_SCHEMES = {
    "ftp",
    "ftps",
    "git",
    "http",
    "https",
    "irc",
    "rtmp",
    "rtmps",
    "rtsp",
    "sftp",
    "ssh",
}
_SIMPLE_SCHEMES = ("magnet:?", "tel:", "data:", "urn:", "urc:")


def _file_url(value: str):
    return value.startswith("file:///")


def _ipfs_url(value: str):
    return value.startswith("ipfs://")


def _telnet_url(value: str):
    """Validate a telnet URL per RFC 4248.

    Ref: https://www.rfc-editor.org/rfc/rfc4248

    Examples:
    >>> _telnet_url('telnet://example.com')
    True
    >>> _telnet_url('telnet://example.com:23')
    True
    >>> _telnet_url('telnet://example.com:23/')
    True

    Args:
        value:
            Telnet URL to validate.

    Returns:
        (Literal[True]): If `value` is a Telnet URI.
        (ValidationError): If `value` is an invalid URI.
    """
    if any(char.isspace() or not char.isprintable() for char in value):
        return False

    try:
        scheme, netloc, path, query, fragment = urlsplit(value)
    except ValueError:
        return False

    if scheme != "telnet" or not netloc or query or fragment or path not in ("", "/"):
        return False

    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[1]
    return hostname(netloc, may_have_port=True)


def _has_invalid_chars(value: str):
    return not value or bool(re.search(r"[\x00-\x20\x7f]", value))


def _check_scheme_uri(value: str):
    result = False
    if any(value.startswith(scheme) for scheme in _URL_SCHEMES):
        result = url(value)
    elif value.startswith("mailto:"):
        result = email(value[len("mailto:") :])
    elif value.startswith("file:"):
        result = _file_url(value)
    elif value.startswith("ipfs:"):
        result = _ipfs_url(value)
    elif any(value.startswith(prefix) for prefix in _SIMPLE_SCHEMES):
        result = True
    elif value.startswith("telnet:"):
        result = _telnet_url(value)
    return result


@validator
def uri(value: str, /):
    """Return whether or not given value is a valid URI.

    Examples:
        >>> uri('mailto:example@domain.com')
        True
        >>> uri('file:path.txt')
        ValidationError(func=uri, args={'value': 'file:path.txt'})

    Args:
        value:
            URI to validate.

    Returns:
        (Literal[True]): If `value` is a valid URI.
        (ValidationError): If `value` is an invalid URI.
    """
    if _has_invalid_chars(value):
        return False
    return _check_scheme_uri(value)
