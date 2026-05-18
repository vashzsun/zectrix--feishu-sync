"""Debug: inspect SDK response model for task list"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import SecureConfig
from src.models.database import init_db, close_db
import lark_oapi as lark
from lark_oapi.api.task.v2 import ListTasklistRequest

def main():
    config = SecureConfig.instance()
    init_db(str(config.db_path))
    token = config.get("feishu_user_access_token")

    client = lark.Client.builder() \
        .app_id(config.get("feishu_app_id")) \
        .app_secret(config.get("feishu_app_secret")) \
        .log_level(lark.LogLevel.WARNING) \
        .build()

    option = lark.RequestOption.builder().user_access_token(token).build()
    req = ListTasklistRequest.builder().page_size(50).build()
    resp = client.task.v2.tasklist.list(req, option)

    d = resp.data
    print("=== resp.data attributes ===")
    for attr in sorted(dir(d)):
        if not attr.startswith('_'):
            print(f"  {attr}: {getattr(d, attr)}")

    print()
    print("=== resp.data.items inspection ===")
    items_attr = getattr(d, 'items')
    print(f"type: {type(items_attr)}")
    print(f"value: {items_attr}")
    print(f"bool: {bool(items_attr)}")

    print()
    print("=== Try direct dict access ===")
    if hasattr(d, 'get'):
        print(f"dict get items: {d.get('items')}")

    print()
    print("=== Check SDK version ===")
    print(f"lark_oapi version: {lark.__version__ if hasattr(lark, '__version__') else 'unknown'}")

    close_db()

if __name__ == "__main__":
    main()
