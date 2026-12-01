"""Serve the generated .docx files saved on the server, for download."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends
from services.security import verify_api_key
from fastapi.responses import FileResponse

from utils.docx_utils import OUTPUT_DIRS

router = APIRouter()

_PREFIXES = tuple(f"{kind}_" for kind in OUTPUT_DIRS)


def _resolve_path(filename: str) -> Path | None:
    """The saved document with this name, or None. The name must be a generated document's bare
    file name, with no folder in it, and the file found must lie inside an output folder: what is
    checked is where the file is, not which characters its name has, so a supplier's name in any
    language can be downloaded and a path out of the folder cannot."""
    if ("\x00" in filename or Path(filename).name != filename
            or not filename.startswith(_PREFIXES) or not filename.endswith(".docx")):
        return None
    for directory in OUTPUT_DIRS.values():
        path = (directory / filename).resolve()
        if path.is_file() and path.is_relative_to(directory.resolve()):
            return path
    return None


@router.get("/output/download", dependencies=[Depends(verify_api_key)])
def download_output(filename: str):
    """
    Download a generated .docx from output/analysis, pr, email_draft or evaluation.
    """
    path = _resolve_path(filename)
    if not path:
        raise HTTPException(status_code=404, detail="File not found or invalid filename.")
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,  # sets Content-Disposition, encoded when the name is not plain ASCII
    )
