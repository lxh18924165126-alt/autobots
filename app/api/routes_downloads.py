from html import escape
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from app.core.config import get_settings
from app.downloads.service import get_download_file, increment_download_count

router = APIRouter(prefix="/downloads")


@router.get("/{file_id}", response_class=HTMLResponse)
def download_page(file_id: str) -> HTMLResponse:
    settings = get_settings()
    try:
        download = get_download_file(settings, file_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="download file missing") from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="download file invalid") from exc
    if download is None:
        raise HTTPException(status_code=404, detail="download file not found")
    return HTMLResponse(_render_download_page(file_id, download))


@router.get("/{file_id}/file")
def download_file(file_id: str) -> FileResponse:
    settings = get_settings()
    try:
        download = increment_download_count(settings, file_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="download file missing") from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="download file invalid") from exc
    if download is None:
        raise HTTPException(status_code=404, detail="download file not found")
    return FileResponse(
        Path(download.file_path),
        media_type="application/octet-stream",
        filename=download.file_name,
    )


def _render_download_page(file_id: str, download) -> str:
    file_name = escape(download.file_name)
    packaged_at = escape(download.packaged_at.astimezone().strftime("%Y-%m-%d %H:%M:%S"))
    download_count = escape(str(download.download_count))
    file_href = f"/downloads/{escape(file_id)}/file"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>安装包下载</title>
  <style>
    body {{
      margin: 0;
      font-family: "Microsoft YaHei", Arial, sans-serif;
      color: #1f2937;
      background: #f6f7f9;
    }}
    main {{
      width: min(720px, calc(100% - 32px));
      margin: 56px auto;
      padding: 28px;
      background: #fff;
      border: 1px solid #e5e7eb;
      border-radius: 8px;
      box-shadow: 0 12px 28px rgba(15, 23, 42, 0.08);
    }}
    h1 {{
      margin: 0 0 24px;
      font-size: 24px;
      line-height: 1.35;
    }}
    dl {{
      display: grid;
      grid-template-columns: 96px 1fr;
      gap: 12px 16px;
      margin: 0 0 28px;
    }}
    dt {{
      color: #6b7280;
    }}
    dd {{
      margin: 0;
      word-break: break-all;
    }}
    a.button {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 40px;
      padding: 0 18px;
      border-radius: 6px;
      background: #2563eb;
      color: #fff;
      text-decoration: none;
      font-weight: 600;
    }}
  </style>
</head>
<body>
  <main>
    <h1>安装包下载</h1>
    <dl>
      <dt>安装包名称</dt><dd>{file_name}</dd>
      <dt>打包时间</dt><dd>{packaged_at}</dd>
      <dt>下载次数</dt><dd>下载次数：{download_count}</dd>
    </dl>
    <a class="button" href="{file_href}">下载</a>
  </main>
</body>
</html>"""
