"""Local stdio MCP server for music recognition."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from mcp.server import MCPServer  # pylint: disable=import-error
from mcp.types import ToolAnnotations  # pylint: disable=import-error

from .core import MusicRecognizer, __version__


class MusicRecognitionService:
    """Expose MusicRecognizer operations within one allowed directory."""

    def __init__(self, root: Path, recognizer: Optional[MusicRecognizer] = None):
        self.root = root.expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError(f"MUSIC_RECOGNITION_ROOT is not a directory: {self.root}")
        self.recognizer = recognizer or MusicRecognizer(
            cache_path=str(self.root / ".music_recognition" / "cache.db")
        )

    def resolve_path(self, path: str) -> Path:
        """Resolve a path and reject paths outside the configured root."""
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.root / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"Path must be inside {self.root}") from exc
        return resolved

    def _file(self, path: str) -> Path:
        file_path = self.resolve_path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"Audio file not found: {file_path}")
        return file_path

    def _output_dir(self, output_dir: Optional[str]) -> Optional[str]:
        return str(self.resolve_path(output_dir)) if output_dir else None

    async def read_music_tags(self, path: str) -> dict[str, Any]:
        """Read existing tags from an audio file without network access or changes."""
        file_path = self._file(path)
        info = self.recognizer.read_existing_tags(str(file_path))
        return {"path": str(file_path), "track": info.to_dict()}

    async def recognize_music(self, path: str) -> dict[str, Any]:
        """Recognize one audio file with Shazam without modifying the file."""
        file_path = self._file(path)
        info = await self.recognizer.recognize_file(str(file_path))
        return {"path": str(file_path), "track": info.to_dict()}

    async def _process(
        self,
        path: str,
        output_dir: Optional[str],
        write_tags: bool,
        rename: bool,
        rename_template: str,
        organize: bool,
        overwrite_tags: bool,
        skip_recognized: bool,
        dry_run: bool,
    ) -> dict[str, Any]:
        source = self.resolve_path(path)
        if not source.exists():
            raise FileNotFoundError(f"Path not found: {source}")
        output = self._output_dir(output_dir)

        if source.is_file():
            result = await self.recognizer.process_file(
                file_path=str(source),
                output_dir=output,
                write_tags=write_tags,
                rename=rename,
                rename_template=rename_template,
                organize=organize,
                overwrite_tags=overwrite_tags,
                skip_recognized=skip_recognized,
                dry_run=dry_run,
            )
            return {"dry_run": dry_run, "result": result.to_dict()}

        stats = await self.recognizer.process_directory(
            source_dir=str(source),
            output_dir=output,
            write_tags=write_tags,
            rename=rename,
            rename_template=rename_template,
            organize=organize,
            overwrite_tags=overwrite_tags,
            skip_recognized=skip_recognized,
            convert_formats=False,
            delete_source=False,
            dry_run=dry_run,
        )
        return {"dry_run": dry_run, "stats": stats.to_dict()}

    async def preview_music_processing(
        self,
        path: str,
        output_dir: Optional[str] = None,
        write_tags: bool = True,
        rename: bool = False,
        rename_template: str = "{artist} - {title}.mp3",
        organize: bool = False,
        overwrite_tags: bool = False,
        skip_recognized: bool = True,
    ) -> dict[str, Any]:
        """Preview tagging, renaming and moving; never modify files."""
        return await self._process(
            path=path,
            output_dir=output_dir,
            write_tags=write_tags,
            rename=rename,
            rename_template=rename_template,
            organize=organize,
            overwrite_tags=overwrite_tags,
            skip_recognized=skip_recognized,
            dry_run=True,
        )

    async def apply_music_processing(
        self,
        path: str,
        confirm: bool,
        output_dir: Optional[str] = None,
        write_tags: bool = True,
        rename: bool = False,
        rename_template: str = "{artist} - {title}.mp3",
        organize: bool = False,
        overwrite_tags: bool = False,
        skip_recognized: bool = True,
    ) -> dict[str, Any]:
        """Apply changes only when confirm=True; never convert or delete files."""
        if not confirm:
            raise ValueError("Set confirm=True only after reviewing the preview")
        return await self._process(
            path=path,
            output_dir=output_dir,
            write_tags=write_tags,
            rename=rename,
            rename_template=rename_template,
            organize=organize,
            overwrite_tags=overwrite_tags,
            skip_recognized=skip_recognized,
            dry_run=False,
        )


def create_server(root: Path, recognizer: Optional[MusicRecognizer] = None) -> MCPServer:
    """Create an MCP server scoped to root."""
    service = MusicRecognitionService(root, recognizer)
    owned_recognizer = service.recognizer

    @asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[None]:
        async with owned_recognizer:
            yield

    server = MCPServer(
        name="music-recognition",
        version=__version__,
        instructions=(
            "Read tags, recognize audio and process music inside the configured root. "
            "Always preview changes and get user confirmation before applying them."
        ),
        lifespan=lifespan,
    )
    server.tool(annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ))(service.read_music_tags)
    server.tool(annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ))(service.recognize_music)
    server.tool(annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=True,
    ))(service.preview_music_processing)
    server.tool(annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=False,
        openWorldHint=True,
    ))(service.apply_music_processing)
    return server


def main() -> None:
    """Run the local stdio MCP server."""
    root = os.environ.get("MUSIC_RECOGNITION_ROOT")
    if not root:
        raise SystemExit(
            "Set MUSIC_RECOGNITION_ROOT to the directory the MCP server may access"
        )
    create_server(Path(root)).run(transport="stdio")


if __name__ == "__main__":
    main()
