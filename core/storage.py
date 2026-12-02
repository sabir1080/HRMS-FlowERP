"""
Database file storage. Turn it on with MEDIA_STORAGE=db (see settings).

Large photos are shrunk (max 1200 px, JPEG) before saving so the database stays small.
"""
import mimetypes
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from django.utils.encoding import filepath_to_uri

MAX_SIDE = 1200
SHRINK_ABOVE = 300 * 1024   # bytes


def shrink_image(data: bytes, name: str) -> bytes:
    """Return a smaller JPEG/PNG for big photos; anything else is returned unchanged."""
    if len(data) <= SHRINK_ABOVE or not name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        return data
    try:
        from PIL import Image, ImageOps

        img = ImageOps.exif_transpose(Image.open(BytesIO(data)))
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = BytesIO()
        if name.lower().endswith(".png"):
            img.save(out, "PNG", optimize=True)
        else:
            img.convert("RGB").save(out, "JPEG", quality=82, optimize=True)
        small = out.getvalue()
        return small if len(small) < len(data) else data
    except Exception:
        return data


@deconstructible
class DatabaseStorage(Storage):
    def _model(self):
        from .models import StoredFile

        return StoredFile

    def _open(self, name, mode="rb"):
        obj = self._model().objects.filter(name=name).first()
        if obj is None:
            raise FileNotFoundError(name)
        f = ContentFile(bytes(obj.content), name=name)
        f.content_type = obj.content_type
        return f

    def _save(self, name, content):
        content.seek(0)
        data = shrink_image(content.read(), name)
        ctype = getattr(content, "content_type", None) or mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._model().objects.update_or_create(name=name, defaults={
            "content": data, "size": len(data), "content_type": ctype})
        return name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        if name:
            self._model().objects.filter(name=name).delete()

    def size(self, name):
        obj = self._model().objects.filter(name=name).only("size").first()
        if obj is None:
            raise FileNotFoundError(name)
        return obj.size

    def url(self, name):
        from django.conf import settings

        return f"/{settings.MEDIA_URL.lstrip('/')}{filepath_to_uri(name)}"

    def listdir(self, path):
        prefix = path.rstrip("/") + "/" if path else ""
        dirs, files = set(), []
        for n in self._model().objects.filter(name__startswith=prefix).values_list("name", flat=True):
            rest = n[len(prefix):]
            if "/" in rest:
                dirs.add(rest.split("/", 1)[0])
            else:
                files.append(rest)
        return sorted(dirs), sorted(files)
