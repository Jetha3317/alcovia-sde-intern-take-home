"""Request handling, independent of the HTTP server (so tests can call it directly)."""
import json

from . import access
from .errors import HTTP_STATUS, ToolError, invalid, not_found
from .registry import BY_NAME, TOOLS

MAX_BODY = 64 * 1024


def _validate_args(spec, args):
    schema = spec["input_schema"]
    props = schema["properties"]
    if not isinstance(args, dict):
        raise invalid("'args' must be an object.")
    args = {k: v for k, v in args.items() if v is not None}  # null = omitted
    unknown = sorted(set(args) - set(props))
    if unknown:
        raise invalid(f"Unknown argument(s): {', '.join(unknown)}. Allowed: {', '.join(props)}.")
    for name, p in props.items():
        if name not in args:
            # student_id is checked later so a multi-student caller gets needs_clarification
            if name in schema["required"] and name != "student_id":
                raise invalid(f"Missing required argument '{name}'.")
            continue
        v = args[name]
        if not isinstance(v, str):
            raise invalid(f"'{name}' must be a string.")
        if "enum" in p and v not in p["enum"]:
            raise invalid(f"'{name}' must be one of: {', '.join(p['enum'])}.")
        if name != "name" and not v.strip():
            raise invalid(f"'{name}' must not be empty.")
    return args


def _ok(data):
    return 200, {"ok": True, "data": data}


def _err(code, message):
    return HTTP_STATUS[code], {"ok": False, "error": {"code": code, "message": message}}


def call_tool(store, name, body):
    try:
        spec = BY_NAME.get(name)
        if spec is None:
            raise not_found(f"Unknown tool '{name}'. See GET /tools.")
        if not isinstance(body, dict):
            raise invalid("Request body must be a JSON object.")
        caller_id, role = body.get("caller_id"), body.get("role")
        if not isinstance(caller_id, str) or not caller_id or role not in access.ROLES:
            raise invalid("caller_id (string) and role ('teen', 'parent' or 'coach') are required.")
        caller = access.authenticate(store, caller_id, role)
        args = _validate_args(spec, body.get("args", {}))
        return _ok(spec["fn"](store, caller, args))
    except ToolError as e:
        return _err(e.code, e.message)


def describe_tools():
    return {"tools": [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
                      for t in TOOLS]}


def handle(store, method, path, raw_body=b""):
    path = path.split("?", 1)[0].rstrip("/") or "/"
    if path == "/tools" and method == "GET":
        return 200, describe_tools()
    if path == "/reset" and method == "POST":
        store.reset()
        return _ok({"reset": True})
    if path.startswith("/tools/") and method == "POST":
        if len(raw_body) > MAX_BODY:
            return _err("invalid_request", "Request body too large.")
        try:
            body = json.loads(raw_body or b"{}")
        except (ValueError, UnicodeDecodeError):
            return _err("invalid_request", "Request body is not valid JSON.")
        return call_tool(store, path[len("/tools/"):], body)
    if path in ("/tools", "/reset") or path.startswith("/tools/"):
        return _err("invalid_request", f"Method {method} not allowed here.")
    return _err("not_found", "No such endpoint.")
