"""뉴스 썸네일 서빙본 공용 규격 (2026-12-24 사용자 승인 예외).

새로 수집하는 뉴스 썸네일 서빙본은 히어로 용도가 없으므로 RULE #74의
긴 변 2400px·품질 85 대신 긴 변 720px·품질 82·200KB 상한을 적용한다.
200KB를 넘으면 품질 76 → 70 → 긴 변 640px(품질 70) 순으로 단계 하향한다.
마지막 단계에서도 상한을 넘으면 그 결과(가장 작은 후보)를 그대로 쓴다.
"""
import io

MAX_SIDE = 720          # 서빙본 긴 변 상한(px)
QUALITY = 82            # 기본 WebP 품질
MAX_BYTES = 200 * 1024  # 서빙본 용량 상한(200KB)
RECOLLECT_BELOW = 720   # 이 폭 미만인 기존본만 재수집 대상(720~1199px 덮어쓰기 방지)
LADDER = ((720, 82), (720, 76), (720, 70), (640, 70))  # (긴 변, 품질) 하향 단계


def _prepared(im):
    alpha = im.mode in ('RGBA', 'LA') or (im.mode == 'P' and 'transparency' in im.info)
    return im.convert('RGBA' if alpha else 'RGB')


def encode_webp(im, method=6):
    """PIL 이미지 → (WebP 바이트, (폭, 높이)). 확대하지 않고 규격 상한만 적용한다."""
    from PIL import Image
    base = _prepared(im)
    out = None
    for side, quality in LADDER:
        cur = base.copy()
        cur.thumbnail((side, side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        cur.save(buf, 'WEBP', quality=quality, method=method)
        out = (buf.getvalue(), cur.size)
        if len(out[0]) <= MAX_BYTES:
            break
    return out


def decode_and_encode(blob, method=6):
    """원본 바이트 → EXIF 방향 보정 후 규격 WebP. (바이트, (폭, 높이))"""
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(blob)) as src:
        src.load()
        im = ImageOps.exif_transpose(src)
        return encode_webp(im, method=method)
