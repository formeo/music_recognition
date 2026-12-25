"""Tests for the local MCP server."""

from unittest.mock import AsyncMock, Mock

import pytest

pytest.importorskip("mcp", reason="The MCP SDK requires Python 3.11+")

from mcp import Client

from music_recognition import MusicRecognizer, ProcessingResult, ProcessingStats, TrackInfo
from music_recognition.mcp_server import MusicRecognitionService, create_server, main


def make_recognizer() -> MusicRecognizer:
    return MusicRecognizer(delay_between_requests=0, use_cache=False)


def make_audio(root):
    audio = root / "test.mp3"
    audio.touch()
    return audio


def sample_track() -> TrackInfo:
    return TrackInfo(title="Bohemian Rhapsody", artist="Queen")


@pytest.mark.asyncio
async def test_lists_four_tools_and_closes_recognizer(tmp_path):
    recognizer = make_recognizer()
    recognizer.shazam.close = AsyncMock()

    async with Client(create_server(tmp_path, recognizer)) as client:
        tools = await client.list_tools()

    assert {tool.name for tool in tools.tools} == {
        "read_music_tags",
        "recognize_music",
        "preview_music_processing",
        "apply_music_processing",
    }
    recognizer.shazam.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_read_music_tags(tmp_path):
    make_audio(tmp_path)
    recognizer = make_recognizer()
    recognizer.read_existing_tags = Mock(return_value=sample_track())

    async with Client(create_server(tmp_path, recognizer)) as client:
        result = await client.call_tool("read_music_tags", {"path": "test.mp3"})

    assert result.is_error is False
    assert result.structured_content["track"]["artist"] == "Queen"
    assert result.structured_content["track"]["recognized"] is True


@pytest.mark.asyncio
async def test_recognize_music_does_not_process_file(tmp_path):
    audio = make_audio(tmp_path)
    recognizer = make_recognizer()
    recognizer.recognize_file = AsyncMock(return_value=sample_track())
    recognizer.process_file = AsyncMock()

    async with Client(create_server(tmp_path, recognizer)) as client:
        result = await client.call_tool("recognize_music", {"path": "test.mp3"})

    assert result.structured_content["track"]["title"] == "Bohemian Rhapsody"
    recognizer.recognize_file.assert_awaited_once_with(str(audio))
    recognizer.process_file.assert_not_awaited()


@pytest.mark.asyncio
async def test_preview_file_is_always_dry_run(tmp_path):
    audio = make_audio(tmp_path)
    recognizer = make_recognizer()
    recognizer.process_file = AsyncMock(return_value=ProcessingResult(original_path=str(audio)))

    async with Client(create_server(tmp_path, recognizer)) as client:
        result = await client.call_tool("preview_music_processing", {"path": "test.mp3"})

    assert result.structured_content["dry_run"] is True
    assert recognizer.process_file.await_args.kwargs["dry_run"] is True


@pytest.mark.asyncio
async def test_preview_directory_disables_conversion_and_deletion(tmp_path):
    recognizer = make_recognizer()
    recognizer.process_directory = AsyncMock(return_value=ProcessingStats())

    async with Client(create_server(tmp_path, recognizer)) as client:
        result = await client.call_tool("preview_music_processing", {"path": "."})

    assert result.structured_content["dry_run"] is True
    kwargs = recognizer.process_directory.await_args.kwargs
    assert kwargs["dry_run"] is True
    assert kwargs["convert_formats"] is False
    assert kwargs["delete_source"] is False


@pytest.mark.asyncio
async def test_apply_requires_confirmation(tmp_path):
    recognizer = make_recognizer()
    recognizer.process_directory = AsyncMock()

    async with Client(create_server(tmp_path, recognizer)) as client:
        result = await client.call_tool(
            "apply_music_processing", {"path": ".", "confirm": False}
        )

    assert result.is_error is True
    recognizer.process_directory.assert_not_awaited()


@pytest.mark.asyncio
async def test_apply_processes_without_conversion_or_deletion(tmp_path):
    recognizer = make_recognizer()
    recognizer.process_directory = AsyncMock(return_value=ProcessingStats())

    async with Client(create_server(tmp_path, recognizer)) as client:
        result = await client.call_tool(
            "apply_music_processing", {"path": ".", "confirm": True}
        )

    assert result.is_error is False
    assert result.structured_content["dry_run"] is False
    kwargs = recognizer.process_directory.await_args.kwargs
    assert kwargs["dry_run"] is False
    assert kwargs["convert_formats"] is False
    assert kwargs["delete_source"] is False


@pytest.mark.asyncio
async def test_rejects_source_outside_root(tmp_path):
    root = tmp_path / "music"
    root.mkdir()
    outside = make_audio(tmp_path)
    recognizer = make_recognizer()
    recognizer.read_existing_tags = Mock()

    async with Client(create_server(root, recognizer)) as client:
        result = await client.call_tool("read_music_tags", {"path": str(outside)})

    assert result.is_error is True
    recognizer.read_existing_tags.assert_not_called()


@pytest.mark.asyncio
async def test_rejects_output_directory_outside_root(tmp_path):
    root = tmp_path / "music"
    root.mkdir()
    recognizer = make_recognizer()
    recognizer.process_directory = AsyncMock()

    async with Client(create_server(root, recognizer)) as client:
        result = await client.call_tool(
            "apply_music_processing",
            {"path": ".", "confirm": True, "output_dir": str(tmp_path)},
        )

    assert result.is_error is True
    recognizer.process_directory.assert_not_awaited()


@pytest.mark.asyncio
async def test_default_cache_is_inside_root(tmp_path):
    service = MusicRecognitionService(tmp_path)

    assert service.recognizer.cache.db_path == tmp_path / ".music_recognition" / "cache.db"
    await service.recognizer.close()


def test_main_requires_root(monkeypatch):
    monkeypatch.delenv("MUSIC_RECOGNITION_ROOT", raising=False)

    with pytest.raises(SystemExit, match="MUSIC_RECOGNITION_ROOT"):
        main()
