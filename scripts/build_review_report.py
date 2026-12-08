"""Build the corrected thesis as a separate DOCX, preserving the original."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bao_cao'))
from build_docx_reports import build_full_thesis

if __name__ == '__main__':
    build_full_thesis(str(ROOT / 'bao_cao/BaoCao_ToanVan_NguyenManhCuong_B22DCCN099_DaChinhSua_20261205_v3.docx'))
