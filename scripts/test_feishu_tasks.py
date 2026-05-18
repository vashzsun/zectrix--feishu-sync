"""
测试飞书日历和任务读取
用法: python scripts/test_feishu_tasks.py
从加密数据库读取凭证（含 user_access_token），展示日历、日历事件、任务列表、任务。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import SecureConfig
from src.models.database import init_db, close_db
from src.services.feishu_client import FeishuClient, FeishuError
from src.utils.logger import setup_logger
from datetime import datetime, timedelta


def main():
    setup_logger()
    config = SecureConfig.instance()
    db_path = config.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    init_db(str(db_path))

    client = FeishuClient.instance()

    app_id = config.get("feishu_app_id")
    app_secret = config.get("feishu_app_secret")
    access_token = config.get("feishu_user_access_token")
    refresh_token = config.get("feishu_refresh_token")
    expires_at = config.get("feishu_token_expires_at")

    print(f"App ID     : {app_id}")
    print(f"Secret     : {'***已配置***' if app_secret else '未配置'}")
    print(f"OAuth Token: {'***已授权***' if access_token else '未授权'}")
    if expires_at:
        from datetime import datetime
        expiry_ts = int(expires_at)
        remaining = expiry_ts - datetime.now().timestamp()
        print(f"Token 剩余 : {remaining/3600:.1f} 小时")
    print()

    try:
        ok, code, msg = client.check_connection()
    except FeishuError as e:
        print(f"✗ 连接失败: [{e.code}] {e.message}")
        close_db()
        sys.exit(1)

    if not ok:
        print(f"✗ 连接失败: [{code}] {msg}")
        close_db()
        sys.exit(1)

    print("✓ 飞书连接成功\n")

    now = datetime.now()
    start_ts = int(now.timestamp())
    end_ts = int((now + timedelta(days=30)).timestamp())

    # ---- 日历 ----
    print("=" * 60)
    print("  日历列表（含用户个人日历）")
    print("=" * 60)
    try:
        calendars = client.list_calendars()
        print(f"共 {len(calendars)} 个日历\n")
        for cal in calendars:
            print(f"  📅 {cal['summary']}")
            print(f"     calendar_id: {cal['calendar_id']}")
            if cal['description']:
                print(f"     描述: {cal['description']}")

            try:
                events = client.list_calendar_events(
                    cal["calendar_id"],
                    start_time=str(start_ts),
                    end_time=str(end_ts),
                    page_size=50,
                )
                print(f"     最近事件 ({len(events)} 条):")
                for ev in events[:10]:
                    start = ev.get("start_time", "")[:19]
                    print(f"       • {start}  {ev['summary']}")
                    if ev.get("location"):
                        print(f"          @ {ev['location']}")
                if not events:
                    print(f"       (无事件)")
            except FeishuError as e:
                print(f"       ✗ 获取事件失败: [{e.code}] {e.message}")
            print()
    except FeishuError as e:
        print(f"✗ 获取日历列表失败: [{e.code}] {e.message}")

    # ---- 任务 ----
    print("=" * 60)
    print("  任务列表")
    print("=" * 60)
    try:
        task_lists = client.list_task_lists()
        print(f"共 {len(task_lists)} 个任务列表\n")
        if not task_lists:
            print("  (无任务列表，可在飞书客户端创建)\n")
        for tl in task_lists:
            print(f"  📋 {tl['name']}")
            print(f"     guid: {tl['tasklist_guid']}")

            try:
                tasks = client.list_tasks(tl["tasklist_guid"])
                print(f"     任务 ({len(tasks)} 条):")
                for t in tasks[:15]:
                    status = "✓" if t["completed"] else "□"
                    due = f"  截止: {t['due_date'][:16]}" if t.get("due_date") else ""
                    print(f"       {status} {t['summary']}{due}")
                if not tasks:
                    print(f"      (无任务)")
            except FeishuError as e:
                print(f"       ✗ 获取任务失败: [{e.code}] {e.message}")
            print()
    except FeishuError as e:
        print(f"✗ 获取任务列表失败: [{e.code}] {e.message}")

    close_db()


if __name__ == "__main__":
    main()
