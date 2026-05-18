"""综合检测飞书 API 调用结果"""
from __future__ import annotations

import sys
from pathlib import Path
from datetime import datetime, timedelta
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import SecureConfig
from src.models.database import init_db, close_db
import lark_oapi as lark
from lark_oapi.api.calendar.v4 import ListCalendarRequest, ListCalendarEventRequest
from lark_oapi.api.task.v2 import ListTasklistRequest, TasksTasklistRequest

def main():
    config = SecureConfig.instance()
    db_path = config.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    init_db(str(db_path))

    app_id = config.get("feishu_app_id")
    app_secret = config.get("feishu_app_secret")
    if not app_id or not app_secret:
        print("❌ 飞书凭证未配置")
        close_db()
        return

    client = lark.Client.builder() \
        .app_id(app_id) \
        .app_secret(app_secret) \
        .log_level(lark.LogLevel.WARNING) \
        .build()

    now = datetime.now()
    start_ts = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    end_ts = int((now + timedelta(days=7)).replace(hour=23, minute=59, second=59).timestamp())

    print("=" * 50)
    print("1. 日历列表")
    resp = client.calendar.v4.calendar.list(ListCalendarRequest.builder().page_size(50).build())
    print(f"   {'✓' if resp.success() else '✗'} code={resp.code}")
    print(f"   数量: {len(resp.data.calendar_list) if resp.data and resp.data.calendar_list else 0}")
    calendars = []
    if resp.data and resp.data.calendar_list:
        for c in resp.data.calendar_list:
            calendars.append({"id": c.calendar_id, "summary": c.summary, "type": c.type})
            print(f"   - {c.summary} ({c.type})")

    print()
    print("2. 日历事件 (未来 7 天，Unix 时间戳)")
    total_events = 0
    for cal in calendars:
        req = ListCalendarEventRequest.builder() \
            .calendar_id(cal["id"]) \
            .start_time(str(start_ts)) \
            .end_time(str(end_ts)) \
            .page_size(200) \
            .build()
        resp = client.calendar.v4.calendar_event.list(req)
        count = len(resp.data.items) if resp.data and resp.data.items else 0
        total_events += count
        status = "✓" if resp.success() else f"✗ code={resp.code}"
        print(f"   [{cal['summary']}] {status}  事件数: {count}")
        if resp.data and resp.data.items:
            for ev in resp.data.items[:3]:
                print(f"     - {ev.summary}")

    print(f"   事件总数: {total_events}")

    print()
    print("3. 任务列表")
    resp = client.task.v2.tasklist.list(ListTasklistRequest.builder().page_size(50).build())
    print(f"   {'✓' if resp.success() else '✗'} code={resp.code}")
    tasklists = []
    if resp.data and resp.data.items:
        tasklists = list(resp.data.items)
        print(f"   数量: {len(tasklists)}")
        for tl in tasklists:
            print(f"   - guid={tl.guid}, name={tl.name}")
    else:
        print(f"   数量: 0")

    print()
    print("4. 任务项")
    total_tasks = 0
    for tl in tasklists:
        req = TasksTasklistRequest.builder().tasklist_guid(tl.guid).page_size(200).build()
        resp = client.task.v2.tasklist.tasks(req)
        count = len(resp.data.items) if resp.data and resp.data.items else 0
        total_tasks += count
        status = "✓" if resp.success() else f"✗ code={resp.code}"
        print(f"   [{tl.name}] {status}  任务数: {count}")
        if resp.data and resp.data.items:
            for t in resp.data.items[:3]:
                print(f"     - {t.summary} (done={t.completed_at is not None and t.completed_at != ''})")
    print(f"   任务总数: {total_tasks}")

    print()
    print("=" * 50)
    if total_events == 0 and total_tasks == 0:
        print("💡 日历事件和任务均为空。请在飞书中创建一些日历日程和任务项来测试同步。")
        print("   - 日历: 在飞书日历中创建一个未来 7 天内的日程")
        print("   - 任务: 在飞书任务中创建一个任务列表并添加任务")
    else:
        print("✅ API 调用全部成功")

    close_db()

if __name__ == "__main__":
    main()
