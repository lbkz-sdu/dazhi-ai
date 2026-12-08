"""Build an opener with the configured trust roots and caller-specific HTTP policy."""
import os
import ssl
import urllib.request


def build_opener(*handlers):
    ca_file = os.environ.get("LBKZ_AI_CA_FILE")
    if ca_file:
        context = ssl.create_default_context(cafile=ca_file)
        handlers = (*handlers, urllib.request.HTTPSHandler(context=context))
    return urllib.request.build_opener(*handlers)
