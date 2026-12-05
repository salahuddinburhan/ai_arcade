"""What every game service does around a request that may call the model.

The gateway sends X-Run-Tag (checked again here) and X-Request-ID. The service runs the move inside
`calls_for(...)` so every recorder row is stamped, then sends the tokens its model calls used back as
X-Tokens-Used. The gateway adds them to the player's daily budget and strips the header.
"""

from typing import Annotated

from fastapi import Depends, Header

TOKENS_HEADER = "X-Tokens-Used"


def call_tags(
    x_run_tag: Annotated[str, Header()] = "",
    x_request_id: Annotated[str, Header()] = "",
):
    return {"run_tag": x_run_tag, "request_id": x_request_id}


Tags = Annotated[dict, Depends(call_tags)]


def send_tokens(response, tokens):
    """Tell the gateway how many model tokens this response cost (only if the model was called)."""
    if tokens is not None:
        response.headers[TOKENS_HEADER] = str(int(tokens))
