"""诊断：列出所有 tasklist + 日历权限问题"""
from __future__ import annotations
import sys
from pathlib import Path
from datetime import datetime, timedelta
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import SecureConfig
from src.models.database import init_db, close_db
import httpx

def main():
    config = SecureConfig.instance()
    db_path = config.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    init_db(str(db_path))
    token = config.get("feishu_user_access_token")
    headers = {"Authorization": f"Bearer {token}"}
    now = datetime.now()

    # List ALL tasklists
    print("=== 所有 Tasklists ===")
    resp = httpx.get(
        "https://open.feishu.cn/open-apis/task/v2/tasklists",
        headers=headers,
        params={"page_size": 100},
        timeout=30,
    )
    data = resp.json()
    items = data.get("data", {}).get("items", [])
    print(f"共 {len(items)} 个 tasklist")
    for tl in items:
        print(f"  guid={tl.get('guid')}  name={tl.get('name')}  type={tl.get('type')}  source={tl.get('source')}")

    # For each tasklist, count active tasks via tasks?tasklist_guid
    print()
    print("=== 每个 Tasklist 的活动任务数 (completed_at=0) ===")
    for tl in items:
        guid = tl.get("guid")
        resp = httpx.get(
            f"https://open.feishu.cn/open-apis/task/v2/tasks",
            headers=headers,
            params={"tasklist_guid": guid, "page_size": 100},
            timeout=30,
        )
        data = resp.json()
        tasks = data.get("data", {}).get("items", [])
        active = [t for t in tasks if str(t.get("completed_at", "0")) == "0"]
        print(f"  {tl.get('name'):20s} total={len(tasks)}  active={len(active)}")
        for t in active[:6]:
            print(f"    {t.get('summary')}  due={t.get('due',{}).get('timestamp','')[:13]}")

    # Calendar - what calendars exist and their access roles
    print()
    print("=== 日历列表 + access_role ===")
    resp = httpx.get(
        "https://open.feishu.cn/open-apis/calendar/v4/calendars",
        headers=headers,
        params={"page_size": 50},
        timeout=30,
    )
    data = resp.json()
    cals = data.get("data", {}).get("calendar_list", [])
    print(f"共 {len(cals)} 个日历")
    for c in cals:
        print(f"  id={c.get('calendar_id')}  summary={c.get('summary')}  type={c.get('type')}")
        # Try to list events
        cal_id = c.get('calendar_id')
        ev_url = f"https://open.feishu.cn/open-apis/calendar/v4/calendars/{cal_id}/events"
        for ps in [50, None]:
            params = {}
            if ps:
                params["page_size"] = ps
            params["start_time"] = str(int((now - timedelta(days=365)).timestamp()))
            params["end_time"] = str(int((now + timedelta(days=365)).timestamp()))
            ev_resp = httpx.get(ev_url, headers=headers, params=params, timeout=30)
            ev_data = ev_resp.json()
            ev_items = ev_data.get("data", {}).get("items", [])
            if ev_data.get("code") == 0:
                print(f"    → events: {len(ev_items)}")
                break
            else:
                print(f"    → page_size={ps} code={ev_data.get('code')} msg={ev_data.get('msg','')[:80]}")

    close_db()

if __name__ == "__main__":
    main()
