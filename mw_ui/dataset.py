"""Read the public gzip JSON document one report at a time."""
import gzip
import json
from datetime import date
from io import BytesIO

VERSION = 1
LIMIT = 25 * 1024 * 1024
MAX_ROW = 64 * 1024 * 1024
OPEN_REPORTS = b',"reports":[\n'


def metadata(stream):
    header = stream.readline(1024 * 1024)
    if not header.endswith(OPEN_REPORTS):
        raise ValueError("웹 열람용 파일 형식이 아닙니다.")
    meta = json.loads(header[:-len(OPEN_REPORTS)] + b"}")
    days = meta.get("dates")
    if (meta.get("version") != VERSION or not isinstance(days, list) or not days
            or days != sorted(set(days), reverse=True) or type(meta.get("example")) is not bool
            or any(date.fromisoformat(d).isoformat() != d for d in days)):
        raise ValueError("내보내기 버전 또는 기준일 목록을 확인하세요.")
    return meta


def read_file(data, day=None):
    if not 0 < len(data) < LIMIT:
        raise ValueError("열람 파일은 25 MiB 미만이어야 합니다.")
    with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
        meta = metadata(stream)
        if day is None:
            return meta
        if day not in meta["dates"]:
            raise ValueError("파일에 없는 기준일입니다.")
        for i, expected in enumerate(meta["dates"]):
            row = stream.readline(MAX_ROW + 1)
            if not row.endswith(b"\n") or len(row) > MAX_ROW or (i > 0 and not row.startswith(b",")):
                raise ValueError("날짜별 데이터가 손상되었습니다.")
            if expected == day:
                model = json.loads(row[1:] if i else row)
                if model.get("as_of") != day or not isinstance(model.get("watch"), dict):
                    raise ValueError("화면과 선택한 기준일이 일치하지 않습니다.")
                if i == len(meta["dates"]) - 1 and stream.read(3) != b"]}":
                    raise ValueError("열람 파일이 완전하지 않습니다.")
                return model
    raise ValueError("기준일에 해당하는 데이터가 없습니다.")
