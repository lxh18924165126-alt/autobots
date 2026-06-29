import html

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/dingtalk/todo")
auth_compat_router = APIRouter(prefix="/dingtalk/auth")


@router.get("/work-detail/{source_id}", response_class=HTMLResponse)
def work_todo_detail_page(source_id: str) -> HTMLResponse:
    return HTMLResponse(_render_work_todo_detail_page(source_id))


@auth_compat_router.get("/work-detail/{source_id}", response_class=HTMLResponse)
def auth_prefix_work_todo_detail_page(source_id: str) -> HTMLResponse:
    return HTMLResponse(_render_work_todo_detail_page(source_id))


def _render_work_todo_detail_page(source_id: str) -> str:
    escaped_source_id = html.escape(source_id)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>工作待办详情</title>
</head>
<body>
  <main>
    <h1>工作待办详情</h1>
    <p>该工作待办由钉钉本地 LLM Agent 机器人创建。</p>
    <p>来源编号：{escaped_source_id}</p>
  </main>
</body>
</html>"""
