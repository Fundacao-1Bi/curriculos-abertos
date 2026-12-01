"""Fail closed on ambiguous lexical wraps and nonliteral sample fragments."""
import re
import math

_WORD_WRAP = re.compile(r'\u00ad|(?<=[^\W\d_])[-\u2010\u2011][\s\u200b\ufeff]+(?=[^\W\d_])', re.UNICODE)


def exact_sample_fragments(item):
    """Whitespace folding only; punctuation, accents and spelling stay exact.

    A word hyphen followed by whitespace is ambiguous: it may be a line-wrap
    artifact or a genuine hyphen. Resolve with a reviewed typography workflow,
    not by declaring it literal. This does not itself prove a PDF match.
    """
    text = item.get('text')
    evidence = item.get('evidence')
    if not isinstance(text, str) or not text.strip() or not isinstance(evidence, list):
        return False
    fragments = [e.get('excerpt') for e in evidence if isinstance(e, dict)
                 and e.get('evidence_role') != 'code_locator']
    if not fragments or any(not isinstance(x, str) or not x.strip() for x in fragments):
        return False
    if _WORD_WRAP.search(text) or any(_WORD_WRAP.search(x) for x in fragments):
        return False
    fold = lambda value: ' '.join(value.split())
    return fold(' '.join(fragments)) == fold(text)


def exact_excerpt_on_page(excerpt, page_text):
    """Check source text without lossy accent, punctuation or hyphen folding."""
    if not isinstance(excerpt, str) or not excerpt.strip() or not isinstance(page_text, str):
        return False
    if _WORD_WRAP.search(excerpt):
        return False
    needle = ' '.join(excerpt.split())
    page = ' '.join(page_text.split())
    start = r'(?<!\w)' if re.match(r'\w', needle[0]) else ''
    end = r'(?!\w)' if re.match(r'\w', needle[-1]) else ''
    return re.search(start + re.escape(needle) + end, page) is not None


def exact_source_excerpt(evidence, page_text, pdf):
    """Accept exact page text or exact text from its declared PDF box."""
    excerpt = evidence.get('excerpt')
    if 'bbox' not in evidence:
        # Without a declared region, the text check is page-level only;
        # position still requires its separate documentary proof.
        return exact_excerpt_on_page(excerpt, page_text)
    bbox, number = evidence.get('bbox'), evidence.get('page')
    if (pdf is None or type(number) is not int or number < 1 or number > len(pdf)
            or not isinstance(bbox, (list, tuple)) or len(bbox) != 4
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in bbox)
            or bbox[0] < 0 or bbox[1] < 0 or bbox[2] <= bbox[0] or bbox[3] <= bbox[1]):
        return False
    import pymupdf
    page = pdf[number - 1]
    box = pymupdf.Rect(bbox)
    if not page.rect.contains(box):
        return False
    normalization = evidence.get('page_normalization')
    if (isinstance(normalization, dict)
            and normalization.get('method') == 'pdf-rotation-and-dominant-glyph-direction-v1'
            and type(normalization.get('native_body_rotation_applied')) is int
            and normalization['native_body_rotation_applied'] in (90, 180, 270)):
        # Some table extractors store boxes in the body-normalized display
        # coordinates. Convert that box back to the original PDF coordinates
        # with PyMuPDF's actual page transform, then read glyphs in their
        # native order. Sorting by page position scrambles rotated body text.
        original_rotation = normalization.get('original_rotation')
        if type(original_rotation) is not int or page.rotation != original_rotation:
            return False
        try:
            page.set_rotation((original_rotation + normalization['native_body_rotation_applied']) % 360)
            physical_box = box * page.derotation_matrix
        finally:
            page.set_rotation(original_rotation)
        if not page.rect.contains(physical_box):
            return False
        return exact_excerpt_on_page(excerpt, page.get_text('text', clip=physical_box, sort=False))
    return exact_excerpt_on_page(excerpt, page.get_text('text', clip=box, sort=True))
