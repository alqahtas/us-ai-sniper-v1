"""Manual internal smoke test. No orders, no secrets in output."""
import json
from bonawal_app import meeting
if __name__ == "__main__":
    try:
        reports = meeting("أبديت: راجع عينة السيولة وحدد البيانات الناقصة دون توصيات تنفيذ.")
        assert len(reports) == 10 and reports[-1]["role"] == "manager"
        print(json.dumps({"status":"success","roles":[r["role"] for r in reports],"live_trading":False},ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"status":"failed","error_type":type(exc).__name__}))
        raise SystemExit(1)
