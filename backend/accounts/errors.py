from rest_framework.views import exception_handler


def _first_message(data):
    if isinstance(data, dict):
        if "detail" in data:
            return str(data["detail"])
        for key, value in data.items():
            msg = _first_message(value)
            if msg:
                return msg if key in ("non_field_errors", "error") else f"{key}: {msg}"
    if isinstance(data, (list, tuple)) and data:
        return _first_message(data[0])
    if data is None:
        return ""
    return str(data)


def api_exception_handler(exc, context):
    """Every API error carries a human readable `error` string, whatever DRF produced."""
    response = exception_handler(exc, context)
    if response is not None:
        data = response.data
        if isinstance(data, dict) and "error" not in data:
            data = dict(data)
            data["error"] = _first_message(data)
            response.data = data
        elif not isinstance(data, dict):
            response.data = {"error": _first_message(data)}
    return response
