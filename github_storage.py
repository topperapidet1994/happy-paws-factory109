"""
github_storage.py
ระบบเก็บรูปภาพลง GitHub repo อย่างถาวร (แบ่งหมวดหมู่ได้)
"""
import base64
import mimetypes
from typing import Dict, List, Optional
import requests


class GitHubStorage:
    def __init__(self, token: str, repo: str, branch: str = "main", base_path: str = "assets/uploads"):
        self.token = token
        self.repo = repo
        self.branch = branch
        self.base_path = base_path.strip("/")
        self.api = "https://api.github.com"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _contents_url(self, path: str) -> str:
        return f"{self.api}/repos/{self.repo}/contents/{path}"

    def _get_sha(self, path: str) -> Optional[str]:
        r = requests.get(
            self._contents_url(path),
            headers=self.headers,
            params={"ref": self.branch},
            timeout=15,
        )
        if r.status_code == 200:
            return r.json().get("sha")
        return None

    def list_categories(self) -> List[str]:
        """คืนรายชื่อโฟลเดอร์ (หมวดหมู่) ใต้ assets/uploads"""
        r = requests.get(
            self._contents_url(self.base_path),
            headers=self.headers,
            params={"ref": self.branch},
            timeout=15,
        )
        if r.status_code != 200:
            return []
        items = r.json()
        return sorted([it["name"] for it in items if it.get("type") == "dir"])

    def list_images(self, category: str) -> List[Dict]:
        """คืนรายการไฟล์รูปในหมวดหมู่: [{name, path, download_url, sha}]"""
        path = f"{self.base_path}/{category}"
        r = requests.get(
            self._contents_url(path),
            headers=self.headers,
            params={"ref": self.branch},
            timeout=15,
        )
        if r.status_code != 200:
            return []
        items = r.json()
        allowed = (".png", ".jpg", ".jpeg", ".svg", ".webp")
        return [
            {
                "name": it["name"],
                "path": it["path"],
                "download_url": it.get("download_url"),
                "sha": it.get("sha"),
            }
            for it in items
            if it.get("type") == "file" and it["name"].lower().endswith(allowed)
        ]

    def upload_image(self, category: str, filename: str, file_bytes: bytes) -> Dict:
        """อัปโหลด/อัปเดตรูปขึ้น GitHub"""
        safe_cat = "".join(c for c in category if c.isalnum() or c in ("-", "_", " ")).strip().replace(" ", "_") or "general"
        safe_name = "".join(c for c in filename if c.isalnum() or c in ("-", "_", "."))
        path = f"{self.base_path}/{safe_cat}/{safe_name}"

        content_b64 = base64.b64encode(file_bytes).decode("utf-8")
        payload = {
            "message": f"upload: {safe_cat}/{safe_name}",
            "content": content_b64,
            "branch": self.branch,
        }
        existing_sha = self._get_sha(path)
        if existing_sha:
            payload["sha"] = existing_sha

        r = requests.put(self._contents_url(path), headers=self.headers, json=payload, timeout=30)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"GitHub upload failed: {r.status_code} {r.text}")
        return {"path": path, "category": safe_cat, "name": safe_name}

    def delete_image(self, path: str, sha: str) -> None:
        payload = {
            "message": f"delete: {path}",
            "sha": sha,
            "branch": self.branch,
        }
        r = requests.delete(self._contents_url(path), headers=self.headers, json=payload, timeout=20)
        if r.status_code not in (200, 204):
            raise RuntimeError(f"GitHub delete failed: {r.status_code} {r.text}")


def url_to_data_uri(url: str, fallback_mime: str = "image/png") -> Optional[str]:
    """ดาวน์โหลดรูปจาก URL → base64 data URI (สำหรับฝังใน PDF)"""
    try:
        r = requests.get(url, timeout=15)
        if r.status_code != 200:
            return None
        clean_url = url.split("?")[0]
        mime, _ = mimetypes.guess_type(clean_url)
        if not mime:
            header_ct = r.headers.get("Content-Type", "").split(";")[0].strip()
            mime = header_ct if header_ct.startswith("image/") else fallback_mime
        b64 = base64.b64encode(r.content).decode("utf-8")
        return f"data:{mime};base64,{b64}"
    except Exception:
        return None
